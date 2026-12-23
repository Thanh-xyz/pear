"""AP148: execute actual notebook presentation cells; compare with shared API."""
from copy import deepcopy
from pathlib import Path

import nbformat
import pandas as pd
import pytest

from eval.chain_eval import RUBRIC_CRITERIA, compute_judge_agreement
from eval.tutor_review_packet import agreement_records

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/67_tutor_packet_agreement_offline.ipynb'


@pytest.fixture
def view(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    codes = [c.source for c in nbformat.read(NOTEBOOK, as_version=4).cells if c.cell_type == 'code']
    ns = {}
    # Redirect only output path; execute the actual fixture and view logic.
    first = codes[0].replace("ART = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP148'", f'ART = Path({str(tmp_path)!r})')
    exec(compile(first, str(NOTEBOOK), 'exec'), ns)
    ns['display'] = lambda *args: None
    for source in codes[1:3]:
        exec(compile(source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_tables_match_module_by_identity(view):
    p, a, b = (view[k] for k in ('packet', 'ratings_a', 'ratings_b'))
    left = agreement_records(p, a, config='C3', reviewer_kind='fixture')
    right = agreement_records(p, b[::-1], config='C3', reviewer_kind='fixture')
    for mode, count in [('full', 3), ('hint', 1)]:
        expected = compute_judge_agreement([r for r in left if r['mode'] == mode], [r for r in right if r['mode'] == mode])
        assert view['results'][mode] == expected
        rows = view['filter_agreement'](mode).set_index('criterion')
        assert rows.loc['overall', 'n_pairs'] == count * 4
        for criterion in RUBRIC_CRITERIA:
            assert rows.loc[criterion, 'n_pairs'] == count
            for metric, value in expected['by_criterion'][criterion].items():
                actual = rows.loc[criterion, metric]
                assert pd.isna(actual) if value is None else actual == pytest.approx(value)
    assert view['filter_agreement']('full', 'clarity').iloc[0]['exact_agreement'] == 0
    assert all(item['review_status'] == 'not_reviewed' for item in p['items'])
    assert {r['reviewer_kind'] for r in a + b} == {'fixture'}


def test_rejections_null_and_order(view):
    assert len(view['rejections']) == 6
    assert all(r['outcome'] == 'rejected' for r in view['rejections'])
    assert all(r['pearson'] is None and r['spearman'] is None for r in view['undefined_records'])
    a, b = view['ratings_a'], view['ratings_b']
    before = deepcopy((view['packet'], a, b))
    assert view['packet_agreement'](a[::-1], b) == view['results']
    assert before == (view['packet'], a, b)
    assert view['undefined_results']['empty']['overall']['mae'] is None


def test_filters_are_copies(view):
    original = view['agreement_table'].copy(deep=True)
    view['filter_agreement']().loc[:, 'n_pairs'] = -1
    pd.testing.assert_frame_equal(original, view['agreement_table'])
    assert view['filter_agreement']('absent').empty


def test_saved_clean_outputs():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    codes = [c for c in notebook.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    assert not any(o.output_type == 'error' for c in codes for o in c.outputs)
    assert any('image/png' in o.get('data', {}) for c in codes for o in c.outputs)
