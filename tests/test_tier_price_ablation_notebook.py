"""AP126: guarded offline execution, direct delegation and persisted UI evidence."""
import builtins
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/61_tier_price_ablation_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    import eval.ablation as helper
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap126')}
    calls = {'tiers': 0, 'price': 0}
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in {'requests', 'httpx', 'openai', 'transformers', 'torch', 'huggingface_hub'}:
            raise AssertionError('API/backend forbidden: ' + name)
        return original_import(name, *args, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')

    def wrap(name, func):
        def spy(frame, *args, **kwargs):
            assert set(frame.split) == {'val'}
            calls[name] += 1
            return func(frame, *args, **kwargs)
        return spy

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded_import)
        for target, attr in [(socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                             (socket, 'create_connection'), (socket, 'getaddrinfo')]:
            patch.setattr(target, attr, denied)
        patch.setattr(helper, 'run_tier_count_ablation', wrap('tiers', helper.run_tier_count_ablation))
        patch.setattr(helper, 'run_price_sensitivity_ablation', wrap('price', helper.run_price_sensitivity_ablation))
        for cell in nbformat.read(NOTEBOOK, 4).cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    assert calls == {'tiers': 5, 'price': 5}
    return ns


def test_direct_helpers_and_hand_results(executed):
    ns = executed
    assert ns['comparison'].local_cost_savings_usd.tolist() == [12, 6, 8, 0]
    assert ns['price'].optimal_tau.tolist() == [.5, .7]
    assert ns['price'].total_cost_usd.tolist() == [6, 4]
    assert ns['selected'].review_status.eq('not_reviewed').all()
    assert ns['metadata']['n_val'] == 4
    assert ns['metadata']['fixture_sha256'] == ns['digest'](ns['fixture'])
    assert ns['metadata']['config_sha256'] == ns['digest'](ns['config'])


@pytest.mark.parametrize('case', ['unknown_selected_cost', 'unknown_pro_baseline', 'infeasible_grid'])
def test_unknown_and_infeasible_not_zero(executed, case):
    rows = executed['edges'].loc[lambda x: x.case.eq(case)]
    assert len(rows) == 2
    assert rows[['optimal_tau', 'achieved_accuracy', 'total_cost_usd', 'cost_ratio_vs_b2']].isna().all().all()
    if case == 'unknown_pro_baseline':
        assert rows.b2_cost_usd.isna().all()
    lines = executed['axes'][1].lines
    assert np.isnan(lines[['unknown_selected_cost', 'unknown_pro_baseline', 'infeasible_grid'].index(case)+1].get_ydata()).all()


def test_zero_cost_and_unknown_gaps(executed):
    ns = executed
    zero = ns['edges'].loc[lambda x: x.case.eq('zero_cost')]
    assert zero.optimal_tau.tolist() == [.5, .5]
    assert zero.total_cost_usd.tolist() == [0, 0]
    assert zero.cost_ratio_vs_b2.isna().all()
    assert ns['edge_tiers']['zero_cost']['comparison'].local_cost_savings_pct.isna().all()
    assert np.isnan(ns['axes'][0].lines[1].get_ydata()[:3]).all()


def test_artifacts_units_and_hashes(executed):
    ns = executed
    out = ns['out']
    manifest = json.loads((out / 'manifest.json').read_text())
    assert len(manifest) == 11
    for name, sha in manifest.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == sha
    assert json.loads((out / 'results.json').read_text()) == ns['report']
    for name, table in ns['tables'].items():
        loaded = pd.read_csv(out / f'{name}.csv', na_values=['unknown'])
        assert loaded.shape == table.shape
        assert loaded.isna().sum().to_dict() == table.isna().sum().to_dict()
    assert (out / 'savings_tau.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    for ax, unit in zip(ns['axes'], ['USD / 4 val rows', 'unitless']):
        assert unit in ax.get_ylabel()
        assert 'unitless' in ax.get_xlabel()
        assert ax.get_ylim()[0] == 0 and ax.get_legend() is not None


def test_saved_clean_run_all():
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells)+1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    metadata = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})]
    assert len(metadata) == 1 and metadata[0]['selection_split'] == 'val'
    text = '\n'.join(o.get('data', {}).get('text/html', '') for o in outputs)
    for term in ['unknown: Pro baseline cost', 'infeasible: accuracy', 'zero USD', 'not_reviewed']:
        assert term in text
