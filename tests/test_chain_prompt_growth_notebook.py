"""AP392: saved outputs and per-attempt plot/ledger parity, no live clients."""
import hashlib
import json
from pathlib import Path
import socket

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/chain_prompt_growth_offline.ipynb'


def test_tables_plots_and_attempt_payloads(tmp_path, monkeypatch):
    from examples import chain_prompt_growth_offline as harness
    def denied(*args, **kwargs):
        raise AssertionError('AP392 forbids network/default client')
    monkeypatch.setattr('src.chains.chain._default_client_factory', denied)
    for name in ('connect', 'connect_ex', 'sendto', 'sendmsg', 'bind', 'listen'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
        monkeypatch.setattr(socket, name, denied)
    expected = harness.run_example()
    original, calls = harness.run_example, []
    def spy():
        calls.append(True)
        return original()
    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.chdir(tmp_path)
    ns = {'AP392_REPO_ROOT': ROOT}
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    try:
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert calls == [True] and ns['result'] == expected
        ledger, summary = ns['ledger'], ns['summary']
        assert summary.calls.tolist() == [4, 6, 10, 10]
        assert len(ledger) == 30 and not ledger.duplicated(['schedule', 'call_index']).any()
        for run in expected['runs']:
            rows = ledger.loc[ledger.schedule.eq(run['name'])]
            total = summary.loc[summary.schedule.eq(run['name'])].iloc[0]
            for observed, actual in zip(rows.to_dict('records'), run['ledger']):
                prompt = actual['prompt']
                assert observed['prompt_sha256'] == hashlib.sha256(prompt.encode()).hexdigest()
                assert observed['unicode_characters'] == len(prompt)
                assert observed['utf8_bytes'] == len(prompt.encode('utf-8'))
                for key in ('step', 'tier', 'attempt', 'call_index'):
                    assert observed[key] == actual[key]
                payloads = harness.expected_payloads(run['case'], actual['step'], actual['attempt'])
                for component, text in payloads.items():
                    assert observed[f'{component}_unicode_characters'] == len(text)
                    assert observed[f'{component}_utf8_bytes'] == len(text.encode())
                for attempt, feedback in enumerate(run['case']['feedback'], 2):
                    assert (feedback in prompt) == (actual['step'] == 'solve' and actual['attempt'] == attempt)
                for metric in harness.METRICS:
                    assert sum(observed[f'{c}_{metric}'] for c in ns['components']) == observed[metric]
            for metric in harness.METRICS:
                assert total[metric] == rows[metric].sum() == run['totals'][metric]
            for key in ('input_tokens', 'cost_usd', 'latency_s'):
                assert total[f'synthetic_{key}'] == run['result'][key]
            assert total.measured_real_tokens is total.measured_real_cost_usd is None
        for col, run in enumerate(expected['runs']):
            rows = ledger.loc[ledger.schedule.eq(run['name'])]
            for row_index, metric in enumerate(harness.METRICS):
                ax = ns['axes'][row_index, col]
                data = ns['plot_tables'][(run['name'], metric)]
                assert list(data.columns) == ns['components']
                for container, component in zip(ax.containers, ns['components']):
                    heights = [bar.get_height() for bar in container]
                    assert heights == pytest.approx(rows[f'{component}_{metric}'].tolist())
                    assert heights == pytest.approx(data[component].tolist())
                assert data.sum(axis=1).tolist() == rows[metric].tolist()
                assert ax.get_ylim()[0] == 0
                assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
                assert len(ax.get_xticklabels()) == len(rows)
        pd.testing.assert_frame_equal(ns['filtered_ledger'], ledger.loc[(ledger.schedule == 'long_feedback') & (ledger.step == 'solve')])
        assert summary.iloc[-1].calls == summary.iloc[-2].calls == 10
        assert summary.iloc[-1].utf8_bytes > summary.iloc[-2].utf8_bytes
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_clean_output_and_provenance():
    from examples.chain_prompt_growth_offline import run_example
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    provenance = json.loads(''.join(o.get('text', '') for o in cells[0].outputs if o.output_type == 'stream'))
    assert provenance['review_status'] == 'not_reviewed'
    assert provenance['seed'] is None and provenance['deterministic'] is True
    assert provenance['telemetry_origin'] == 'synthetic_client_fixture'
    for key in ('measured_real_tokens', 'measured_real_cost_usd', 'measured_real_latency_s'):
        assert provenance[key] is None
    for path, sha in provenance['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == sha
    result = run_example()
    assert provenance['payload_sha256'] == hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    saved_html = ''.join(o.get('data', {}).get('text/html', '') for c in cells for o in c.outputs)
    assert '<td>long_feedback</td>' in saved_html
    for run in result['runs']:
        for row in run['ledger']:
            assert row['prompt_sha256'] in saved_html
            assert str(row['utf8_bytes']) in saved_html
