"""AP622: independent synthetic oracle for displayed HTML, probes and artists."""
import ast
import copy
from html.parser import HTMLParser
from itertools import product
import json
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/feature_row_alignment_offline.ipynb'
VARIANTS = ('embedding_only', 'embedding_manual', 'embedding_manual_source')
IDS = [f'{i:04d}' for i in range(1, 11)]
INDEX = [91, -5, 22, 7, 300, 14, 22, 808, -2, 91]
FLAGS = list(product((False, True), repeat=3))
CONDITIONS = [''.join(str(int(x)) for x in f) for f in FLAGS]
QUESTIONS = ['x+1?', 'Tính 12*3', 'Chứng minh x>0', 'x^2=16?',
             r'Tính \sqrt{25}', 'Có bao nhiêu số 123?',
             'x+7?', 'Tính 28*4', 'Chứng minh y>3', 'y^2=81?']


def oracle(variant, positional=False):
    """Raw counts from the frozen questions; train-only population scaling.

    Only eight manual coordinates vary; the other fourteen are constant zero.
    This is a separate numerical implementation, not a call to AP353/evaluator.
    """
    emb = np.array([[(-20 if i % 2 == 0 else 20) + i / 100, i / 10, .25]
                    for i in range(10)])
    if positional:
        emb = emb[::-1]
    X = emb.copy()
    if variant != VARIANTS[0]:
        raw = np.array([[len(q), len(q.split()), sum(c.isdecimal() for c in q),
                         int('\\sqrt' in q), int('\\sqrt' in q), q.count('^'),
                         sum(q.count(c) for c in '+*>^='), int('Chứng minh' in q)]
                        for q in QUESTIONS], dtype=float)
        scale = raw[:6].std(axis=0)
        scale[scale == 0] = 1
        manual = (raw - raw[:6].mean(axis=0)) / scale
        X = np.column_stack([X, manual, np.zeros((10, 14))])
    if variant == VARIANTS[2]:
        X = np.column_stack([X, [[0, 1], [1, 0], [1, 0], [0, 1], [0, 1],
                                   [1, 0], [0, 0], [1, 0], [0, 1], [0, 0]]])
    centers = np.stack([X[:6:2].mean(axis=0), X[1:6:2].mean(axis=0)])
    scores = -np.mean((X[6:, None] - centers[None]) ** 2, axis=2)
    weights = np.exp(scores - scores.max(axis=1, keepdims=True))
    return X, weights / weights.sum(axis=1, keepdims=True)


class Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        if tag == 'tr':
            self.rows.append(self.row)


def records(html):
    rows = Rows(html).rows
    assert rows and all(len(r) == len(rows[0]) for r in rows)
    return [dict(zip(['_index'] + rows[0][1:], r)) for r in rows[1:]]


