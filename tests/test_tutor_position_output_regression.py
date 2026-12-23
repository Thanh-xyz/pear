"""AP648: reconcile clean-kernel display arguments against raw fixture returns.

No notebook writes, packet exports, real ratings or aggregation-helper oracle.
32 repeated criterion cells are eight identities, not 32 independent questions.
"""
from copy import deepcopy
import hashlib
from io import StringIO
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_rating_position_bias_offline.ipynb'
MIME = 'application/vnd.ap648+json'
SOURCE_HASH = 'e47b4ed887e73748a93af32094b273bacaf84afff13b789622e45366c054959e'
CRITERIA = {'clarity', 'correctness', 'natural_vi', 'pedagogy'}

BOOTSTRAP = '''
import builtins, socket, json
def _ap648_denied(*a, **kw):
    raise AssertionError('AP648 network/default client forbidden')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _ap648_denied)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _ap648_denied)
_ap648_import = builtins.__import__
def _ap648_guard(name, globals=None, locals=None, fromlist=(), level=0,
                 _original=_ap648_import, _denied=_ap648_denied):
    if name.split('.')[0] in {'openai', 'anthropic', 'google', 'ollama', 'litellm'} or (
            name.startswith('src.') and ('client' in name or 'llm' in name or 'config' in name)):
        _denied()
    if any('default_client' in s for s in (fromlist or ())):
        _denied()
    return _original(name, globals, locals, fromlist, level)
builtins.__import__ = _ap648_guard
for _probe in (lambda: socket.create_connection(('192.0.2.1', 443)),
               lambda: __import__('src.llm_client'), lambda: __import__('openai')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('AP648 missing guard')
from copy import deepcopy as _ap648_copy
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import examples.tutor_rating_position_bias_offline as _ap648_harness
_ap648_returns = {}
_ap648_original_returns = _ap648_harness.fixture_returns
def _ap648_fixture(packet, cross, arm):
    rows = _ap648_original_returns(packet, cross, arm)
    _ap648_returns[arm] = _ap648_copy(rows)
    return rows
_ap648_harness.fixture_returns = _ap648_fixture
import IPython.display as _ap648_module
import pandas as _ap648_pd
_ap648_original_display = _ap648_module.display
def _ap648_display(*objects, **kwargs):
    for obj in objects:
        entry = None
        if isinstance(obj, _ap648_pd.DataFrame):
            entry = {'kind': 'table', 'split': obj.to_json(orient='split', double_precision=15)}
        elif isinstance(obj, dict):
            entry = {'kind': 'dict', 'value': _ap648_copy(obj)}
        elif isinstance(obj, _ap648_module.Image):
            import matplotlib.pyplot as _ap648_plt
            ns = get_ipython().user_ns
            entry = {'kind': 'figure', 'result': _ap648_copy(ns['result']),
                     'returns': _ap648_copy(_ap648_returns), 'axes': []}
            for ax in ns['fig'].axes:
                entry['axes'].append({'title': ax.get_title(), 'xlabel': ax.get_xlabel(),
                    'ylabel': ax.get_ylabel(), 'legend': [t.get_text() for t in ax.get_legend().get_texts()],
                    'lines': [{'x': list(map(float, l.get_xdata())),
                               'y': list(map(float, l.get_ydata()))} for l in ax.lines]})
        if entry is not None:
            _ap648_original_display({'application/vnd.ap648+json': entry}, raw=True)
    return _ap648_original_display(*objects, **kwargs)
_ap648_module.display = _ap648_display
'''


