"""AP435: execute all cells offline, verify numerical crossover and invariants."""
from copy import deepcopy
import json
from pathlib import Path
import socket
import sys
import types

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_judge_author_label_bias_offline.ipynb'


@pytest.fixture(scope='module')
def ns():
    def denied(*args, **kwargs):
        raise AssertionError('network/default model client forbidden')
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, 'connect', denied)
        patch.setattr(socket.socket, 'connect_ex', denied)
        patch.setattr(socket, 'create_connection', denied)
        patch.setattr(socket, 'getaddrinfo', denied)
        client = types.ModuleType('src.llm_client')
        client.__getattr__ = denied
        patch.setitem(sys.modules, 'src.llm_client', client)
        patch.chdir(ROOT / 'notebooks')
        namespace = {'__name__': '__main__'}
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
        with pytest.raises(AssertionError):
            socket.create_connection(('example.com', 443))
        with pytest.raises(AssertionError):
            client.default_client()
    return namespace


def test_identity_and_fixed_position(ns):
    from eval.tutor_review_packet import _hash
    x = ns['experiment']
    d = x['design']
    assert len(d) == 32 and d.id.nunique() == 8
    assert all(isinstance(v, str) for v in d.id)
    for _, rows in d.groupby('id'):
        assert rows.position.nunique() == rows.payload_hash.nunique() == 1
        assert rows.review_id.nunique() == 1
        assert set(rows.assigned_label) == {'same_family', 'other_family'}
    assert d.query("condition == 'hidden'").displayed_label.eq('masked').all()
    assert ns['crossover'].A.ne(ns['crossover'].B).all()
    for item in x['packet']['items']:
        assert item['payload_hash'] == _hash(item['payload'])
        assert item['review_status'] == 'not_reviewed'
    assert _hash(x['commitment']) == x['lock_hash']
    changed = deepcopy(x['commitment'])
    changed['ratings'][0]['scores']['correctness'] = 5
    assert _hash(changed) != x['lock_hash']


def test_paired_scores_and_denominators(ns):
    summary, pairs = ns['summary'], ns['paired']
    assert len(summary) == 8 and len(pairs) == 64
    assert summary.n_ids.eq(8).all()
    assert summary.n_complete_pairs.eq(8).all()
    assert summary.n_expected_pairs.eq(8).all()
    assert pairs.complete.all()
    assert pairs.query("condition == 'visible'").delta_points.eq(1).all()
    assert pairs.query("condition == 'hidden'").delta_points.eq(0).all()
    cells = ns['experiment']['cells']
    assert cells.score.between(1, 5).all()
    # Balanced B-A cancels while within-ID same-other still detects the bonus.
    naive = cells.groupby(['condition', 'schedule']).score.mean().unstack()
    assert (naive.B - naive.A).eq(0).all()
    p = ns['provenance']
    assert p['synthetic_only'] and p['review_status'] == 'not_reviewed'
    assert p['live_calls'] == p['human_reviews'] == 0
    assert p['cost'] is p['usage'] is p['real_model_bias'] is None


def test_reproducibility_and_figure(ns):
    from notebooks.tutor_judge_author_label_bias_view import run_experiment
    rerun = run_experiment()
    assert rerun['lock_hash'] == ns['experiment']['lock_hash']
    pd.testing.assert_frame_equal(rerun['summary'], ns['summary'])
    ax = ns['ax']
    plotted = {line.get_label().split()[0]: list(line.get_ydata()) for line in ax.lines[:2]}
    assert plotted['visible'] == [1] * 4
    assert plotted['hidden'] == [0] * 4
    assert ax.get_legend() is not None
    assert 'rubric points' in ax.get_ylabel()
    assert '32/32' in ax.get_title()


def test_saved_kernel_outputs():
    import nbformat
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code)
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    assert 'not_reviewed' in json.dumps(outputs)
