"""AP451: independent pair oracle, clean-kernel offline and saved-output QA."""
from pathlib import Path
import json

import nbformat
from nbclient import NotebookClient
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/loso_fold_score_comparability_offline.ipynb"


def test_fixed_transforms_preserve_all_within_fold_comparisons():
    """Check the helper's fixed-scale contract, including ties, independently."""
    from notebooks.loso_fold_score_comparability_view import TRANSFORMS, build_witness

    expected = {
        'synthetic-A': (0.1, 0.0),
        'synthetic-B': (0.1, 0.25),
        'synthetic-C': (0.1, 0.5),
        'synthetic-D': (0.1, 0.75),
    }
    assert TRANSFORMS == expected
    payload, scores, folds, summary, _ = build_witness()
    assert payload['transforms'] == expected
    assert scores.id.map(type).eq(str).all()
    assert scores.groupby('fold').size().to_dict() == dict(zip(expected, (4, 6, 8, 10)))
    for source, (slope, offset) in expected.items():
        group = scores.loc[scores.source.eq(source)]
        before = group.score_before.to_numpy()
        after = group.score_after.to_numpy()
        np.testing.assert_allclose(after, slope * before + offset, rtol=0, atol=1e-15)
        np.testing.assert_array_equal(
            np.sign(before[:, None] - before[None, :]),
            np.sign(after[:, None] - after[None, :]),
        )
    for scenario in ('before', 'after'):
        per_fold = folds.loc[folds.scenario.eq(scenario)]
        row = summary.loc[summary.scenario.eq(scenario)].iloc[0]
        assert np.isclose(row.macro_fold_auc, per_fold.auc.mean())
        assert np.isclose(row.row_weighted_fold_auc,
                          np.average(per_fold.auc, weights=per_fold.n_eval))
        assert np.isclose(row.within_pair_weighted_auc,
                          np.average(per_fold.auc, weights=per_fold.positive_negative_pairs))


def test_independent_pairs_and_fitting():
    from notebooks.loso_fold_score_comparability_view import build_witness
    from examples.source_stratified_auc_offline import analyze_auc
    payload, scores, folds, summary, components = build_witness()
    assert scores.id.is_unique and len(scores) == 28
    assert scores.review_status.eq("not_reviewed").all()
    assert folds.query("scenario == 'before'").positive_negative_pairs.tolist() == [4, 9, 16, 25]
    assert len(set(scores.model)) == 4
    for fold in payload['fitted_report']['folds']:
        assert {r['source'] for r in fold['fit_rows']}.isdisjoint({fold['held_out_source']})
        assert fold['n_eval_classes'] == fold['n_train_classes'] == 2
        assert not ({r['id'] for r in fold['fit_rows']} & {r['id'] for r in fold['eval_rows']})
    for scenario in ('before', 'after'):
        for kind in ('within', 'between'):
            signs = []
            for pos in scores.loc[scores.target.eq(1)].to_dict('records'):
                for neg in scores.loc[scores.target.eq(0)].to_dict('records'):
                    if (pos['fold'] == neg['fold']) == (kind == 'within'):
                        signs.append(np.sign(pos[f'score_{scenario}'] - neg[f'score_{scenario}']))
            row = components.loc[components.scenario.eq(scenario) & components.kind.eq(kind)].iloc[0]
            assert row.pairs == len(signs)
            assert row.concordant == signs.count(1)
            assert row.discordant == signs.count(-1)
            assert row.ties == signs.count(0)
        rows = components.loc[components.scenario.eq(scenario)]
        value = summary.loc[summary.scenario.eq(scenario), 'pooled_oof_auc'].iloc[0]
        assert np.isclose(rows.credit.sum() / 196, value)
    assert summary.macro_fold_auc.nunique() == 1
    assert summary.pooled_oof_auc.nunique() == 2
    assert len(set(summary.iloc[0][['macro_fold_auc', 'row_weighted_fold_auc', 'within_pair_weighted_auc']])) == 3
    common = scores[['id', 'source', 'target']].assign(score=2 * scores.score_before + 7)
    assert np.isclose(analyze_auc(common)['pooled_auc'], summary.pooled_oof_auc.iloc[0])
    assert build_witness()[0] == payload


def test_clean_kernel_offline():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    guard = '''
import socket
def denied(*args, **kwargs):
    raise AssertionError('AP451 network forbidden')
socket.socket.connect = socket.socket.connect_ex = denied
socket.create_connection = socket.getaddrinfo = denied
from examples import loso_single_class_offline as harness
original = harness.run_example
calls = []
def spy(*args, **kwargs):
    calls.append(kwargs['seed'])
    return original(*args, **kwargs)
harness.run_example = spy
'''
    nb.cells.insert(0, nbformat.v4.new_code_cell(guard))
    nb.cells.append(nbformat.v4.new_code_cell('''
assert calls == [451]
assert len(axes) == 2
assert axes[1].get_ylim() == (0., 1.)
assert all(ax.get_xlabel() and ax.get_ylabel() and ax.get_legend() for ax in axes)
for container, key in zip(axes[1].containers, ['macro_fold_auc', 'pooled_oof_auc']):
    assert all(abs(bar.get_height() - expected) < 1e-12 for bar, expected in zip(container, summary[key]))
assert len(axes[0].collections) == 2
print('AP451 clean offline kernel PASS')
'''))
    result = NotebookClient(nb, timeout=120, kernel_name='python3',
                            resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in result.cells if c.cell_type == 'code' for o in c.outputs]
    assert any('AP451 clean offline kernel PASS' in o.get('text', '') for o in outputs)


def test_saved_outputs_match_recomputation():
    from notebooks.loso_fold_score_comparability_view import build_witness
    payload = build_witness()[0]
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    records = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})]
    assert records[0]['fixture_sha256'] == payload['fixture_sha256']
    assert records[1] == {k: payload[k] for k in ('scores', 'folds', 'summary', 'components')}
    json.dumps(records, allow_nan=False)
