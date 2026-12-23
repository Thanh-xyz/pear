"""AP646: reconcile displayed endpoints, accounting and plot against one call tape.

Only an in-memory notebook copy is instrumented. No output marker or notebook
summary is used as an oracle for the four distinct mechanism endpoints.
"""
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/verify_feedback_control_offline.ipynb"
MIME = "application/vnd.ap646+json"
METRICS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
ENDPOINTS = ("error_detected", "feedback_delivered", "answer_changed", "synthetic_correct")
KEYS = ("id", "config", "arm")

BOOTSTRAP = r'''
import socket
def _deny(*args, **kwargs):
    raise AssertionError('AP646 offline guard')
socket.socket.connect = _deny
socket.socket.connect_ex = _deny
socket.create_connection = _deny
socket.getaddrinfo = _deny
try:
    socket.create_connection(('192.0.2.1', 443))
except AssertionError as exc:
    assert str(exc) == 'AP646 offline guard'
else:
    raise AssertionError('network guard missing')
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd()))
# Install before any notebook/harness import; never construct a default client.
import src.chains.chain as _chain
_chain._default_client_factory = _deny
from examples import verify_feedback_ablation_offline as _harness
_run_example = _harness.run_example
_run_count = 0
def _spy(*args, **kwargs):
    global _run_count
    _run_count += 1
    return _run_example(*args, **kwargs)
_harness.run_example = _spy
if UNKNOWN_TELEMETRY:
    _factory_call = _harness.RuleFactory.__call__
    def _client_with_missing(self, tier):
        client = _factory_call(self, tier)
        generate = client.generate
        def missing(prompt):
            response = generate(prompt)
            if len(self.ledger) == 1:
                for metric in _harness.METRICS:
                    response[metric] = None
                    self.ledger[-1]['response'][metric] = None
            return response
        client.generate = missing
        return client
    _harness.RuleFactory.__call__ = _client_with_missing
import IPython.display as _display_module
import pandas as _pd
import matplotlib.pyplot as _plt
_original_display = _display_module.display
def _emit(value):
    _original_display({'application/vnd.ap646+json': value}, raw=True)
def _capture(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _pd.DataFrame):
            _emit({'kind': 'table', 'split': obj.to_json(orient='split', double_precision=15)})
    return _original_display(*objects, **kwargs)
_display_module.display = _capture
_original_show = _plt.show
def _show(*args, **kwargs):
    for number in _plt.get_fignums():
        for axis in _plt.figure(number).axes:
            _emit({'kind': 'plot', 'heights': [float(p.get_height()) for p in axis.patches],
                   'labels': [t.get_text() for t in axis.texts],
                   'ticks': [t.get_text() for t in axis.get_xticklabels()],
                   'xlabel': axis.get_xlabel(), 'ylabel': axis.get_ylabel(),
                   'ylim': list(axis.get_ylim()),
                   'legend': [t.get_text() for t in axis.get_legend().get_texts()]})
    return _original_show(*args, **kwargs)
_plt.show = _show
'''


