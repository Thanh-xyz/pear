"""Hand-calculated synthetic acceptance tests; no model calls."""
import copy
import json
import random
from pathlib import Path

import pandas as pd
import pytest

from notebooks.chain_label3_rescue_offline import analyze, make_fixture

ROOT = Path(__file__).resolve().parents[1]


def test_hand_counts_labels_errors_and_ids():
    records = make_fixture()
    assert len(records) == 80
    assert {r['split'] for r in records} == {'synthetic-val', 'synthetic-test'}
    assert {r['mode'] for r in records} == {'hint', 'full'}
    assert all(r['review_status'] == 'not_reviewed' for r in records)
    result = analyze(records)
    c = result['comparison']
    assert [c[k] for k in ('n_matched', 'n_pair_graded', 'n_error', 'n_unknown',
                           'n_left_only', 'n_right_only')] == [9, 7, 1, 1, 1, 1]
    s = c['label3']
    assert [s[k] for k in ('n_matched', 'n_pair_graded', 'n_error', 'n_unknown')] == [6, 4, 1, 1]
    assert all(s[k] == 1 for k in ('both_correct', 'left_only_correct',
                                  'right_only_correct', 'both_wrong',
                                  'incremental_right_rescues', 'lost_left_rescues'))
    assert s['left_accuracy'] == s['right_accuracy'] == .5
    assert s['delta_accuracy'] == 0
    assert s['n_label_metadata_unknown'] == 2
    assert set(result['rescues'].id) == {'rescued', 'lost'}
    assert dict(zip(result['rescues'].id, result['rescues'].outcome)) == {
        'rescued': 'right_only_correct', 'lost': 'left_only_correct'}
    assert set(result['unmatched'].id) == {'left-only', 'right-only'}
    assert set(result['label3'].id) == {'both', 'lost', 'rescued', 'wrong', 'error', 'unknown'}
    assert result['pairs'].set_index('id').loc['unknown', 'outcome'] is None


@pytest.mark.parametrize('seed', [0, 139, 888])
def test_permutation_and_other_mode_isolation(seed):
    records = make_fixture()
    baseline = analyze(records)
    random.Random(seed).shuffle(records)
    extra = copy.deepcopy([r for r in records if r['mode'] == 'hint'])
    for row in extra:
        row['id'] += '-extra'
        if not row.get('error'):
            row['correct'] = False
    changed = analyze(records + extra)
    assert changed['comparison'] == baseline['comparison']
    for name in ('pairs', 'label3', 'rescues', 'coverage', 'unmatched'):
        pd.testing.assert_frame_equal(changed[name], baseline[name])


def test_empty_scope_preserves_undefined():
    result = analyze(make_fixture(), split='absent')
    assert result['comparison']['label3']['n_pair_graded'] == 0
    assert result['comparison']['label3']['delta_accuracy'] is None
    assert result['rescues'].empty


def test_saved_notebook_outputs_and_artifact_parity():
    import base64
    nb = json.loads((ROOT / 'notebooks/66_chain_label3_rescue_offline.ipynb').read_text())
    code = [c for c in nb['cells'] if c['cell_type'] == 'code']
    assert all(c['execution_count'] is not None for c in code)
    outputs = [o for c in code for o in c['outputs']]
    assert not any(o['output_type'] == 'error' for o in outputs)
    art = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP139'
    images = [o['data']['image/png'] for o in outputs if 'image/png' in o.get('data', {})]
    assert len(images) == 1
    assert base64.b64decode(images[0]) == (art / 'label3_transitions.png').read_bytes()
    assert json.loads((art / 'comparison.json').read_text()) == analyze(make_fixture())['comparison']
    for name in ('coverage', 'rescues', 'unmatched'):
        expected = analyze(make_fixture())[name]
        pd.testing.assert_frame_equal(pd.read_csv(art / f'{name}.csv'), expected.reset_index(drop=True), check_dtype=False)
    # Saved visible tables must include actual helper counts, not just code text.
    html = '\n'.join(''.join(o.get('data', {}).get('text/html', [])) for o in outputs)
    assert 'incremental_right_rescues' in html and 'lost_left_rescues' in html
    assert 'right_only_correct' in html and 'not_reviewed' in html