@pytest.fixture(scope='module')
def captured():
    original = NOTEBOOK.read_bytes()
    assert hashlib.sha256(original).hexdigest() == SOURCE_HASH
    notebook = nbformat.reads(original.decode(), as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    NotebookClient(notebook, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    assert NOTEBOOK.read_bytes() == original
    outputs = [o for c in notebook.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    assert all(c.execution_count is not None for c in notebook.cells if c.cell_type == 'code')
    return [deepcopy(o['data'][MIME]) for o in outputs if MIME in o.get('data', {})]


def _frame(entry):
    # Avoid pandas inferring numeric IDs: '001' is an identity, not integer 1.
    return pd.read_json(StringIO(entry['split']), orient='split', precise_float=True,
                        dtype=False)


def _equal(actual, expected):
    pd.testing.assert_frame_equal(actual.reset_index(drop=True), expected.reset_index(drop=True),
                                  check_dtype=False)


def _reconcile(entries):
    assert [e['kind'] for e in entries] == ['dict', 'table', 'table', 'table', 'dict', 'figure']
    provenance, public, paired, overall, policy, figure = entries
    public, paired, overall = map(_frame, (public, paired, overall))
    result = figure['result']
    cross = result['crossover']
    prov = provenance['value']
    assert prov['seed'] == 296 and prov['reviewer_kind'] == 'fixture'
    assert prov['selection_review_status'] == 'not_reviewed'
    for field in ('human_judge_agreement', 'usage', 'cost'):
        assert prov[field] is result[field] is None
    for field in ('packet_hash', 'schedule_hashes'):
        assert prov[field] == cross[field]
    assert prov['mapping_hash'] == cross['mapping']['mapping_hash']
    for field in ('policy_hash', 'result_hash'):
        assert prov[field] == result[field]
    assert policy['value'] == cross['policy']
    assert result['synthetic_only'] is True
    assert result['live_calls'] == result['human_reviews'] == 0
    assert len(public) == 16
    assert list(public.columns) == ['schedule', 'position', 'review_id', 'mode',
                                    'review_status', 'reviewer_kind', 'scores']
    assert set(public.review_status) == {'not_reviewed'}
    assert public.reviewer_kind.isna().all()
    assert all(set(s) == CRITERIA and all(v is None for v in s.values()) for s in public.scores)
    positions = {}
    for schedule in ('A', 'B'):
        part = public[public.schedule.eq(schedule)]
        assert part.position.tolist() == list(range(1, 9))
        assert part.review_id.tolist() == [r['review_id'] for r in cross['schedules'][schedule]]
        positions[schedule] = dict(zip(part.review_id, part.position))
    assert list(positions['A']) == list(positions['B'])[::-1]
    bindings = {r['review_id']: r for r in cross['mapping']['entries']}
    assert len(bindings) == 8 and set(bindings) == set(positions['A'])
    identity_fields = ['config', 'id', 'mode', 'payload_hash']
    assert len({tuple(b[k] for k in identity_fields) for b in bindings.values()}) == 8
    assert len(paired) == 16 and len(overall) == 2
    assert len(figure['axes']) == 2
    for arm, ax in zip(('content_invariant', 'early_bonus'), figure['axes']):
        returned = figure['returns'][arm]
        indexed = {s: {r['review_id']: r for r in returned[s]} for s in ('A', 'B')}
        expected = []
        for rid, binding in bindings.items():
            pa, pb = positions['A'][rid], positions['B'][rid]
            assert pa + pb == 9
            for criterion in sorted(CRITERIA):
                scores = {}
                for schedule, pos in (('A', pa), ('B', pb)):
                    raw = indexed[schedule][rid]
                    assert raw['reviewer_kind'] == 'fixture'
                    assert set(raw['scores']) == CRITERIA
                    score = (2 if binding['id'] == '001' else 3) + int(arm == 'early_bonus' and pos <= 4)
                    assert raw['scores'][criterion] == score
                    scores[schedule] = score
                delta = scores['B'] - scores['A']
                expected.append(dict(arm=arm, review_id=rid,
                    **{k: binding[k] for k in identity_fields}, position_a=pa, position_b=pb,
                    criterion=criterion, score_a=scores['A'], score_b=scores['B'],
                    signed_b_minus_a=delta,
                    signed_late_minus_early=delta if pb > pa else -delta))
        expected = pd.DataFrame(expected)
        assert len(expected) == 32
        # All four criterion cells are recomputed, even though the displayed
        # private preview deliberately contains only a single criterion.
        cells = pd.DataFrame(result['arms'][arm]['cells']).assign(arm=arm)
        keys = ['review_id', 'criterion']
        _equal(cells[expected.columns].sort_values(keys), expected.sort_values(keys))
        shown = paired[paired.arm.eq(arm)]
        assert len(shown) == 8 and shown.criterion.nunique() == 1
        _equal(shown, expected[expected.criterion.eq(shown.criterion.iloc[0])][shown.columns])
        summary = overall[overall.arm.eq(arm)]
        assert len(summary) == 1
        row = summary.iloc[0]
        assert row.n_pairs == row.n_expected_pairs == 32
        assert row.n_identities == 8
        for field in ('signed_b_minus_a', 'signed_late_minus_early'):
            assert row[field] == expected[field].mean()
        assert row.signed_b_minus_a == 0
        assert row.signed_late_minus_early == (0 if arm == 'content_invariant' else -1)
        assert 'n=32/32 cells; 8 identities' in ax['title']
        assert 'position in A' in ax['xlabel'] and 'rubric points' in ax['ylabel']
        assert ax['legend'] == ['B minus A', 'late minus early']
        assert len(ax['lines']) == 3
        for line, field in zip(ax['lines'][:2], ('signed_b_minus_a', 'signed_late_minus_early')):
            assert line['x'] == list(range(1, 9))
            assert line['y'] == expected.groupby('position_a')[field].mean().tolist()


def test_clean_kernel_actual_outputs(captured):
    _reconcile(captured)


@pytest.mark.parametrize('mutation', ['position', 'late_sign', 'summary_sign', 'line_sign'])
def test_corrupt_output_detected(captured, mutation):
    # First prove the unmodified capture passes, avoiding vacuous negatives.
    _reconcile(captured)
    entries = deepcopy(captured)
    if mutation == 'line_sign':
        entries[-1]['axes'][1]['lines'][1]['y'] = [1] * 8
    else:
        index, column = (1, 'position') if mutation == 'position' else (
            (2, 'signed_late_minus_early') if mutation == 'late_sign' else (3, 'signed_late_minus_early'))
        frame = _frame(entries[index])
        if mutation == 'position':
            frame.loc[0, column], frame.loc[1, column] = frame.loc[1, column], frame.loc[0, column]
        else:
            frame.loc[frame.arm.eq('early_bonus'), column] *= -1
        entries[index]['split'] = frame.to_json(orient='split')
    with pytest.raises(AssertionError):
        _reconcile(entries)