def check_html(htmls):
    assert len(htmls) == 8
    meta = {r['_index']: r['value'] for r in records(htmls[0])}
    for key, value in {'seed': '353', 'n_train': '6', 'n_eval': '4', 'conditions': '8',
                       'variant_comparisons': '24', 'review_status': 'not_reviewed',
                       'synthetic_only': 'True', 'heldout_auc': 'None', 'heldout_apgr': 'None'}.items():
        assert meta[key] == value
    # Pandas object-table rounding renders 1e-12 as 0.0; the actual tolerance is
    # checked at artist time below, not inferred from this lossy metadata cell.
    rows = records(htmls[1])
    assert len(rows) == 10
    for i, r in enumerate(rows):
        assert r == {'_index': str(i), 'split': 'train' if i < 6 else 'evaluation',
                     'pandas_index': str(INDEX[i]), 'id': IDS[i],
                     'group_id': f'train-group-{i}' if i < 6 else f'probe-group-{i-6}'}
    assert set(INDEX[:6]) & set(INDEX[6:]) == {22, 91}
    assert set(IDS[:6]).isdisjoint(IDS[6:])
    rows = records(htmls[2])
    assert len(rows) == 10
    for position, r in enumerate(rows):
        assert r['_index'] == r['mapping_position'] == str(position)
        assert r['id'] == IDS[9-position]
        np.testing.assert_allclose(ast.literal_eval(r['embedding']), oracle(VARIANTS[0])[0][9-position], rtol=0, atol=1e-14)
    rows = records(htmls[3])
    assert len(rows) == 8
    for i, (r, flags) in enumerate(zip(rows, FLAGS)):
        assert r == dict(zip(('_index', 'train_permuted', 'eval_permuted', 'mapping_permuted', 'condition'),
                             [str(i), *map(str, flags), CONDITIONS[i]]))
    for table, pairs in ((htmls[4], [(f, v) for f in FLAGS for v in VARIANTS]),
                         (htmls[5], [((True, False, True), VARIANTS[0])])):
        rows = records(table)
        assert len(rows) == len(pairs)
        for i, (r, (flags, variant)) in enumerate(zip(rows, pairs)):
            assert r['_index'] == str(i)
            assert r['variant'] == variant
            assert [r[k] for k in ('train_permuted', 'eval_permuted', 'mapping_permuted')] == list(map(str, flags))
            assert r['condition'] == ''.join(str(int(f)) for f in flags)
            assert float(r['max_probability_delta']) == 0
    rows = records(htmls[6])
    assert len(rows) == 3
    for i, (r, variant) in enumerate(zip(rows, VARIANTS)):
        good, gp = oracle(variant)
        bad, bp = oracle(variant, positional=True)
        wrong = [IDS[j+6] for j in range(4) if np.any(abs(good[j+6] - bad[j+6]) > 1e-12)]
        changed = [IDS[j+6] for j in range(4) if gp[j].argmax() != bp[j].argmax()]
        assert r == {'_index': str(i), 'variant': variant,
                     'wrong_feature_ids': '[' + ', '.join(wrong) + ']',
                     'changed_prediction_ids': '[' + ', '.join(changed) + ']',
                     'n_eval_probes': '4', 'wrong_feature_count': str(len(wrong)),
                     'changed_prediction_count': str(len(changed))}
    assert records(htmls[7]) == [{'_index': str(i*4+j), 'variant': v, 'id': key}
                               for i, v in enumerate(VARIANTS) for j, key in enumerate(IDS[6:])]


GUARD = '''
import builtins, socket, json
def _block(*a, **k):
    raise AssertionError('AP622: network/model forbidden')
for _n in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _n): setattr(socket.socket, _n, _block)
for _n in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _n, _block)
_original_import = builtins.__import__
def _offline(name, *a, **k):
    if name.split('.')[0] in {'torch', 'transformers', 'sentence_transformers', 'onnxruntime', 'huggingface_hub', 'openai', 'anthropic', 'httpx', 'requests', 'urllib3'}: _block()
    return _original_import(name, *a, **k)
builtins.__import__ = _offline
import matplotlib.pyplot as _plt
_figures = []
_show = _plt.show
def _capture(*a, **k):
    for n in _plt.get_fignums():
        _figures.append([dict(title=ax.get_title(), xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
            ylim=list(ax.get_ylim()), ticks=[t.get_text() for t in ax.get_xticklabels()],
            legend=[t.get_text() for t in ax.get_legend().get_texts()],
            lines=[[list(l.get_xdata()), list(l.get_ydata())] for l in ax.lines],
            bars=[[p.get_x()+p.get_width()/2, p.get_width(), p.get_height()] for p in ax.patches])
            for ax in _plt.figure(n).axes])
    return _show(*a, **k)
_plt.show = _capture
'''

CAPTURE = '''
_probes = []
for _case in run['cases']:
    for _v, _item in _case['result'].variants.items():
        _probes.append(dict(variant=_v, ids=_case['evaluation'].id.tolist(),
                            probability=_item.head.predict_proba(_item.eval_features).tolist()))
print('AP622=' + json.dumps(dict(figures=_figures, probes=_probes), default=float))
'''


