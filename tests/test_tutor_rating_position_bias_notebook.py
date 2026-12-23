"""AP305: notebook parity, offline execution, pairing and presentation boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_rating_position_bias_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    # Execute every code cell in order with outbound access denied. Unlike a
    # blanket socket ban, this does not interfere with Jupyter's local transport.
    from unittest.mock import patch
    def denied(*args, **kwargs):
        raise AssertionError('AP305 network forbidden')
    ns = {}
    with patch.object(socket.socket, 'connect', denied), \
            patch.object(socket.socket, 'connect_ex', denied), \
            patch('socket.create_connection', denied), patch('socket.getaddrinfo', denied):
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        with pytest.raises(AssertionError, match='network forbidden'):
            socket.create_connection(('example.com', 443))
    yield ns
    ns['plt'].close('all')


def test_clean_kernel_and_saved_outputs():
    import nbformat
    from nbclient import NotebookClient
    executed = NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                              kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT / 'notebooks')}}).execute()
    for notebook in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        code = [c for c in notebook.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        rendered = json.dumps(outputs)
        assert 'schedule_hashes' in rendered and 'packet_hash' in rendered
        assert 'not_reviewed' in rendered


def test_shared_harness_and_blind_boundary(namespace):
    from examples.tutor_rating_position_bias_offline import run_example
    ns = namespace
    assert ns['result'] == run_example()
    public = ns['schedule_table']
    assert len(public) == 16
    assert not {'config', 'id', 'payload_hash'} & set(public.columns)
    assert set(public.review_status) == {'not_reviewed'}
    assert public.reviewer_kind.isna().all()
    assert all(all(v is None for v in scores.values()) for scores in public.scores)
    assert ns['provenance']['reviewer_kind'] == 'fixture'
    assert ns['provenance']['selection_review_status'] == 'not_reviewed'
    assert ns['provenance']['usage'] is ns['provenance']['cost'] is None
    a = public.loc[public.schedule.eq('A'), 'review_id'].tolist()
    assert a == public.loc[public.schedule.eq('B'), 'review_id'].tolist()[::-1]


@pytest.mark.parametrize('arm,expected', [('content_invariant', 0), ('early_bonus', -1)])
def test_pairing_order_and_corruption(namespace, arm, expected):
    from examples.tutor_rating_position_bias_offline import fixture_returns, paired_analysis
    result = namespace['result']
    packet, cross = deepcopy(result['packet']), deepcopy(result['crossover'])
    reference = deepcopy(cross['mapping'])
    returned = fixture_returns(packet, cross, arm)
    returned['A'].reverse()
    returned['B'] = returned['B'][2:] + returned['B'][:2]
    assert paired_analysis(packet, cross, returned, reference_mapping=reference) == result['arms'][arm]
    frame = namespace['select_pairs'](arm)
    assert len(frame) == 32
    assert frame.signed_late_minus_early.eq(expected).all()
    assert frame.signed_b_minus_a.mean() == 0
    assert frame.signed_b_minus_a.tolist() == [expected if p <= 4 else -expected for p in frame.position_a]
    assert len(frame[['config', 'id', 'mode', 'payload_hash']].drop_duplicates()) == 8
    for corruption in ('mapping', 'payload'):
        bad = deepcopy(cross)
        bad['mapping']['entries'][0]['id' if corruption == 'mapping' else 'payload_hash'] = 'tampered'
        with pytest.raises(ValueError):
            paired_analysis(packet, bad, returned, reference_mapping=reference)


def test_filters_and_figure(namespace):
    ns = namespace
    before = ns['cells'].copy(deep=True)
    assert len(ns['select_pairs'](mode='hint')) == 16
    local = ns['select_pairs']()
    local.loc[:, 'id'] = 'local'
    pd.testing.assert_frame_equal(ns['cells'], before)
    with pytest.raises(ValueError):
        ns['select_pairs'](arm='unknown')
    assert len(ns['axes']) == 2
    for ax, arm in zip(ns['axes'], ns['result']['arms']):
        expected = ns['summaries'].loc[ns['summaries'].arm.eq(arm)
                    & ns['summaries'].position_a.ne('all')
                    & ns['summaries'][['config', 'mode', 'criterion']].eq('all').all(axis=1)]
        expected = expected.sort_values('position_a')
        assert list(ax.lines[0].get_ydata()) == list(expected.signed_b_minus_a)
        assert list(ax.lines[1].get_ydata()) == list(expected.signed_late_minus_early)
        assert 'n=32/32' in ax.get_title()
        assert 'rubric points' in ax.get_ylabel()
        assert 'position in A' in ax.get_xlabel()
        assert ax.get_legend() is not None
