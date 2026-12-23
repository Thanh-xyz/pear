"""AP394: offline execution, harness parity and saved numeric outputs."""
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from examples.llm_router_break_even_offline import run_example, run_scenario

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_router_break_even_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__'}
    def denied(*args, **kwargs):
        raise AssertionError('Network/default model client forbidden')
    with pytest.MonkeyPatch.context() as patch:
        for obj, attr in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                          (socket, 'create_connection'), (socket, 'getaddrinfo')):
            patch.setattr(obj, attr, denied)
        patch.setattr('src.routers.llm_router._default_client_factory', denied)
        patch.setattr('src.chains.chain._default_client_factory', denied)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_harness_parity_and_witness(executed):
    ns = executed
    assert ns['report'] == run_example()
    assert ns['sweep'] == [run_scenario(n) for n in range(1, 7)]
    table = ns['cost_table']
    assert table.requests_n.tolist() == [8] * 6
    assert table.net_benefit_usd_per_8_requests.tolist() == [-3, -2, -1, 0, 1, 2]
    assert table.gross_routing_benefit_usd_per_8_requests.tolist() == [1, 2, 3, 4, 5, 6]
    assert table.router_overhead_usd_per_8_requests.tolist() == [2] * 6
    assert table.extra_fallback_usd_per_8_requests.tolist() == [2] * 6
    for row, scenario in zip(table.to_dict('records'), ns['sweep']):
        assert row['first_solver_usd_per_8_requests'] == scenario['solver_cost_usd']
        assert row['adaptive_usd_per_8_requests'] == scenario['adaptive_cost_usd']
        assert row['baseline_usd_per_8_requests'] == 16
    witness = ns['witness']
    assert witness.benefit_before_router_usd_per_8_requests == 1
    assert witness.net_benefit_usd_per_8_requests == -1
    assert ns['q_star'] == .5


def test_unknown_provenance_and_plot(executed):
    ns = executed
    assert ns['unknown_summary']['unknown_calls'] == 1
    for key in ('router_cost_usd', 'adaptive_cost_usd', 'savings_usd'):
        assert ns['unknown_summary'][key] is None
    for key in ('measured_router_latency_s', 'measured_total_latency_s', 'real_cost_usd', 'real_val_accuracy'):
        assert ns['latency_scope'][key] is None
    assert ns['provenance']['review_status'] == 'not_reviewed'
    assert ns['SEED'] == 326
    assert ns['HARNESS_SHA256'] == hashlib.sha256((ROOT / 'examples/llm_router_break_even_offline.py').read_bytes()).hexdigest()
    assert ns['fixture_sha256'] == hashlib.sha256(json.dumps(run_example(), sort_keys=True, allow_nan=False).encode()).hexdigest()
    ax = ns['ax']
    assert 'fraction' in ax.get_xlabel()
    assert 'USD / 8 requests' in ax.get_ylabel()
    assert 'SYNTHETIC' in ax.get_title()
    labels = ax.get_legend_handles_labels()[1]
    assert any('Net loss region' in x for x in labels)
    assert any('Net saving region' in x for x in labels)
    assert ax.get_ylim()[0] < 0 < ax.get_ylim()[1]


def test_saved_clean_run_and_numeric_output(executed):
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    payloads = [o.get('data', {}).get('application/json') for o in outputs]
    payloads = [p for p in payloads if p is not None]
    saved = next(p['synthetic_cost_table'] for p in payloads if 'synthetic_cost_table' in p)
    # nbformat sorts JSON object keys when persisting MIME bundles.
    pd.testing.assert_frame_equal(pd.DataFrame(saved), executed['cost_table'], check_like=True)
    provenance = next(p for p in payloads if 'harness_sha256' in p)
    assert provenance == executed['provenance']
    missing = next(p for p in payloads if 'missing_usage_scenario' in p)
    assert missing['missing_usage_scenario'] == executed['unknown_summary']
    assert missing['latency_scope'] == executed['latency_scope']
    assert any('image/png' in o.get('data', {}) for o in outputs)
    prose = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    assert 'synthetic' in prose.lower() and 'not_reviewed' in prose
    assert 'not** completion' in prose and 'unknown/null' in prose
