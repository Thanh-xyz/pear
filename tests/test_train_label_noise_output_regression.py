"""AP643: rendered HTML/artist contracts from clean IDs and a pre-fit plan.

The second run changes only the requested synthetic noise rate in memory. It
exposes floor rounding, which the default quarter-rate balanced fixture hides.
No notebook/helper bytes, real labels, or persisted outputs are changed.
"""
import copy
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/train_label_noise_control_offline.ipynb'
SIZES = (16, 40, 80, 160)


class _Table(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _records(html):
    rows = _Table(html).rows
    assert rows and all(len(row) == len(rows[0]) for row in rows)
    return [dict(zip(rows[0][1:], row[1:], strict=True)) for row in rows[1:]]


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


GUARD = r'''
import socket, importlib.abc, sys, json, copy
def _block(*args, **kwargs):
    raise AssertionError('AP643 forbids network/DNS/live backends')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name): setattr(socket.socket, _name, _block)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _block)
class _Offline(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'openai', 'anthropic', 'requests', 'httpx', 'huggingface_hub'}:
            _block()
sys.meta_path.insert(0, _Offline())
sys.modules['src.llm_client'] = None
from examples import train_label_noise_control_offline as _h
_h.NOISE_RATES = __AP643_RATES__
_clean, _evaluation = [f.to_dict('records') for f in _h.make_fixture()]
_plan_fn, _fit_fn, _run_fn = _h.build_plan, _h.fit_classifier, _h.run_example
_locked, _ledger, _models, _runs = [], [], [], []
def _plan_spy(*args, **kwargs):
    assert not _ledger
    p = _plan_fn(*args, **kwargs)
    _locked.append(copy.deepcopy(p))
    return p
def _fit_spy(matrix, targets, *, seed):
    assert len(_locked) == 1
    cell = _locked[0]['cells'][len(_ledger)]
    assert list(targets) == [r['target'] for r in cell['fit_rows']]
    model = _fit_fn(matrix, targets, seed=seed)
    _models.append(model)
    X = _h.features([r['question'] for r in _evaluation])
    _ledger.append({'prediction': model.predict(X).tolist(),
                    'probability': model.predict_proba(X)[:, list(model.classes_).index('toy_positive')].tolist(),
                    'state_sha256': _h.digest(_h.fitted_state(model))})
    return model
def _run_spy(*args, **kwargs):
    _runs.append(1)
    return _run_fn(*args, **kwargs)
_h.build_plan, _h.fit_classifier, _h.run_example = _plan_spy, _fit_spy, _run_spy
import matplotlib.pyplot as _plt
_figures, _show = [], _plt.show
def _capture(*args, **kwargs):
    for number in _plt.get_fignums():
        f = _plt.figure(number)
        f.canvas.draw()
        _figures.append([{'title': a.get_title(), 'xlabel': a.get_xlabel(),
            'ylabel': a.get_ylabel(), 'ylim': list(a.get_ylim()),
            'ticks': list(a.get_xticks()),
            'legend': [t.get_text() for t in a.get_legend().get_texts()],
            'lines': [{'label': l.get_label(), 'x': list(l.get_xdata()),
                       'y': list(l.get_ydata())} for l in a.lines]} for a in f.axes])
    return _show(*args, **kwargs)
_plt.show = _capture
'''


@pytest.fixture(scope='module', params=[(0., .25, .5), (0., .30, .5)], ids=['default', 'floor-rounding'])
def presentation(request):
    original = NOTEBOOK.read_bytes()
    helper = ROOT / 'examples/train_label_noise_control_offline.py'
    helper_bytes = helper.read_bytes()
    assert hashlib.sha256(original).hexdigest().startswith('91625f0c66e417a8')
    assert hashlib.sha256(helper_bytes).hexdigest().startswith('99832af33aa1b22a')
    nb = nbformat.reads(original.decode(), as_version=4)
    preview_source = nb.cells[7].source
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD.replace('__AP643_RATES__', repr(request.param))))
    # Replay the actual UI preview cell with every selector, not a new UI implementation.
    for size in SIZES:
        for rate in request.param:
            nb.cells.append(nbformat.v4.new_code_cell(preview_source.replace(
                'selected_size, selected_noise = 80, .25',
                f'selected_size, selected_noise = {size}, {rate!r}')))
    nb.cells.append(nbformat.v4.new_code_cell(r'''
assert _runs == [1] and len(_models) == len({id(m) for m in _models}) == 12
assert _h.digest(_locked[0]) == payload['plan_sha256']
for frame in (metrics, predictions):
    before = frame.copy(deep=True)
    for size in (None, *[16, 40, 80, 160], -1):
        for rate in (None, *_h.NOISE_RATES, -1.):
            view = filter_cached(frame, n_train=size, noise_rate=rate)
            expected = frame.loc[(True if size is None else frame.n_train.eq(size)) &
                                 (True if rate is None else frame.noise_rate.eq(rate))] if (size is not None or rate is not None) else frame
            pd.testing.assert_frame_equal(view, expected)
            if not view.empty: view.iloc[0, 0] = -999
    pd.testing.assert_frame_equal(frame, before)
assert _runs == [1] and len(_models) == 12
print('AP643=' + json.dumps({'clean': _clean, 'evaluation': _evaluation,
    'plan': _locked[0], 'ledger': _ledger, 'figures': _figures,
    'runs': len(_runs), 'fits': len(_models)}, default=float))
'''))
    try:
        NotebookClient(nb, timeout=180, kernel_name='python3', resources={
            'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original and helper.read_bytes() == helper_bytes
    codes = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    text = ''.join(o.get('text', '') for o in nb.cells[-1].outputs)
    evidence = json.loads(text.split('AP643=', 1)[1])
    evidence['html'] = htmls
    evidence['rates'] = request.param
    target = os.environ.get('AP643_ARTIFACT_DIR')
    if target:
        directory = Path(target) / ('default' if request.param[1] == .25 else 'floor-rounding')
        directory.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, directory / 'executed.ipynb')
        (directory / 'presentation.json').write_text(json.dumps(evidence, indent=2))
    return evidence


def _oracle(e):
    clean = {r['id']: r for r in e['clean']}
    evaluation = e['evaluation']
    assert len(clean) == 160 and len(evaluation) == 48
    assert e['plan']['evaluation_ids'] == [r['id'] for r in evaluation]
    assert len(e['ledger']) == len(e['plan']['cells']) == 12
    result, previous = [], set()
    for i, cell in enumerate(e['plan']['cells']):
        n, rate = SIZES[i // 3], e['rates'][i % 3]
        assert (cell['n_train'], cell['noise_rate']) == (n, rate)
        ids = [r['id'] for r in cell['fit_rows']]
        assert ids == cell['train_ids'] and len(ids) == len(set(ids)) == n
        assert ids == e['plan']['cells'][i // 3 * 3]['train_ids']
        groups = {clean[id_]['group_id'] for id_ in ids}
        assert len(groups) == (2, 5, 10, 20)[i // 3]
        assert groups.isdisjoint({r['group_id'] for r in evaluation})
        if i % 3 == 0:
            assert previous < groups
            previous = groups
        changed = {r['id'] for r in cell['fit_rows'] if r['target'] != clean[r['id']]['target']}
        assert changed == {r['id'] for r in cell['changes']}
        assert len(changed) == 2 * int(rate * n / 2)
        ledger = e['ledger'][i]
        predictions, probabilities = ledger['prediction'], ledger['probability']
        assert len(predictions) == len(probabilities) == 48
        correct = sum(p == r['target'] for p, r in zip(predictions, evaluation, strict=True))
        # Pairwise rank definition, independent of sklearn's metric implementation.
        pos = [p for p, r in zip(probabilities, evaluation) if r['target'] == 'toy_positive']
        neg = [p for p, r in zip(probabilities, evaluation) if r['target'] == 'toy_negative']
        auc = sum((p > q) + .5 * (p == q) for p in pos for q in neg) / (len(pos) * len(neg))
        result.append({'n_train': n, 'train_pool_pct': 100*n/160,
            'requested_noise_pct': 100*rate, 'actual_noise_pct': 100*len(changed)/n,
            'n_changed_labels': len(changed), 'n_correct': correct, 'n_eval': 48,
            'accuracy': correct/48, 'roc_auc': auc, 'fit_calls': 1})
    return result


def _numeric(row, expected):
    assert set(row) == set(expected)
    for key, value in expected.items():
        assert float(row[key]) == pytest.approx(value, abs=5.1e-7), key


def _check_html(e):
    oracle = _oracle(e)
    html = e['html']
    assert len(html) == 30
    members = _records(html[1])
    assert len(members) == 4
    for i, row in enumerate(members):
        cell = e['plan']['cells'][3*i]
        clean = {r['id']: r for r in e['clean']}
        groups = sorted({clean[id_]['group_id'] for id_ in cell['train_ids']})
        assert int(row['n_train']) == SIZES[i]
        assert float(row['train_pool_pct']) == (10, 25, 50, 100)[i]
        assert int(row['n_groups']) == (2, 5, 10, 20)[i]
        assert row['group_ids'] == ', '.join(groups)
        assert row['nested_from_previous'] == row['same_ordered_ids_all_noise'] == 'True'
        assert row['eval_group_overlap'] == '0'
        assert row['train_ids_sha256'] == _digest(cell['train_ids'])
        assert row['clean_train_sha256'] == _digest([clean[id_] for id_ in cell['train_ids']])
    metrics = _records(html[2])
    assert len(metrics) == 12
    for row, expected in zip(metrics, oracle, strict=True):
        _numeric(row, expected)
    fits = _records(html[3])
    assert len(fits) == 12
    for row, cell, ledger in zip(fits, e['plan']['cells'], e['ledger'], strict=True):
        _numeric({k: row[k] for k in ('n_train', 'noise_rate', 'fit_calls')},
                 {'n_train': cell['n_train'], 'noise_rate': cell['noise_rate'], 'fit_calls': 1})
        assert row['fit_rows_sha256'] == _digest(cell['fit_rows'])
        assert row['fitted_state_sha256'] == ledger['state_sha256']
    # Initial selection may be empty under the .30 intervention; every replay is populated.
    selections = [(80, .25, html[4], html[5])]
    selections += [(c['n_train'], c['noise_rate'], html[6+2*i], html[7+2*i])
                   for i, c in enumerate(e['plan']['cells'])]
    for size, rate, metric_html, preview_html in selections:
        matches = [i for i, c in enumerate(e['plan']['cells'])
                   if c['n_train'] == size and c['noise_rate'] == rate]
        if not matches:
            assert not _records(metric_html) and not _records(preview_html)
            continue
        i, = matches
        rows, preview = _records(metric_html), _records(preview_html)
        assert len(rows) == 1 and len(preview) == 5
        _numeric(rows[0], {k: v for k, v in oracle[i].items()
                           if k not in ('train_pool_pct', 'fit_calls')})
        for j, row in enumerate(preview):
            item = e['evaluation'][j]
            assert row['eval_id'] == item['id'] and row['target'] == item['target']
            assert row['prediction'] == e['ledger'][i]['prediction'][j]
            assert row['review_status'] == 'not_reviewed'
            _numeric({k: row[k] for k in ('n_train', 'noise_rate', 'probability_positive')},
                     {'n_train': size, 'noise_rate': rate,
                      'probability_positive': e['ledger'][i]['probability'][j]})


def _check_artists(e):
    rows = _oracle(e)
    assert len(e['figures']) == 1 and len(e['figures'][0]) == 2
    left, right = e['figures'][0]
    assert left['xlabel'] == 'Train pool used (% of 160 synthetic rows)'
    assert left['ylabel'] == 'Synthetic eval accuracy (%; n_eval=48 per point)'
    assert left['title'] == 'Toy targets: train size × label noise'
    assert right['xlabel'] == 'Requested symmetric train-label noise (%)'
    assert right['ylabel'] == 'Actual labels changed (% of n_train rows)'
    assert right['title'] == 'Synthetic perturbation: actual vs requested'
    assert left['ylim'] == [0, 105] and right['ylim'] == [0, 55]
    assert left['ticks'] == [10, 25, 50, 100] and right['ticks'] == [0, 25, 50]
    assert len(left['lines']) == 3 and len(right['lines']) == 4
    for j, line in enumerate(left['lines']):
        expected = rows[j::3]
        assert line['label'] == f'{100*e["rates"][j]:g}% requested noise'
        np.testing.assert_allclose(line['x'], [r['train_pool_pct'] for r in expected], rtol=0, atol=1e-12)
        np.testing.assert_allclose(line['y'], [100*r['accuracy'] for r in expected], rtol=0, atol=1e-12)
    for j, line in enumerate(right['lines']):
        expected = rows[3*j:3*j+3]
        assert line['label'] == f'n_train={SIZES[j]} rows'
        np.testing.assert_allclose(line['x'], [r['requested_noise_pct'] for r in expected], rtol=0, atol=1e-12)
        np.testing.assert_allclose(line['y'], [r['actual_noise_pct'] for r in expected], rtol=0, atol=1e-12)
    for axis in (left, right):
        assert axis['legend'] == [line['label'] for line in axis['lines']]


def test_rendered_membership_metrics_and_cached_previews(presentation):
    _check_html(presentation)


def test_show_time_artists_match_12_fit_prediction_ledger(presentation):
    _check_artists(presentation)


@pytest.mark.parametrize('mutation', ['requested-as-actual', 'eval-denominator', 'membership'])
def test_html_negative_controls(presentation, mutation):
    if mutation == 'requested-as-actual' and presentation['rates'][1] == .25:
        pytest.skip('Default balanced quarter-rate fixture has no rounding gap')
    damaged = copy.deepcopy(presentation)
    table_index = 1 if mutation == 'membership' else 2
    rows = _Table(damaged['html'][table_index]).rows
    if mutation == 'membership':
        col = rows[0].index('n_groups')
        rows[1][col] = '99'
    else:
        col = rows[0].index('actual_noise_pct')
        for i, expected in enumerate(_oracle(presentation)):
            rows[i+1][col] = str(expected['requested_noise_pct'] if mutation == 'requested-as-actual'
                                 else 100*expected['n_changed_labels']/48)
    damaged['html'][table_index] = '<table>' + ''.join(
        '<tr>' + ''.join(f'<td>{v}</td>' for v in row) + '</tr>' for row in rows) + '</table>'
    with pytest.raises(AssertionError):
        _check_html(damaged)
    _check_html(presentation)


def test_artist_negative_control(presentation):
    damaged = copy.deepcopy(presentation)
    damaged['figures'][0][0]['lines'][0]['y'][0] -= 1
    with pytest.raises(AssertionError):
        _check_artists(damaged)
    _check_artists(presentation)
