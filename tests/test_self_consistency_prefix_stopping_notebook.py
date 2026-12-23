"""Execute the notebook offline and inspect computed tables, not prose claims."""
import hashlib
import json
from pathlib import Path
import socket
import sys
import types

import nbformat
import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_prefix_stopping_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    def forbidden(*args, **kwargs):
        raise AssertionError('network/default model client forbidden')

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket, 'create_connection', forbidden)
        patch.setattr(socket.socket, 'connect', forbidden)
        client = types.ModuleType('src.llm_client')
        client.__getattr__ = forbidden
        patch.setitem(sys.modules, 'src.llm_client', client)
        patch.chdir(ROOT / 'notebooks')
        namespace = {'__name__': '__main__'}
        notebook = nbformat.read(NOTEBOOK, as_version=4)
        for index, cell in enumerate(notebook.cells):
            if cell.cell_type == 'code':
                exec(compile(cell.source, f'{NOTEBOOK.name}:cell{index}', 'exec'), namespace)
    return namespace


def test_fixture_and_enumeration(executed):
    data = executed
    assert data['fixture_sha256'] == '0b8e509c67a551e4b8ba2c4870fdce9652ce69b958aa74c7d1793277ca450388'
    assert data['fixture_sha256'] == hashlib.sha256(
        json.dumps(data['experiment']['fixture'], sort_keys=True).encode()).hexdigest()
    assert data['summary']['cases'].tolist() == [81, 729]
    assert data['table']['equivalent'].all()
    assert data['conclusion']['saved_calls'] == 2513
    assert data['conclusion']['baseline_calls'] == 9264
    assert data['conclusion']['prefix_calls'] == 6751
    assert data['conclusion']['synthetic_saved_cost_usd'] == pytest.approx(18.852)
    assert data['conclusion']['synthetic_saved_latency_s'] == 18852


def test_paired_outputs_and_certificates(executed):
    data = executed
    assert len(data['paired']) == 10
    for _, pair in data['paired'].groupby('case'):
        assert len(pair) == 2
        for column in ('answer', 'final_tier', 'acceptance'):
            assert pair[column].nunique() == 1
    for _, decision in data['decisions'].iterrows():
        if decision['decision'] == 'escalate':
            assert decision['tier'] != 'pro'
            assert decision['leader_count'] + decision['remaining'] < 2
        elif decision['decision'] == 'accept':
            assert decision['leader_count'] >= 2
        else:
            assert decision['tier'] == 'pro'
            assert decision['observed'] == 3
    fallback = data['call_trace'].query("case == 'pro_full_k_fallback' and policy == 'prefix' and tier == 'pro'")
    assert fallback['response'].tolist() == ['', '', '11']
    assert data['comparisons']['early_accept']['saved']['calls'] == 1


def test_unknowns_and_total_units(executed):
    data = executed
    unknown = data['paired'].query("case == 'unknown_telemetry'")
    assert unknown['synthetic_cost_usd'].isna().all()
    assert unknown['synthetic_latency_s'].isna().all()
    assert data['conclusion']['real_correctness'] is None
    assert data['provenance']['token_usage'] is None
    assert data['paired']['review_status'].eq('not_reviewed').all()
    totals = data['telemetry_totals'].set_index('policy')
    assert totals.loc['baseline', 'cases'] == totals.loc['prefix', 'cases'] == 4
    assert totals.loc['baseline', 'calls'] == 24
    assert totals.loc['prefix', 'calls'] == 19
    assert totals.loc['baseline', 'synthetic_latency_s'] == 84
    assert totals.loc['prefix', 'synthetic_latency_s'] == 60
    assert totals.loc['baseline', 'synthetic_cost_usd'] == pytest.approx(.084)
    assert totals.loc['prefix', 'synthetic_cost_usd'] == pytest.approx(.060)
