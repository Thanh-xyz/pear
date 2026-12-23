"""AP474: interface regression, synthetic only; deny network during cell execution."""
import copy
import hashlib
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

from eval.error_review_merge import merge_reviews

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/error_review_merge_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    import matplotlib
    matplotlib.use('Agg')
    with pytest.MonkeyPatch.context() as mp:
        def denied(*args, **kwargs):
            raise AssertionError('Notebook must remain offline')
        for name in ('create_connection', 'getaddrinfo'):
            mp.setattr(socket, name, denied)
        for name in ('connect', 'connect_ex'):
            mp.setattr(socket.socket, name, denied)
        mp.chdir(ROOT / 'notebooks')
        ns = {}
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        yield ns
        ns['plt'].close('all')


def test_saved_and_clean_kernel_outputs():
    import nbformat
    from nbclient import NotebookClient
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = copy.deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    executed = NotebookClient(fresh, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    for nb in (saved, executed):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert [c.execution_count for c in cells] == list(range(1, 7))
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert sum('text/html' in o.get('data', {}) for o in outputs) == 9
        assert 'not_reviewed' in json.dumps(outputs)


def test_helper_parity_provenance_and_counts(namespace):
    ns = namespace
    result = ns['result']
    expected = merge_reviews(ns['reference'], ns['submissions'])
    for key, value in expected.items():
        if isinstance(value, pd.DataFrame):
            pd.testing.assert_frame_equal(result[key], value)
        else:
            assert result[key] == value
    assert ns['reference'] == ns['reference_before']
    assert ns['submissions'] == ns['submissions_before']
    assert all(c['review_status'] == 'not_reviewed' for c in ns['reference']['cases'])
    assert ns['fixture_sha256'] == hashlib.sha256(json.dumps(
        ns['rows'], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert ns['SEED'] == 42
    assert (result['n_rows'], result['n_reviews'], result['n_not_reviewed_rows']) == (8, 5, 3)
    assert (result['n_cases_with_review'], result['n_cases_without_review'],
            result['n_cases_requiring_reconciliation']) == (3, 1, 1)
    hashes = {c['id']: c['source_hash'] for c in ns['reference']['cases']}
    assert all(r.source_hash == hashes[r.id] for r in ns['reviews'].itertuples())
    assert set(ns['reviews']['id']) == {'0001', '0002', '0003', '0004'}
    assert ns['summary'].iloc[0].independent_people == 'unknown'


def test_drafts_identical_comments_filters_and_order(namespace):
    ns = namespace
    cases = ns['by_case'].set_index('id')
    assert cases.n_reviews.tolist() == [0, 2, 2, 1]
    assert cases.n_distinct_review_contents.tolist() == [0, 1, 2, 1]
    assert ns['conflicts']['id'].tolist() == ['0003']
    drafts = ns['filtered_reviews']
    assert ns['status_filter'] == 'not_reviewed'
    assert len(drafts) == 3 and drafts.review_status.eq('not_reviewed').all()
    assert drafts.loc[drafts.id.eq('0004'), 'comment'].str.contains('reviewed').all()
    assert len(ns['permutation_checks']) == 2
    assert all(c['invariant'] for c in ns['permutation_checks'])
    assert ns['submission_table'].total_rows.tolist() == [4, 4]
    assert ns['submission_table']['reviewed'].tolist() == [2, 3]


def test_negative_controls_and_chart_semantics(namespace):
    ns = namespace
    controls = ns['negative_controls']
    assert set(controls.control) == {'source_payload', 'source_hash', 'duplicate_submission_id',
                                    'invalid_reference', 'different_valid_reference'}
    assert controls.rejected.all() and controls.exception.eq('ValueError').all()
    for ax, heights in zip(ns['axes'], ([3, 1], [1, 3])):
        assert [p.get_height() for p in ax.patches] == heights
        assert ax.get_ylim()[0] == 0
        assert ax.get_xlabel() == 'Case category'
        assert ax.get_ylabel() == 'Cases (count)'
        assert 'N=4' in ax.get_legend().get_texts()[0].get_text()
        assert all('/4' in t.get_text() for t in ax.texts)