@pytest.fixture(scope='module')
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CAPTURE))
    try:
        NotebookClient(nb, timeout=120, kernel_name='python3', resources={'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert all(c.execution_count is not None for c in nb.cells if c.cell_type == 'code')
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    text = ''.join(o.get('text', '') for o in nb.cells[-1].outputs)
    data = json.loads(text.split('AP622=', 1)[1])
    target = os.environ.get('AP622_ARTIFACT_DIR')
    if target:
        path = Path(target)
        path.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, path / 'executed.ipynb')
        (path / 'presentation.json').write_text(json.dumps(dict(html=htmls, **data), indent=2))
    return htmls, data


def check_artists(figures):
    assert len(figures) == 1 and len(figures[0]) == 2
    left, right = figures[0]
    assert left['title'] == 'Correct ID join: 24 comparisons'
    assert left['xlabel'] == right['xlabel'] == 'Feature variant'
    assert left['ylabel'] == 'Max absolute probability delta (unitless)'
    assert left['ylim'] == [0, 1.5e-12]
    assert left['ticks'] == right['ticks'] == list(VARIANTS)
    assert left['legend'] == ['ID-aligned: max over 8 conditions × 4 probes', 'Tolerance 1e-12 (rtol=0)']
    assert len(left['lines']) == 2 and not left['bars']
    np.testing.assert_array_equal(left['lines'][0], [[0, 1, 2], [0, 0, 0]])
    np.testing.assert_array_equal(left['lines'][1], [[0, 1], [1e-12, 1e-12]])
    assert right['title'] == 'WRONG positional join: negative control'
    assert right['ylabel'] == 'Eval probe count (out of 4 per variant)'
    assert right['ylim'] == [0, 4.6]
    assert right['legend'] == ['wrong_feature_count', 'changed_prediction_count']
    assert len(right['bars']) == 6 and not right['lines']
    np.testing.assert_allclose(right['bars'], [[i + offset, .25, height]
                               for offset, height in ((-.125, 4), (.125, 0)) for i in range(3)], rtol=0, atol=1e-14)


def test_displayed_tables(presentation):
    check_html(presentation[0])


def test_each_condition_each_probe(presentation):
    probes = presentation[1]['probes']
    assert len(probes) == 24
    for flags, cases in zip(FLAGS, [probes[i:i+3] for i in range(0, 24, 3)]):
        order = [2, 0, 3, 1] if flags[1] else list(range(4))
        for v, row in zip(VARIANTS, cases):
            assert row['variant'] == v
            assert row['ids'] == [IDS[6+i] for i in order]
            assert np.asarray(row['probability']).shape == (4, 2)
            np.testing.assert_allclose(row['probability'], oracle(v)[1][order], atol=1e-12, rtol=0)


def test_display_time_artists(presentation):
    check_artists(presentation[1]['figures'])


@pytest.mark.parametrize('mutation', ['id', 'mapping', 'condition', 'witness_swap'])
def test_html_mutations_fail(presentation, mutation):
    htmls = list(presentation[0])
    table, old, new = {'id': (1, '<td>0001</td>', '<td>1</td>'),
                       'mapping': (2, '[20.09, 0.9, 0.25]', '[20.08, 0.9, 0.25]'),
                       'condition': (4, '<td>001</td>', '<td>000</td>'),
                       'witness_swap': (6, '<td>[0007, 0008, 0009, 0010]</td>\n      <td>[]</td>',
                                       '<td>[]</td>\n      <td>[0007, 0008, 0009, 0010]</td>')}[mutation]
    assert old in htmls[table]
    htmls[table] = htmls[table].replace(old, new, 1)
    with pytest.raises(AssertionError):
        check_html(htmls)


@pytest.mark.parametrize('mutation', ['tolerance', 'count', 'unit'])
def test_artist_mutations_fail(presentation, mutation):
    figures = copy.deepcopy(presentation[1]['figures'])
    if mutation == 'tolerance':
        figures[0][0]['lines'][1][1] = [0, 0]
    elif mutation == 'count':
        figures[0][1]['bars'][0][2] = 3
    else:
        figures[0][0]['ylabel'] = 'AUC'
    with pytest.raises(AssertionError):
        check_artists(figures)
