"""AP671: reconcile fresh-kernel HTML MIME, not an in-process namespace."""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
import pandas as pd
import pytest

from examples.self_consistency_early_stop_offline import (
    compare_tape, run_example, synthetic_tape,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_prefix_stopping_offline.ipynb'
CASES = {
    'early_accept': {'local': ['11', '11', '22'], 'flash': ['22']*3, 'pro': ['22']*3},
    'impossible_then_pro_accept': {'local': ['', '', '11'], 'flash': ['11', '22', ''], 'pro': ['22', '22', '11']},
    'pro_full_k_fallback': {'local': ['', '', ''], 'flash': ['', '', ''], 'pro': ['', '', '11']},
    'no_saving': {'local': ['11', '22', '11'], 'flash': ['22']*3, 'pro': ['22']*3},
    'unknown_telemetry': {'local': ['11', '11', '22'], 'flash': ['22']*3, 'pro': ['22']*3},
}

# Installed only inside the child kernel, after its transport has started.
GUARD = '''import socket, sys, types
def _ap671_forbidden(*args, **kwargs):
    raise AssertionError("AP671 network/default model client forbidden")
socket.create_connection = _ap671_forbidden
socket.socket.connect = _ap671_forbidden
socket.socket.connect_ex = _ap671_forbidden
socket.socket.sendto = _ap671_forbidden
socket.getaddrinfo = _ap671_forbidden
_client = types.ModuleType('src.llm_client')
_client.__file__ = '<AP671 forbidden client>'
_client.__getattr__ = _ap671_forbidden
sys.modules['src.llm_client'] = _client
for _probe in (lambda: socket.create_connection(('127.0.0.1', 9)),
               lambda: getattr(_client, 'generate')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('AP671 guard inactive')
'''


class RepoKernelManager(KernelManager):
    def format_kernel_cmd(self, extra_arguments=None):
        command = super().format_kernel_cmd(extra_arguments)
        command[0] = sys.executable
        return command


class TableParser(HTMLParser):
    """Read literal rendered cells (including empty strings), no read_html coercion."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('th', 'td') and self.row is not None:
            self.cell = ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def html_outputs(notebook):
    return [output.data['text/html'] for cell in notebook.cells
            if cell.cell_type == 'code' for output in cell.get('outputs', [])
            if 'text/html' in output.get('data', {})]


def parse_tables(notebook):
    tables = []
    for html in html_outputs(notebook):
        parser = TableParser()
        parser.feed(html)
        assert parser.rows, 'missing rendered table'
        header, *rows = parser.rows
        assert header[0] == ''  # pandas row index, not a data column
        assert all(len(row) == len(header) for row in rows), 'truncated HTML table'
        tables.append((header[1:], [dict(zip(header[1:], row[1:])) for row in rows]))
    return tables


def assert_frame_rendered(actual, frame):
    """All cells must match pandas display precision; missing telemetry is not zero."""
    columns, rows = actual
    assert columns == list(frame.columns)
    assert len(rows) == len(frame)
    for row, expected in zip(rows, frame.to_dict('records')):
        for column, value in expected.items():
            text = row[column]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if pd.isna(value):
                    assert text == 'NaN', (column, text)
                else:
                    assert float(text) == pytest.approx(value, abs=0.00000051)
            else:
                assert text == str(value), (column, text, value)


def reconcile(notebook):
    rendered = parse_tables(notebook)
    assert len(rendered) == 6
    enumeration = run_example()
    summary = enumeration['summary'].copy()
    summary['saved_call_fraction'] = summary.saved_calls / summary.baseline_calls
    assert_frame_rendered(rendered[4], summary)
    assert summary.cases.sum() == summary.equivalent.sum() == 810
    assert summary[['baseline_calls', 'prefix_calls', 'saved_calls']].sum().tolist() == [9264, 6751, 2513]

    paired, certificates, trace = [], [], []
    for case, responses in CASES.items():
        tape = synthetic_tape(responses)
        if case == 'unknown_telemetry':
            tape['local'][0] = ('11', {})
        result = compare_tape(tape)
        assert result['equivalent']
        for policy in ('baseline', 'prefix'):
            output = result[policy]
            paired.append(dict(case=case, policy=policy, review_status='not_reviewed',
                               answer=output['answer'], final_tier=output['final_tier'],
                               acceptance=result['prefix']['acceptance'], calls=output['calls_count'],
                               synthetic_cost_usd=output['cost_usd'], synthetic_latency_s=output['latency_s']))
            for position, step in enumerate(output['trace'], 1):
                trace.append(dict(case=case, policy=policy, call_number=position,
                                  tier=step['tier'], response=step['response']))
        for certificate in result['prefix']['decisions']:
            # Reconstruct the actual prefix from tape, not from conclusion JSON.
            tier, n = certificate['tier'], certificate['observed']
            observed = [step for step in result['prefix']['trace'] if step['tier'] == tier]
            assert len(observed) == n
            assert [step['response'] for step in observed] == [item[0] for item in tape[tier][:n]]
            counts = Counter(step['response'] for step in observed if step['response'])
            assert certificate['leader_count'] == max(counts.values(), default=0)
            assert certificate['remaining'] == 3 - n
            if certificate['decision'] == 'accept':
                assert certificate['leader_count'] >= 2
            elif certificate['decision'] == 'escalate':
                assert tier != 'pro' and certificate['leader_count'] + 3 - n < 2
            else:
                assert certificate['decision'] == 'fallback' and tier == 'pro' and n == 3
            certificates.append(dict(case=case, **certificate))
    paired = pd.DataFrame(paired)
    assert_frame_rendered(rendered[1], paired)
    assert_frame_rendered(rendered[2], pd.DataFrame(certificates))
    trace = pd.DataFrame(trace)
    assert_frame_rendered(rendered[3], trace.loc[trace.case.eq('pro_full_k_fallback')])
    complete = paired.loc[~paired.case.eq('unknown_telemetry')]
    totals = complete.groupby('policy', as_index=False).agg(
        cases=('case', 'size'), calls=('calls', 'sum'),
        synthetic_cost_usd=('synthetic_cost_usd', 'sum'),
        synthetic_latency_s=('synthetic_latency_s', 'sum'))
    assert_frame_rendered(rendered[5], totals)
    assert totals.calls.tolist() == [24, 19]
    assert totals.synthetic_latency_s.tolist() == [84, 60]
    unknown = [row for row in rendered[1][1] if row['case'] == 'unknown_telemetry']
    assert len(unknown) == 2
    assert all(row['synthetic_cost_usd'] == row['synthetic_latency_s'] == 'NaN' for row in unknown)


@pytest.fixture(scope='module')
def executed_kernel(tmp_path_factory):
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    client = NotebookClient(notebook, timeout=180, allow_errors=False,
                            kernel_manager_class=RepoKernelManager,
                            resources={'metadata': {'path': str(ROOT / 'notebooks')}})
    client.execute()
    code = [cell for cell in notebook.cells if cell.cell_type == 'code']
    assert [cell.execution_count for cell in code] == list(range(1, len(code) + 1))
    assert not [out for cell in code for out in cell.outputs if out.output_type == 'error']
    destination = tmp_path_factory.mktemp('prefix-rendered')
    nbformat.write(notebook, destination / 'executed.ipynb')
    (destination / 'tables.html').write_text('\n'.join(html_outputs(notebook)), encoding='utf-8')
    return notebook


def test_fresh_kernel_rendered_tables(executed_kernel):
    reconcile(executed_kernel)


@pytest.mark.parametrize('table_index,old,new', [
    (1, '<td>3</td>', '<td>999</td>'),
    (2, '<td>accept</td>', '<td>escalate</td>'),
    (4, '<td>81</td>', '<td>80</td>'),
    (1, '<td>NaN</td>', '<td>0</td>'),
])
def test_html_mutation_rejected_with_conclusion_unchanged(executed_kernel, table_index, old, new):
    mutated = deepcopy(executed_kernel)
    streams_before = [out.text for cell in mutated.cells if cell.cell_type == 'code'
                      for out in cell.outputs if out.output_type == 'stream']
    html = [out for cell in mutated.cells if cell.cell_type == 'code'
            for out in cell.outputs if 'text/html' in out.get('data', {})]
    assert old in html[table_index].data['text/html']
    html[table_index].data['text/html'] = html[table_index].data['text/html'].replace(old, new, 1)
    assert streams_before == [out.text for cell in mutated.cells if cell.cell_type == 'code'
                              for out in cell.outputs if out.output_type == 'stream']
    # The printed conclusion remains valid and unchanged; only HTML was corrupted.
    conclusion = json.loads(streams_before[-1])
    assert conclusion['saved_calls'] == 2513
    with pytest.raises(AssertionError):
        reconcile(mutated)
