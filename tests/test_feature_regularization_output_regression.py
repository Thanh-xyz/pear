"""AP606: rendered HTML and show-time artists in one fresh offline kernel.

The independent oracle fits sklearn directly on the existing synthetic fixture;
it never calls run_experiment. Notebook/harness sources remain read-only.
"""
from copy import deepcopy
from decimal import Decimal
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression

from examples import feature_regularization_control_offline as h

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/feature_regularization_control_offline.ipynb'
VARIANTS = ('baseline', 'duplicated_fixed_C', 'duplicated_adjusted_C')
CONFIGS = ((1, h.BASE_C), (h.COPIES, h.BASE_C),
           (h.COPIES, h.BASE_C / h.COPIES))


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell = ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr':
            self.rows.append(self.row)
            self.row = None


def html_outputs(nb):
    return [o for c in nb.cells for o in c.get('outputs', [])
            if 'text/html' in o.get('data', {})]


def tables(nb):
    parsed = []
    for output in html_outputs(nb):
        parser = TableParser()
        parser.feed(output.data['text/html'])
        header, *body = parser.rows
        assert len(set(header)) == len(header)
        # pandas adds a separate index-name header for these two frames.
        if body and body[0][0] in ('original_feature', 'evaluation_id'):
            assert all(v == '' for v in body.pop(0)[1:])
        assert all(len(row) == len(header) for row in body), 'truncated HTML'
        parsed.append([dict(zip(header, row)) for row in body])
    assert len(parsed) == 5
    return parsed


def rounded_equal(text, wanted):
    """Half of last printed decimal, including scientific notation; no rtol."""
    displayed = Decimal(text)
    assert displayed.is_finite()
    half_unit = Decimal(5).scaleb(displayed.as_tuple().exponent - 1)
    assert abs(displayed - Decimal.from_float(float(wanted))) <= half_unit + Decimal('1e-15')


@pytest.fixture(scope='module')
def oracle():
    train, evaluation = h.make_fixture()
    assert (len(train), len(evaluation)) == (120, 80)
    assert evaluation.id.tolist() == [f'evaluation-{i:03d}' for i in range(80)]
    X, Z = (frame[['x0', 'x1', 'x2']].to_numpy() for frame in (train, evaluation))
    result = {}
    for variant, (copies, c) in zip(VARIANTS, CONFIGS):
        design = np.tile(X, (1, copies))
        model = LogisticRegression(C=c, penalty='l2', solver='lbfgs',
                                   fit_intercept=False, tol=h.SOLVER_TOL,
                                   max_iter=h.MAX_ITER, random_state=h.SEED)
        model.fit(design, train.target.to_numpy())
        inputs = dict(X=design.tolist(), y=train.target.tolist(), ids=train.id.tolist())
        # Canonical serialization specified independently of harness.digest.
        digest = hashlib.sha256(json.dumps(inputs, sort_keys=True, ensure_ascii=False,
                                allow_nan=False, separators=(',', ':')).encode()).hexdigest()
        result[variant] = dict(
            coef=model.coef_.reshape(copies, 3).sum(axis=0),
            raw_norm=np.linalg.norm(model.coef_),
            prob=model.predict_proba(np.tile(Z, (1, copies)))[:, 1],
            fit_sha256=digest, n_iter=int(model.n_iter_.max()))
    return result


GUARD_AND_SHOW_PROBE = '''
import socket, json, sys
from pathlib import Path
def _ap606_deny(*args, **kwargs):
    raise AssertionError('AP606 offline socket/DNS guard')
socket.socket.connect = _ap606_deny
socket.socket.connect_ex = _ap606_deny
socket.create_connection = _ap606_deny
socket.getaddrinfo = _ap606_deny
socket.gethostbyname = _ap606_deny
socket.gethostbyname_ex = _ap606_deny
socket.gethostbyaddr = _ap606_deny
for _probe in (lambda: socket.socket().connect(('127.0.0.1', 9)),
               lambda: socket.getaddrinfo('example.invalid', 443)):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('guard failed open')
import matplotlib.pyplot as plt
import pandas as pd
# Kernel-only presentation setting: never elide the fit hash in HTML. This
# does not modify notebook source, fixtures, fits, thresholds or evaluator.
pd.set_option('display.max_colwidth', None)
_ap606_original_show = plt.show
def _ap606_show(*args, **kwargs):
    _figure = plt.gcf()
    _snapshot = dict(ids=probabilities.index.tolist(), axes=[dict(
        lines=[dict(label=line.get_label(), x=line.get_xdata().tolist(),
                    y=line.get_ydata().tolist()) for line in ax.lines],
        xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(), title=ax.get_title(),
        ylim=list(ax.get_ylim()),
        legend=[t.get_text() for t in ax.get_legend().get_texts()])
        for ax in _figure.axes])
    print('AP606_SHOW=' + json.dumps(_snapshot))
    return _ap606_original_show(*args, **kwargs)
plt.show = _ap606_show
'''


@pytest.fixture(scope='module')
def executed():
    before = NOTEBOOK.read_bytes()
    nb = nbformat.reads(before.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD_AND_SHOW_PROBE))
    NotebookClient(nb, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    assert NOTEBOOK.read_bytes() == before
    nbformat.validate(nb)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in code for o in c.outputs) == 1
    snapshots = [json.loads(line.split('=', 1)[1]) for c in code for o in c.outputs
                 if o.output_type == 'stream' for line in o.text.splitlines()
                 if line.startswith('AP606_SHOW=')]
    assert len(snapshots) == 1
    return nb, snapshots[0]