@pytest.fixture(scope="module", params=[False, True], ids=["fixture", "unknown-telemetry"])
def captured(request):
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        f"UNKNOWN_TELEMETRY = {request.param!r}\n" + BOOTSTRAP))
    nb.cells.append(nbformat.v4.new_code_cell('''
_count_before_selection = _run_count
_selection_before = deepcopy(cached)
for _id, _config, _arm in [('stubborn', 'C2-mix', 'ignore_feedback'),
                          ('unknown', 'C2', 'responsive')]:
    display(filter_cached(_id, _config, _arm))
assert _count_before_selection == _run_count == 1
assert cached == _selection_before
_emit({'kind': 'tape', 'cached': cached, 'gold': harness.GOLD,
       'run_count': _run_count, 'unknown_telemetry': UNKNOWN_TELEMETRY})
'''))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3",
                       resources={"metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original, "source notebook must remain byte-identical"
    outputs = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert any("image/png" in o.get("data", {}) for o in outputs)
    assert all(c.execution_count is not None for c in nb.cells if c.cell_type == "code")
    return [o["data"][MIME] for o in outputs if MIME in o.get("data", {})]


def _frame(item):
    return pd.read_json(StringIO(item["split"]), orient="split", precise_float=True)


def _total(values):
    return None if any(v is None for v in values) else sum(values)


def _number(actual, expected):
    if expected is None:
        assert pd.isna(actual)
    else:
        assert actual == pytest.approx(expected, abs=1e-12)


def _reconcile(capture):
    assert [c['kind'] for c in capture] == ['table'] * 5 + ['plot'] + ['table'] * 3 + ['tape']
    tables = [_frame(c) for c in capture if c['kind'] == 'table']
    metadata, rows, summary, accounting, totals, *selections = tables
    plot = next(c for c in capture if c['kind'] == 'plot')
    tape = capture[-1]
    cached = tape['cached']
    assert tape['run_count'] == 1
    from examples import verify_feedback_ablation_offline as harness
    assert cached['fixture'] == harness.fixed_fixture()
    assert tape['gold'] == harness.GOLD
    assert metadata.iloc[0]['fixture_sha256'] == harness.fixture_hash(cached['fixture'])
    assert metadata.iloc[0]['scoring_sha256'] == harness.fixture_hash(tape['gold'])
    assert metadata.iloc[0]['review_status'] == 'not_reviewed'
    cases = {c['id']: c for c in cached['fixture']['cases']}
    assert {tuple(r[k] for k in KEYS) for r in cached['runs']} == {
        (case, config, arm) for case in cases
        for config in harness.CONFIGS for arm in harness.ARMS}
    assert len(rows) == len(accounting) == len(cached['runs']) == 12
    assert not rows.duplicated(list(KEYS)).any()
    assert not accounting.duplicated(list(KEYS)).any()
    expected_groups = {}
    all_metrics = {m: [] for m in METRICS}
    total_calls = 0
    for run in cached['runs']:
        key = tuple(run[k] for k in KEYS)
        part = rows.loc[(rows[list(KEYS)] == key).all(axis=1)]
        acc = accounting.loc[(accounting[list(KEYS)] == key).all(axis=1)]
        assert len(part) == len(acc) == 1
        row, account = part.iloc[0], acc.iloc[0]
        ledger, result = run['ledger'], run['result']
        solves = [c for c in ledger if c['step'] == 'solve']
        verifies = [c for c in ledger if c['step'] == 'verify']
        verdict = json.loads(verifies[0]['response']['text'])
        case = cases[run['id']]
        # Independently derive each endpoint from fixture and transport tape.
        expected = dict(error_detected=verdict['hop_le'] is False,
                        feedback_delivered=any(case['feedback'] in c['prompt'] for c in solves[1:]),
                        answer_changed=solves[0]['response']['text'] != solves[-1]['response']['text'],
                        synthetic_correct=solves[-1]['response']['text'] == 'Đáp án: ' + tape['gold'][run['id']])
        for endpoint, value in expected.items():
            assert row['correct' if endpoint == 'synthetic_correct' else endpoint] == value
        group = expected_groups.setdefault(key[1:], dict(n_runs=0, calls=0, **dict.fromkeys(ENDPOINTS, 0)))
        group['n_runs'] += 1
        group['calls'] += len(ledger)
        for endpoint in ENDPOINTS:
            group[endpoint] += expected[endpoint]
        count = len(ledger)
        assert row['calls'] == result['total_calls'] == len(result['traces']) == count
        assert count == (3 if run['id'] == 'unknown' else 5)
        assert account['verify_loops'] == len(verifies)
        for field in ('row_calls', 'result_calls', 'ledger_calls', 'trace_calls'):
            assert account[field] == count
        total_calls += count
        for call, trace in zip(ledger, result['traces']):
            assert (call['step'], call['tier'], call['response']['text']) == (trace['step'], trace['tier'], trace['text'])
            for metric in METRICS:
                assert trace[metric] == call['response'][metric]
        for metric in METRICS:
            values = [c['response'][metric] for c in ledger]
            expected_total = _total(values)
            for actual in (row[metric], result[metric], account[metric]):
                _number(actual, expected_total)
            all_metrics[metric].extend(values)
    assert total_calls == 52
    for field in ('row_calls', 'result_calls', 'ledger_calls', 'trace_calls'):
        assert totals.iloc[0][field] == total_calls
    for metric in METRICS:
        _number(totals.iloc[0][metric], _total(all_metrics[metric]))
    for metric, baseline in zip(METRICS, [572, 364, 104, None, 13]):
        _number(totals.iloc[0][metric], None if tape['unknown_telemetry'] else baseline)
    assert len(summary) == len(expected_groups) == 4
    heights, labels, legends = [], [], []
    for group in summary.to_dict('records'):
        expected = expected_groups[(group['config'], group['arm'])]
        for field, value in expected.items():
            assert group[field] == value
        heights.extend(expected[m] for m in ENDPOINTS)
        labels.extend(f"{expected[m]}/{expected['n_runs']}" for m in ENDPOINTS)
        legends.append(group['config'] + ' / ' + group['arm'])
    assert plot['heights'] == heights
    assert plot['labels'] == labels
    assert plot['legend'] == legends and plot['ticks'] == list(ENDPOINTS)
    assert plot['ylim'][0] == 0 and plot['xlabel'] and 'count' in plot['ylabel']
    for selected, selector in zip(selections, [('repair', 'C2', None),
                                              ('stubborn', 'C2-mix', 'ignore_feedback'),
                                              ('unknown', 'C2', 'responsive')]):
        expected_rows = []
        for run in cached['runs']:
            if any(v is not None and run[k] != v for k, v in zip(KEYS, selector)):
                continue
            for index, (call, trace) in enumerate(zip(run['ledger'], run['result']['traces']), 1):
                expected_rows.append(dict(**{k: run[k] for k in KEYS}, call_index=index,
                    step=call['step'], tier=call['tier'], attempt=trace['attempt'],
                    prompt=call['prompt'], response=call['response']['text'],
                    parsed_json=json.dumps(trace.get('parsed_json'), ensure_ascii=False),
                    review_status='not_reviewed', **{m: call['response'][m] for m in METRICS}))
        expected_frame = pd.DataFrame(expected_rows)
        # JSON transport uses null while read_json may select NaN: normalize
        # explicitly rather than relying on pandas' deprecated null equality.
        selected = selected.astype(object).where(selected.notna(), None)
        expected_frame = expected_frame.astype(object).where(expected_frame.notna(), None)
        pd.testing.assert_frame_equal(selected, expected_frame, check_dtype=False)


def test_displayed_tables_plot_and_selected_trace(captured):
    _reconcile(captured)


@pytest.mark.parametrize('mutation', ['endpoint', 'denominator', 'plot_height', 'plot_label'])
def test_negative_controls_reject_output_corruption(captured, mutation):
    corrupted = deepcopy(captured)
    if mutation in ('endpoint', 'denominator'):
        table = corrupted[2]
        split = json.loads(table['split'])
        field = 'feedback_delivered' if mutation == 'endpoint' else 'n_runs'
        split['data'][0][split['columns'].index(field)] += 1
        table['split'] = json.dumps(split)
    else:
        plot = next(c for c in corrupted if c['kind'] == 'plot')
        if mutation == 'plot_height':
            plot['heights'][0] += 1
        else:
            plot['labels'][0] = '2/99'
    with pytest.raises(AssertionError):
        _reconcile(corrupted)
