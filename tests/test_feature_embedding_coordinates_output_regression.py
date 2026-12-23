"""AP632: saved/fresh presentation contract, independent of helper metrics."""
import copy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/feature_embedding_coordinates_offline.ipynb'
VARIANTS = ('embedding_only', 'embedding_manual', 'embedding_manual_source')
CONDITIONS = ('original', 'synchronized', 'eval_only')
ALL_CONDITIONS = CONDITIONS + tuple(c + '_reordered' for c in CONDITIONS)
IDS = tuple(f'eval-{i:02}' for i in range(12))


def probability_delta():
    """Independent scalar optimum, not sklearn/evaluator/coordinate_metrics.

    Balanced +/- (6,-6) pairs have zero nuisance coefficients/intercept.
    L2 logistic C=1 on 24 train rows gives a=144/(1+exp(12a)).
    Swapping eval axes changes sigmoid(12a) to sigmoid(-12a).
    """
    lo, hi = 0., 1.
    for _ in range(80):
        a = (lo + hi) / 2
        if a < 144 / (1 + np.exp(12*a)):
            lo = a
        else:
            hi = a
    return float(np.tanh(6 * (lo + hi) / 2))


class Table(HTMLParser):
    """Small HTML table reader preserving pandas MultiIndex rowspans."""
    def __init__(self, html):
        super().__init__()
        self.body, self.headers, self.section = [], [], None
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in ('thead', 'tbody'):
            self.section = tag
        elif tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell, self.attrs = [], dict(attrs)

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append((''.join(self.cell).strip(), int(self.attrs.get('rowspan', 1)),
                             int(self.attrs.get('colspan', 1))))
            self.cell = None
        elif tag == 'tr':
            (self.headers if self.section == 'thead' else self.body).append(self.row)

    def expanded(self):
        pending, rows = {}, []
        for raw in self.body:
            row, col = [], 0
            def inherited():
                nonlocal col
                while col in pending:
                    text, remaining = pending.pop(col)
                    row.append(text)
                    if remaining > 1:
                        pending[col] = (text, remaining - 1)
                    col += 1
            for text, rowspan, colspan in raw:
                inherited()
                for _ in range(colspan):
                    row.append(text)
                    if rowspan > 1:
                        pending[col] = (text, rowspan - 1)
                    col += 1
            inherited()
            rows.append(row)
        assert not pending
        return rows


def records(html):
    t = Table(html)
    keys = [c[0] or '_index' for c in t.headers[0]]
    rows = t.expanded()
    assert all(len(r) == len(keys) for r in rows)
    return [dict(zip(keys, r)) for r in rows]


def check_html(htmls):
    assert len(htmls) == 4
    preview = Table(htmls[0])
    assert [[x[0] for x in r] for r in preview.headers] == [
        ['', '', 'prediction', 'probability_delta', 'review_status'],
        ['', 'condition', 'eval_only', 'original', 'synchronized',
         'eval_only', 'original', 'synchronized', ''],
        ['variant', 'id', '', '', '', '', '', '', '']]
    rows = preview.expanded()
    # Existing head(12) intentionally previews one variant, not all 36 pairs.
    expected = {(VARIANTS[1], identity) for identity in IDS}
    assert len(rows) == 12 and {(r[0], r[1]) for r in rows} == expected
    for variant, identity, bad, original, sync, pd_bad, pd_orig, pd_sync, review in rows:
        target = 'toy-positive' if int(identity[-2:]) % 2 else 'toy-negative'
        assert original == sync == target
        assert bad == ('toy-negative' if target == 'toy-positive' else 'toy-positive')
        np.testing.assert_allclose(float(pd_bad), probability_delta(), atol=5e-7, rtol=0)
        assert float(pd_orig) == float(pd_sync) == 0
        assert review == 'not_reviewed'
    rows = records(htmls[1])
    assert len(rows) == 9
    assert {(r['condition'], r['variant']) for r in rows} == {
        (c, v) for c in CONDITIONS for v in VARIANTS}
    for r in rows:
        bad = r['condition'] == 'eval_only'
        assert float(r['synthetic_accuracy']) == (0 if bad else 1)
        assert int(r['changed_predictions']) == (12 if bad else 0)
        assert float(r['accuracy_delta_pp']) == (-100 if bad else 0)
        np.testing.assert_allclose(float(r['max_probability_delta']),
                                   probability_delta() if bad else 0, atol=5e-7, rtol=0)
        assert r['diagnostic_only'] == str(r['variant'] == VARIANTS[2])
    rows = records(htmls[2])
    assert len(rows) == 6 and {r['condition'] for r in rows} == set(ALL_CONDITIONS)
    for r in rows:
        assert r['scaler_fit_rows'] == r['expected_train_rows'] == '24'
        assert r['eval_ids_in_train'] == '0'
        assert r['source_vocabulary'] == '(source-0, source-1)'
        assert all(r[k] == 'True' for k in ('scaler_mean_train_only',
                   'scaler_variance_train_only', 'vocabulary_train_only'))
    rows = records(htmls[3])
    assert len(rows) == 9 and {(r['condition'], r['variant']) for r in rows} == {
        (c, v) for c in CONDITIONS for v in VARIANTS}
    for r in rows:
        assert r['n_eval_pairs'] == '12' and r['changed_predictions'] == '0'
        assert float(r['max_probability_delta']) <= 1e-7 and r['within_atol'] == 'True'