def check_outputs(nb, snapshot, oracle):
    summary, checks, coefficients, preview, isolation = tables(nb)
    assert [r['variant'] for r in summary] == list(VARIANTS)
    assert [r['check'] for r in checks] == [
        'all_converged', 'fixed_C_changes_probabilities', 'fixed_C_changes_effective_norm',
        'adjusted_C_recovers_probabilities', 'adjusted_C_recovers_effective_coef',
        'adjusted_C_recovers_effective_norm']
    assert all(r['passed'] == 'True' for r in checks)
    base = oracle['baseline']
    for row, variant, (copies, c) in zip(summary, VARIANTS, CONFIGS):
        expected = oracle[variant]
        assert (int(row['n_train']), int(row['n_eval']), int(row['n_features'])) == (120, 80, 3 * copies)
        assert Decimal(row['C']) == Decimal(str(c))
        assert row['fit_sha256'] == expected['fit_sha256']
        assert row['converged'] == 'True'
        assert int(row['n_iter']) == expected['n_iter'] < h.MAX_ITER
        for field, value in {
            'raw_coef_norm': expected['raw_norm'],
            'effective_coef_norm': np.linalg.norm(expected['coef']),
            'max_probability_delta': np.max(np.abs(expected['prob'] - base['prob'])),
            'effective_coef_max_delta': np.max(np.abs(expected['coef'] - base['coef'])),
            'effective_norm_delta': abs(np.linalg.norm(expected['coef']) - np.linalg.norm(base['coef']))
        }.items():
            rounded_equal(row[field], value)
    # Six-decimal HTML gives a conservative half-unit interval, not exact zero.
    html_error = 5e-7
    fixed, adjusted = summary[1:]
    assert float(fixed['max_probability_delta']) - html_error > h.MIN_FIXED_PROB_CHANGE
    assert float(fixed['effective_norm_delta']) - html_error > h.COEF_ATOL
    for field, tolerance in [('max_probability_delta', h.PROB_ATOL),
                             ('effective_coef_max_delta', h.COEF_ATOL),
                             ('effective_norm_delta', h.COEF_ATOL)]:
        assert float(adjusted[field]) + html_error <= tolerance
    ids = [f'evaluation-{i:03d}' for i in range(80)]
    assert [r[''] for r in coefficients] == ['x0', 'x1', 'x2']
    assert [r[''] for r in preview] == ids[:8]
    assert list(preview[0]) == ['', *VARIANTS]
    assert list(coefficients[0]) == ['', *VARIANTS]
    for variant in VARIANTS:
        for i, row in enumerate(coefficients):
            rounded_equal(row[variant], oracle[variant]['coef'][i])
        for i, row in enumerate(preview):
            rounded_equal(row[variant], oracle[variant]['prob'][i])
    pairs = [(r['intervention'], r['variant']) for r in isolation]
    assert len(pairs) == len(set(pairs)) == 9
    assert set(pairs) == {(i, v) for i in ('inverted', 'arbitrary', 'dropped') for v in VARIANTS}
    flags = {'fit_hash_unchanged', 'parameters_unchanged',
             'effective_coef_unchanged', 'probabilities_unchanged'}
    for row in isolation:
        assert {key for key in row if key.endswith('_unchanged')} == flags
        assert all(row[key] == 'True' for key in flags)
        assert row['fit_sha256'] == oracle[row['variant']]['fit_sha256']
    assert snapshot['ids'] == ids
    assert len(snapshot['axes']) == 2
    for k, ax in enumerate(snapshot['axes']):
        assert ax['xlabel'] and ax['ylabel'] and ax['title']
        assert ax['legend'] == list(VARIANTS)
        assert [line['label'] for line in ax['lines']] == list(VARIANTS)
        for variant, line in zip(VARIANTS, ax['lines']):
            assert line['x'] == (['x0', 'x1', 'x2'] if k == 0 else list(range(80)))
            np.testing.assert_allclose(line['y'], oracle[variant]['coef' if k == 0 else 'prob'],
                                       atol=1e-12, rtol=0)
    assert snapshot['axes'][1]['ylim'] == [0, 1]
    np.testing.assert_allclose(oracle[VARIANTS[2]]['prob'], base['prob'], atol=h.PROB_ATOL, rtol=0)
    np.testing.assert_allclose(oracle[VARIANTS[2]]['coef'], base['coef'], atol=h.COEF_ATOL, rtol=0)


def test_clean_kernel_rendered_tables_and_show_time_curves(executed, oracle):
    check_outputs(*executed, oracle)


@pytest.mark.parametrize('mutation', ['C', 'variant', 'preview_id', 'isolation_flag', 'artist_ids', 'artist_curve'])
def test_checker_rejects_display_corruption(executed, oracle, mutation):
    nb, snapshot = deepcopy(executed)
    outputs = html_outputs(nb)
    if mutation in ('C', 'variant', 'preview_id', 'isolation_flag'):
        index, old, new = {
            'C': (0, '<td>0.0100</td>', '<td>0.0200</td>'),
            'variant': (0, '<td>baseline</td>', '<td>duplicated_fixed_C</td>'),
            'preview_id': (3, 'evaluation-000', 'evaluation-001'),
            'isolation_flag': (4, '<td>True</td>', '<td>False</td>'),
        }[mutation]
        assert old in outputs[index].data['text/html']
        outputs[index].data['text/html'] = outputs[index].data['text/html'].replace(old, new, 1)
    elif mutation == 'artist_ids':
        snapshot['ids'][0], snapshot['ids'][1] = snapshot['ids'][1], snapshot['ids'][0]
    else:
        snapshot['axes'][1]['lines'][0]['y'][-1] += .01
    with pytest.raises(AssertionError):
        check_outputs(nb, snapshot, oracle)
