"""AP247: independent witnesses, presentation-only filters, offline Run All."""
import hashlib
import itertools
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from eval.pareto_frontier import mark_pareto_frontier

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/77_pareto_witnesses_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap247')}

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in offline notebook')

    with pytest.MonkeyPatch.context() as patch:
        for obj, attr in [(socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                          (socket, 'create_connection'), (socket, 'getaddrinfo')]:
            patch.setattr(obj, attr, denied)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_all_witnesses_against_independent_oracle(executed):
    ns = executed
    # Build the relation directly from raw fixture, not helper output/status.
    expected = {(r['router_alias'], r['threshold']): set() for r in ns['fixture']}
    for victim, witness in itertools.permutations(ns['fixture'], 2):
        a, c = victim['accuracy'], victim['cost_usd']
        b, d = witness['accuracy'], witness['cost_usd']
        if None not in (a, b, c, d) and b >= a and d <= c and (b > a or d < c):
            expected[(victim['router_alias'], victim['threshold'])].add((witness['router_alias'], witness['threshold']))
    for row in ns['marked'].itertuples():
        assert set(row.dominance_witnesses) == expected[row.point_id]
        assert row.dominance_witnesses == tuple(sorted(expected[row.point_id]))
        missing = pd.isna(row.accuracy) or pd.isna(row.cost_usd)
        assert row.pareto_status == ('unavailable' if missing else 'dominated' if expected[row.point_id] else 'frontier')
    assert ns['observed']['frontier'] == 4
    assert ns['observed']['dominated'] == 3
    assert ns['observed']['unavailable'] == 2
    assert len(ns['witness_edges']) == 8
    assert len(ns['inspect_witnesses'](('R2_synthetic', .5))) == 4
    assert set(ns['frontier'].router_alias) >= {'R0_synthetic', 'R1_synthetic'}
    assert all(r['review_status'] == 'not_reviewed' for r in ns['fixture'])


def test_filter_never_recomputes_dominance(executed, monkeypatch):
    ns = executed
    def forbidden(*args, **kwargs):
        raise AssertionError('Filter must not recompute dominance')
    monkeypatch.setitem(ns, 'mark_pareto_frontier', forbidden)
    view = ns['router_view'](['R2_synthetic'])
    assert view.iloc[0].pareto_status == 'dominated'
    assert len(view.iloc[0].dominance_witnesses) == 4
    assert ns['frontier_view'](['R2_synthetic']).empty
    assert len(ns['inspect_witnesses'](('R2_synthetic', .5))) == 4
    assert ns['router_view']([]).empty
    with pytest.raises(ValueError, match='Unknown'):
        ns['inspect_witnesses'](('absent', .5))


@pytest.mark.parametrize('field,value,match', [
    ('ordered_scope_ids_sha256', 'f' * 64, 'different split/scope'),
    ('cost_basis', 'billed', 'Incompatible metric semantics'),
])
def test_incompatible_scope_or_basis_rejected(executed, field, value, match):
    bad = executed['table'].copy(deep=True)
    bad.loc[bad.index[-1], field] = value
    with pytest.raises(ValueError, match=match):
        mark_pareto_frontier(bad)
    assert field in executed['rejections']


def test_axes_missingness_hashes_and_artifacts(executed):
    ns = executed
    ax = ns['ax']
    assert 'USD / 20 synthetic IDs; modeled_non_billed' in ax.get_xlabel()
    assert 'correct / 20 synthetic IDs; fraction' in ax.get_ylabel()
    assert ax.get_legend() is not None
    assert sum(len(c.get_offsets()) for c in ax.collections) == 7
    assert not ax.lines
    assert len(ns['unavailable']) == 2
    assert ns['unavailable'][['accuracy', 'cost_usd']].isna().any(axis=1).all()
    assert ns['plotted'][['accuracy', 'cost_usd']].notna().all().all()
    assert (ns['plotted'].cost_usd == 0).sum() == 1
    assert ns['metadata']['fixture_sha256'] == ns['content_hash'](ns['fixture'])
    assert ns['metadata']['ordered_scope_ids_sha256'] == ns['content_hash'](ns['scope_ids'])
    manifest = json.loads((ns['OUT'] / 'artifact_manifest.json').read_text())
    assert {'frontier.png', 'marked.json', 'frontier.json', 'unavailable.json', 'witness_edges.json', 'report.md'} <= manifest.keys()
    for name, digest in manifest.items():
        assert hashlib.sha256((ns['OUT'] / name).read_bytes()).hexdigest() == digest


def test_saved_clean_run_and_actual_artifacts(executed):
    nb = nbformat.read(NOTEBOOK, 4)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    assert [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})] == [executed['observed']]
    artifact_root = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP247'
    latest = json.loads((artifact_root / 'latest.json').read_text())
    out = artifact_root / latest['run_id']
    assert hashlib.sha256((out / 'artifact_manifest.json').read_bytes()).hexdigest() == latest['manifest_sha256']
    for name, digest in json.loads((out / 'artifact_manifest.json').read_text()).items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    assert json.loads((out / 'observed.json').read_text()) == executed['observed']