def check_artists(axes):
    assert len(axes) == 2
    for i, ax in enumerate(axes):
        assert ax['ticks'] == list(CONDITIONS)
        assert ax['xlabel'] == 'Coordinate condition (12 eval IDs / variant)'
        assert ax['legend'] == list(VARIANTS)
        assert len(ax['lines']) == 3
        assert ax['ylabel'] == (
            'Accuracy delta vs original (percentage points)' if i == 0 else
            'Max absolute probability delta vs original (probability)')
        assert ax['ylim'] == ([-105., 5.] if i == 0 else [0., 1.])
        for line in ax['lines']:
            assert line['label'] in VARIANTS
            assert line['x'] == [0, 1, 2]
            np.testing.assert_allclose(line['y'], [0, 0, probability_delta()] if i else
                                       [0, 0, -100], atol=1e-7 if i else 0, rtol=0)


GUARD = '''
import builtins, socket
def _deny(*a, **k): raise AssertionError('AP632 offline: network/model denied')
for _n in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _n): setattr(socket.socket, _n, _deny)
for _n in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _n, _deny)
_import = builtins.__import__
def _offline(name, *a, **k):
    if name.split('.')[0] in {'torch', 'transformers', 'sentence_transformers', 'onnxruntime', 'huggingface_hub', 'openai', 'anthropic', 'httpx', 'requests', 'urllib3'}: _deny()
    return _import(name, *a, **k)
builtins.__import__ = _offline
'''
CAPTURE = '''
_artists = [dict(xlabel=a.get_xlabel(), ylabel=a.get_ylabel(), ylim=list(a.get_ylim()),
    ticks=[t.get_text() for t in a.get_xticklabels()],
    legend=[t.get_text() for t in a.get_legend().get_texts()],
    lines=[dict(label=l.get_label(), x=list(l.get_xdata()), y=list(l.get_ydata())) for l in a.lines]) for a in axes]
print('AP632=' + json.dumps(dict(artists=_artists, paired=run['paired'],
    fits=sum(v.head.fit_calls_ for r in run['results'].values() for v in r.variants.values())), default=float))
'''


def outputs(nb):
    out = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in out)
    assert sum('image/png' in o.get('data', {}) for o in out) == 1
    return [o.data['text/html'] for o in out if 'text/html' in o.get('data', {})]


def check_provenance(nb):
    cell = next(c for c in nb.cells if c.cell_type == 'code' and 'provenance =' in c.source)
    p = json.loads(''.join(o.get('text', '') for o in cell.outputs))
    for k, value in {'seed': 324, 'n_train': 24, 'n_eval': 12, 'n_fits': 18,
                     'permutation': [1, 0, 2], 'probability_atol': 1e-7,
                     'probability_rtol': 0, 'inputs_unchanged': True,
                     'review_status': 'not_reviewed', 'usage': None, 'cost_usd': None}.items():
        assert p[k] == value
    assert p['fixture_sha256'] == '6bf613b928ebfdadd890e3c2c01ee212f37f3412aff26054042fab3f22da0e70'
    assert p['harness_sha256'] == hashlib.sha256(
        (ROOT / 'examples/feature_embedding_coordinates_offline.py').read_bytes()).hexdigest()


