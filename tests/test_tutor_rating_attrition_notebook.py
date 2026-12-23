"""AP339: executed notebook parity and official/descriptive separation."""
from copy import deepcopy
import json
from pathlib import Path
import socket
import base64
import pickle
from unittest.mock import patch

import pandas as pd
import pytest
import nbformat
from nbclient import NotebookClient

from examples.tutor_rating_attrition_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_rating_attrition_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    def denied(*args, **kwargs):
        raise AssertionError('AP339 outbound network forbidden')
    ns = {}
    with patch.object(socket.socket, 'connect', denied), \
            patch.object(socket.socket, 'connect_ex', denied), \
            patch('socket.create_connection', denied), patch('socket.getaddrinfo', denied):
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    yield ns
    ns['plt'].close('all')


def test_saved_execution_and_provenance():
    nb = json.loads(NOTEBOOK.read_text())
    code = [c for c in nb['cells'] if c['cell_type'] == 'code']
    assert all(c['execution_count'] is not None for c in code)
    outputs = [o for c in code for o in c['outputs']]
    assert not any(o['output_type'] == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    rendered = json.dumps(outputs)
    assert run_example()['fixture']['fixture_hash'] in rendered
    assert 'not_reviewed' in rendered and 'Complete rubric scores' in rendered


def test_parity_no_imputation_and_strata(namespace):
    ns = namespace
    expected = run_example()
    assert ns['result'] == expected
    assert len(ns['strata']) == 24
    assert set(ns['strata']['mode']) == {'hint', 'full'}
    assert ns['provenance']['selection_review_status'] == 'not_reviewed'
    assert ns['provenance']['usage'] is ns['provenance']['cost'] is None
    for arm, analysis in ns['analyses'].items():
        actual = ns['summaries'].loc[ns['summaries'].arm.eq(arm)]
        pd.testing.assert_frame_equal(actual.drop(columns=['arm', 'n_missing_pairs']).reset_index(drop=True),
                                      pd.DataFrame(analysis['table']))
        cells = ns['cells'].loc[ns['cells'].arm.eq(arm)]
        missing = 0 if arm == 'full' else 16
        assert cells.judge.isna().sum() == missing
        assert not cells.judge.eq(0).any()
        assert actual.n_missing_pairs.eq(actual.n_expected_pairs - actual.n_pairs).all()
    assert ns['undefined_example']['pearson'] is None
    assert ns['undefined_example']['spearman'] is None


def test_masks_and_gate(namespace):
    ns = namespace
    fixture = deepcopy(ns['fixture'])
    assert fixture == run_example()['fixture']
    trace = ns['mask_trace']
    for arm, value in ns['result']['arms'].items():
        rows = trace.loc[trace.arm.eq(arm)]
        assert list(rows[['config', 'id', 'mode', 'payload_hash', 'criterion']].itertuples(index=False, name=None)) == value['mask']
        assert len(rows) == 16
    gate = ns['gate_table']
    assert len(gate) == 7 and gate.status.eq('rejected').all()
    assert gate.loc[gate.probe.eq('completeness_probe_only'), 'reason'].str.contains('Complete rubric scores').all()
    assert gate.loc[gate.probe.eq('omitted_rows_probe_only'), 'reason'].str.contains('Missing packet ratings').all()
    assert ns['result']['official_packet_agreement'] is None


def test_figure_values_and_labels(namespace):
    ns = namespace
    assert ns['axes'].shape == (2, 3)
    for row_index, mode in enumerate(('hint', 'full')):
        expected = ns['summaries'].loc[ns['summaries']['mode'].eq(mode) & ns['summaries'].criterion.eq('all')]
        for ax, metric in zip(ns['axes'][row_index], ('coverage', 'exact_agreement', 'mae')):
            assert [bar.get_height() for bar in ax.patches] == expected[metric].tolist()
            assert ax.get_ylim()[0] == 0
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend() is not None
            assert 'n=8/16' in ax.get_title()


# Execute in a new Python kernel, not the pytest interpreter. Capture the actual
# objects handed to display before pandas' HTML truncation or rich rendering.
CAPTURE_MIME = 'application/vnd.ap592.capture+json'
BOOTSTRAP = '''
import socket
import IPython.display as _ipdisplay
from copy import deepcopy as _capture_copy
_original_display = _ipdisplay.display
_displayed = []
def _capture_display(*objects, **kwargs):
    import pandas as pd
    for obj in objects:
        if isinstance(obj, (pd.DataFrame, pd.Series, dict)):
            _displayed.append(_capture_copy(obj))
    return _original_display(*objects, **kwargs)
_ipdisplay.display = _capture_display
def _deny_outbound(*args, **kwargs):
    raise AssertionError('AP592 outbound network forbidden')
socket.socket.connect = _deny_outbound
socket.socket.connect_ex = _deny_outbound
socket.create_connection = _deny_outbound
socket.getaddrinfo = _deny_outbound
for _operation in (lambda: socket.socket().connect(('192.0.2.1', 443)),
                   lambda: socket.getaddrinfo('example.invalid', 443)):
    try:
        _operation()
    except AssertionError:
        pass
    else:
        raise AssertionError('Outbound guard inactive')
'''
FINAL_CAPTURE = '''
import base64 as _b64, pickle as _pickle
_panels = [{'heights': [bar.get_height() for bar in ax.patches],
            'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
            'title': ax.get_title(), 'ylim': ax.get_ylim(),
            'legend': [t.get_text() for t in ax.get_legend().get_texts()]
           } for ax in axes.flat]
_payload = {'displayed': _displayed, 'panels': _panels,
            'result': result, 'cells': cells}
_original_display({'application/vnd.ap592.capture+json':
                   _b64.b64encode(_pickle.dumps(_payload)).decode('ascii')}, raw=True)
'''


@pytest.fixture(scope='module')
def kernel_capture(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    nb.cells.append(nbformat.v4.new_code_cell(FINAL_CAPTURE))
    NotebookClient(nb, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    payloads = [o['data'][CAPTURE_MIME] for o in outputs if CAPTURE_MIME in o.get('data', {})]
    assert len(payloads) == 1
    # Only unpickle the payload just generated by this trusted local notebook.
    captured = pickle.loads(base64.b64decode(payloads[0]))
    nbformat.write(nb, tmp_path_factory.mktemp('ap592') / 'executed.ipynb')
    return captured


def _assert_display_contract(captured):
    expected = run_example()
    assert captured['result'] == expected
    objects = captured['displayed']
    frames = [obj for obj in objects if isinstance(obj, pd.DataFrame)]
    assert len(frames) == 3
    strata, trace, gate = frames
    analyses = {'full': expected['full_agreement'], **{
        arm: value['complete_case'] for arm, value in expected['arms'].items()}}
    tables = pd.concat([pd.DataFrame(a['table']).assign(arm=arm)
                        for arm, a in analyses.items()], ignore_index=True)
    tables['n_missing_pairs'] = tables.n_expected_pairs - tables.n_pairs
    wanted = tables.loc[tables['mode'].ne('all') & tables.criterion.ne('all')]
    assert len(strata) == 24
    pd.testing.assert_frame_equal(strata, wanted[strata.columns])
    assert not strata.duplicated(['arm', 'mode', 'criterion']).any()
    assert strata.n_missing_pairs.eq(strata.n_expected_pairs - strata.n_pairs).all()
    for arm in analyses:
        observed = captured['cells'].loc[captured['cells'].arm.eq(arm)]
        assert observed.judge.isna().sum() == (0 if arm == 'full' else 16)
        assert not observed.judge.eq(0).any()
    wanted_trace = pd.DataFrame([
        {**dict(zip(('config', 'id', 'mode', 'payload_hash', 'criterion'), cell)), 'arm': arm}
        for arm, value in expected['arms'].items() for cell in value['mask']])
    pd.testing.assert_frame_equal(trace, wanted_trace)
    reasons = {'fixture_roles': 'Explicit matching reviewer_kind and reviewed status required',
               'completeness_probe_only': 'Complete rubric scores required',
               'omitted_rows_probe_only': 'Missing packet ratings'}
    wanted_gate = pd.DataFrame([
        {'arm': arm, 'probe': probe, 'status': 'rejected', 'reason': reasons[probe]}
        for arm in analyses for probe in (('fixture_roles',) if arm == 'full' else tuple(reasons))])
    pd.testing.assert_frame_equal(gate, wanted_gate)
    dictionaries = [obj for obj in objects if isinstance(obj, dict)]
    assert len(dictionaries) == 3
    provenance, undefined, official = dictionaries
    assert provenance['fixture_hash'] == expected['fixture']['fixture_hash']
    assert provenance['selection_review_status'] == 'not_reviewed'
    assert provenance['reviewer_kind'] == 'fixture'
    assert provenance['human_reviews'] == provenance['live_calls'] == 0
    assert provenance['usage'] is provenance['cost'] is None
    assert undefined['undefined_constant_case']['pearson'] is None
    assert undefined['undefined_constant_case']['spearman'] is None
    assert official == {'official_packet_agreement': None, 'limit': expected['limit']}
    assert captured['result']['official_packet_agreement'] is None
    assert len(captured['panels']) == 6
    # Derive pooled panel values from *displayed* criterion rows only. Weight
    # agreement/MAE by observed pairs, never by missing cells or another mode.
    for row_index, mode in enumerate(('hint', 'full')):
        for column, metric in enumerate(('coverage', 'exact_agreement', 'mae')):
            heights = []
            for arm in analyses:
                rows = strata.loc[strata['mode'].eq(mode) & strata.arm.eq(arm)]
                if metric == 'coverage':
                    heights.append(rows.n_pairs.sum() / rows.n_expected_pairs.sum())
                else:
                    heights.append((rows[metric] * rows.n_pairs).sum() / rows.n_pairs.sum())
            panel = captured['panels'][row_index * 3 + column]
            assert panel['heights'] == pytest.approx(heights)
            assert panel['ylim'][0] == 0
            assert panel['xlabel'] and panel['ylabel']
            assert panel['legend'] == list(analyses)
            assert panel['title'].startswith(mode + ':')
            assert 'n=16/16' in panel['title'] and 'n=8/16' in panel['title']
            assert ('rubric points' if metric == 'mae' else 'proportion') in panel['ylabel']


def test_clean_kernel_display_contract(kernel_capture):
    _assert_display_contract(kernel_capture)


@pytest.mark.parametrize('mutation', ['coverage', 'gate'])
def test_display_only_corruption_is_detected(kernel_capture, mutation):
    changed = deepcopy(kernel_capture)
    frames = [obj for obj in changed['displayed'] if isinstance(obj, pd.DataFrame)]
    if mutation == 'coverage':
        frames[0].iloc[0, frames[0].columns.get_loc('coverage')] = 0.123
    else:
        frames[2].loc[0, 'status'] = 'accepted'
    # Preserve the result and hash/marker-bearing provenance: those alone must
    # not suffice to pass a test of what the notebook actually displays.
    assert changed['result'] == kernel_capture['result']
    assert changed['displayed'][0] == kernel_capture['displayed'][0]
    with pytest.raises(AssertionError):
        _assert_display_contract(changed)