@pytest.fixture(scope='module')
def fresh(tmp_path_factory):
    path = tmp_path_factory.mktemp('ap632')
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), 4)
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        GUARD + '\nAP409_REPO_ROOT = ' + repr(str(ROOT))))
    nb.cells.append(nbformat.v4.new_code_cell(CAPTURE))
    try:
        NotebookClient(nb, timeout=120, kernel_name='python3',
                       resources={'metadata': {'path': str(path)}},
                       ipython_hist_file=str(path / 'history.sqlite')).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    assert all(c.execution_count is not None for c in nb.cells if c.cell_type == 'code')
    nbformat.write(nb, path / 'executed.ipynb')
    text = ''.join(o.get('text', '') for o in nb.cells[-1].outputs)
    return nb, json.loads(text.split('AP632=', 1)[1])


def test_saved_html_and_provenance():
    nb = nbformat.read(NOTEBOOK, 4)
    check_provenance(nb)
    check_html(outputs(nb))


def test_fresh_html_and_artists(fresh):
    nb, data = fresh
    check_provenance(nb)
    check_html(outputs(nb))
    check_artists(data['artists'])


def test_all_216_records_by_condition_variant_id(fresh):
    data = fresh[1]
    assert data['fits'] == 18 and len(data['paired']) == 216
    keyed = {(r['condition'], r['variant'], r['id']): r for r in data['paired']}
    assert set(keyed) == {(c, v, identity) for c in ALL_CONDITIONS for v in VARIANTS for identity in IDS}
    for (condition, variant, identity), r in keyed.items():
        target = 'toy-positive' if int(identity[-2:]) % 2 else 'toy-negative'
        bad = condition.startswith('eval_only')
        assert r['target'] == r['baseline_prediction'] == target
        assert r['prediction'] == (('toy-negative' if target == 'toy-positive' else 'toy-positive') if bad else target)
        assert r['class_order'] == ['toy-negative', 'toy-positive']
        positive = (1 + probability_delta()) / 2
        base = [1-positive, positive] if target == 'toy-positive' else [positive, 1-positive]
        np.testing.assert_allclose(r['baseline_probability'], base, atol=1e-7, rtol=0)
        np.testing.assert_allclose(r['probability'], base[::-1] if bad else base, atol=1e-7, rtol=0)


@pytest.mark.parametrize('source', ['saved', 'fresh'])
@pytest.mark.parametrize('mutation', ['swap', 'unit', 'missing_preview'])
def test_html_negative_controls(fresh, source, mutation):
    htmls = outputs(nbformat.read(NOTEBOOK, 4) if source == 'saved' else fresh[0])
    if mutation == 'swap':
        htmls = [h.replace('synchronized', 'TEMP').replace('eval_only', 'synchronized').replace('TEMP', 'eval_only') for h in htmls]
    elif mutation == 'unit':
        assert '-100.0' in htmls[1]
        htmls[1] = htmls[1].replace('-100.0', '-1.0')
    else:
        assert '<th>eval-11</th>' in htmls[0]
        htmls[0] = htmls[0].replace('<th>eval-11</th>', '<th>eval-10</th>')
    with pytest.raises(AssertionError):
        check_html(htmls)


@pytest.mark.parametrize('mutation', ['swap', 'unit', 'probability'])
def test_artist_negative_controls(fresh, mutation):
    axes = copy.deepcopy(fresh[1]['artists'])
    if mutation == 'swap':
        axes[0]['ticks'] = ['original', 'eval_only', 'synchronized']
    elif mutation == 'unit':
        axes[0]['lines'][0]['y'][-1] = -1
    else:
        axes[1]['lines'][0]['y'][-1] = .9
    with pytest.raises(AssertionError):
        check_artists(axes)
