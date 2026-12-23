"""AP285: fresh-kernel UI and AP210 reporting-only control."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest
from sklearn.tree import DecisionTreeClassifier

from examples import ablation_group_weighting_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/ablation_group_weighting_offline.ipynb'

# Install before the notebook imports display/fit_predict. Snapshots are taken at
# the UI boundary, not from the final namespace (which can hide display errors).
CAPTURE_UI = r'''
import json
from copy import deepcopy
import IPython.display as ui_display
import matplotlib.pyplot as plt
from matplotlib.container import BarContainer
from sklearn.tree import DecisionTreeClassifier
from examples import ablation_group_weighting_offline as ap593_harness
ap593 = {'tables': [], 'figures': [], 'calls': [], 'duplicates': []}
def ap593_frame(frame):
    return json.loads(frame.to_json(orient='split', double_precision=15))
ap593_display_original = ui_display.display
def ap593_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, __import__('pandas').DataFrame):
            ap593['tables'].append(ap593_frame(obj))
            assert ap593['calls'] == ['fit', 'predict', 'fit', 'predict']
    return ap593_display_original(*objects, **kwargs)
ui_display.display = ap593_display
ap593_fit_original = DecisionTreeClassifier.fit
ap593_predict_original = DecisionTreeClassifier.predict
def ap593_fit(self, *args, **kwargs):
    ap593['calls'].append('fit')
    return ap593_fit_original(self, *args, **kwargs)
def ap593_predict(self, *args, **kwargs):
    ap593['calls'].append('predict')
    return ap593_predict_original(self, *args, **kwargs)
DecisionTreeClassifier.fit = ap593_fit
DecisionTreeClassifier.predict = ap593_predict
ap593_fit_predict_original = ap593_harness.fit_predict
def ap593_fit_predict(train, evaluation):
    assert 'ledger' not in ap593, 'only one fit pass permitted'
    predictions, records = ap593_fit_predict_original(train, evaluation)
    ap593['ledger'] = ap593_frame(predictions)
    ap593['train'] = ap593_frame(train)
    ap593['evaluation'] = ap593_frame(evaluation)
    ap593['fits'] = deepcopy(records)
    return predictions, records
ap593_harness.fit_predict = ap593_fit_predict
ap593_duplicate_original = ap593_harness.duplicate_observation
def ap593_duplicate(predictions):
    before = predictions.copy(deep=True)
    result = ap593_duplicate_original(predictions)
    __import__('pandas').testing.assert_frame_equal(predictions, before)
    ap593['duplicates'].append(ap593_frame(result))
    return result
ap593_harness.duplicate_observation = ap593_duplicate
ap593_show_original = plt.show
def ap593_show(*args, **kwargs):
    figure = plt.gcf()
    ap593['figures'].append([{
        'title': ax.get_title(), 'xlabel': ax.get_xlabel(),
        'ylabel': ax.get_ylabel(), 'ylim': list(ax.get_ylim()),
        'ticks': [t.get_text() for t in ax.get_xticklabels()],
        'bars': [{'label': c.get_label(), 'heights': [float(b.get_height()) for b in c]}
                 for c in ax.containers if isinstance(c, BarContainer)],
        'legend': [t.get_text() for t in ax.get_legend().get_texts()],
        'legend_title': ax.get_legend().get_title().get_text(),
    } for ax in figure.axes])
    return ap593_show_original(*args, **kwargs)
plt.show = ap593_show
'''


def _frame(value):
    return pd.DataFrame(value['data'], index=value['index'], columns=value['columns'])


def _digest(value):
    text = json.dumps(value, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(',', ':'))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _assert_display_contract(payload):
    """Independent estimand arithmetic on the one fitted prediction ledger."""
    assert payload['calls'] == ['fit', 'predict', 'fit', 'predict']
    tables = list(map(_frame, payload['tables']))
    assert len(tables) == 6
    metadata, fits, sizes, metrics, deltas, control = tables
    train, evaluation = _frame(payload['train']), _frame(payload['evaluation'])
    ledger = _frame(payload['ledger'])
    assert len(ledger) == 12 and ledger.group_id.nunique() == 3
    pd.testing.assert_frame_equal(ledger[['id', 'group_id', 'target']],
                                  evaluation[['id', 'group_id', 'target']])
    assert set(train.id).isdisjoint(evaluation.id)
    assert set(train.group_id).isdisjoint(evaluation.group_id)
    fixture_hash = _digest({'train': train.to_dict('records'),
                            'eval': evaluation.to_dict('records')})
    assert metadata.iloc[0].fixture_sha256 == fixture_hash
    assert fixture_hash == 'b8aba0deee165d5bcd4f53d570b8f3f0a39fd72afea9bfd6c09c0b099f2e4413'
    assert metadata.iloc[0].review_status == 'not_reviewed'
    assert (metadata.iloc[0].n_eval_rows, metadata.iloc[0].n_eval_groups) == (12, 3)
    assert (metadata.iloc[0].n_train_rows, metadata.iloc[0].n_train_groups) == (12, 6)
    pd.testing.assert_frame_equal(fits, pd.DataFrame(payload['fits']))
    assert fits.variant.tolist() == ['x_only', 'z_only']
    for fit, feature in zip(fits.to_dict('records'), ('x', 'z')):
        assert fit['features'] == [feature]
        assert fit['train_ids'] == train.id.tolist()
        assert fit['n_train_rows'] == 12
        assert fit['fit_input_sha256'] == _digest(train[[feature, 'target']].to_dict('records'))
    # Construct expected copies independently: do not reuse duplicate_observation.
    copies = pd.concat([ledger.loc[ledger.group_id.eq('small-a')].iloc[[0]]] * 8,
                       ignore_index=True)
    copies['id'] = [f'synthetic-copy-{i}' for i in range(8)]
    duplicated = pd.concat([ledger, copies], ignore_index=True)
    assert len(payload['duplicates']) == 2
    for actual in payload['duplicates']:
        pd.testing.assert_frame_equal(_frame(actual), duplicated)
    expected_metrics, expected_deltas, expected_sizes = [], [], {}
    for name, population, n in [('original', ledger, 12), ('duplicated', duplicated, 20)]:
        assert len(population) == n and population.id.is_unique
        groups = sorted(set(population.group_id))
        assert len(groups) == 3
        expected_sizes[name] = {g: sum(population.group_id == g) for g in groups}
        scores = {}
        for variant in ('x_only', 'z_only'):
            rows = population.to_dict('records')
            correct = [int(row[variant] == row['target']) for row in rows]
            row_score = sum(correct) / n
            group_score = sum(
                sum(ok for row, ok in zip(rows, correct) if row['group_id'] == g)
                / expected_sizes[name][g] for g in groups) / len(groups)
            scores[variant] = (row_score, group_score)
            expected_metrics.append(dict(variant=variant, n_rows=n, n_groups=3,
                row_weighted_accuracy=row_score, equal_group_accuracy=group_score,
                population=name))
        expected_deltas.append(dict(contrast='z_only - x_only', n_rows=n, n_groups=3,
            row_weighted_accuracy_delta=scores['z_only'][0] - scores['x_only'][0],
            equal_group_accuracy_delta=scores['z_only'][1] - scores['x_only'][1],
            population=name))
    expected_sizes = pd.DataFrame(expected_sizes)
    pd.testing.assert_frame_equal(sizes, expected_sizes, check_names=False)
    pd.testing.assert_frame_equal(metrics, pd.DataFrame(expected_metrics), atol=1e-14, rtol=0)
    pd.testing.assert_frame_equal(deltas, pd.DataFrame(expected_deltas), atol=1e-14, rtol=0)
    pd.testing.assert_frame_equal(control, pd.DataFrame([dict(
        control='8 copies of one small-a row; no new fit', original_n_rows=12,
        duplicated_n_rows=20, original_n_groups=3, duplicated_n_groups=3,
        fit_records_unchanged=True, review_status='not_reviewed')]))
    assert len(payload['figures']) == 2
    sizes_axes, metric_axes = payload['figures']
    assert len(sizes_axes) == 1 and len(metric_axes) == 2
    for ax, expected in [(sizes_axes[0], expected_sizes), *[
        (ax, metrics.pivot(index='variant', columns='population', values=key))
        for ax, key in zip(metric_axes, ('row_weighted_accuracy', 'equal_group_accuracy'))]]:
        assert ax['ylim'][0] == 0 and ax['xlabel'] and ax['ylabel']
        assert ax['ticks'] == expected.index.tolist()
        assert ax['legend'] == expected.columns.tolist()
        assert [bar['label'] for bar in ax['bars']] == expected.columns.tolist()
        for bar in ax['bars']:
            assert bar['heights'] == pytest.approx(expected[bar['label']].tolist(), abs=1e-14)
    for ax, denominator in zip(metric_axes, ('N', 'G')):
        assert f'denominator {denominator}' in ax['title']
        assert 'N=12/G=3' in ax['legend_title'] and 'N=20/G=3' in ax['legend_title']
        assert ax['ylim'][1] == 1


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # Guard in the kernel too; Jupyter transport itself needs local sockets.
    guard = nbformat.v4.new_code_cell("import socket\ndef forbidden(*args, **kwargs):\n    raise AssertionError('offline notebook: network forbidden')\nsocket.socket.connect = forbidden\nsocket.create_connection = forbidden\nsocket.getaddrinfo = forbidden")
    nb.cells.insert(0, guard)
    nb.cells.insert(1, nbformat.v4.new_code_cell(CAPTURE_UI))
    nb.cells.append(nbformat.v4.new_code_cell(
        "print('AP593_UI_CAPTURE=' + json.dumps(ap593, allow_nan=False))"))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture(scope='module')
def displayed(executed):
    prefix = 'AP593_UI_CAPTURE='
    captures = [line[len(prefix):] for cell in executed.cells if cell.cell_type == 'code'
                for output in cell.outputs if output.output_type == 'stream'
                for line in output.text.splitlines() if line.startswith(prefix)]
    assert len(captures) == 1
    return json.loads(captures[0])


def test_fresh_kernel_displayed_estimands_and_bars(displayed):
    _assert_display_contract(displayed)


@pytest.mark.parametrize('mutation', ['swap_estimands', 'delta', 'bar_height'])
def test_display_mutations_fail_with_markers_intact(displayed, mutation):
    bad = deepcopy(displayed)
    if mutation == 'swap_estimands':
        table = bad['tables'][3]
        row = table['columns'].index('row_weighted_accuracy')
        group = table['columns'].index('equal_group_accuracy')
        for values in table['data']:
            values[row], values[group] = values[group], values[row]
    elif mutation == 'delta':
        table = bad['tables'][4]
        table['data'][0][table['columns'].index('row_weighted_accuracy_delta')] += .1
    else:
        bad['figures'][1][0]['bars'][0]['heights'][0] += .1
    # These are precisely the old smoke-test signals; all survive corruption.
    for marker in ('fixture_sha256', 'not_reviewed', 'fit_input_sha256', 'n_rows', 'n_groups'):
        assert marker in json.dumps(bad)
    assert len(bad['figures']) == 2
    with pytest.raises(AssertionError):
        _assert_display_contract(bad)


def test_clean_kernel_and_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 2
        assert any('text/html' in o.get('data', {}) for o in outputs)
        text = json.dumps(outputs)
        for marker in ('fixture_sha256', 'not_reviewed', 'fit_input_sha256', 'n_rows', 'n_groups'):
            assert marker in text


def test_offline_parity_and_no_refit(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('network forbidden')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    original_run, original_fit, original_predict = harness.run_example, DecisionTreeClassifier.fit, DecisionTreeClassifier.predict
    capture, calls = {}, []
    original_summary = harness.summarize

    def summary(predictions):
        capture.setdefault('predictions', predictions.copy(deep=True))
        return original_summary(predictions)

    def fit(self, *args, **kwargs):
        calls.append('fit')
        return original_fit(self, *args, **kwargs)

    def predict(self, *args, **kwargs):
        calls.append('predict')
        return original_predict(self, *args, **kwargs)

    def run(*args, **kwargs):
        assert not args and not kwargs  # UI must not write artifacts
        calls.append('run')
        return original_run()

    monkeypatch.setattr(harness, 'run_example', run)
    monkeypatch.setattr(harness, 'summarize', summary)
    monkeypatch.setattr(DecisionTreeClassifier, 'fit', fit)
    monkeypatch.setattr(DecisionTreeClassifier, 'predict', predict)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    try:
        assert calls == ['run', 'fit', 'predict', 'fit', 'predict']
        predictions = capture['predictions']
        before, fits = predictions.copy(deep=True), deepcopy(ns['cached']['fits'])
        duplicated = harness.duplicate_observation(predictions)
        assert original_summary(predictions) == ns['cached']['original']
        assert original_summary(duplicated) == ns['cached']['duplicated']
        pd.testing.assert_frame_equal(predictions, before)
        pd.testing.assert_frame_equal(duplicated.iloc[:12], before)
        assert ns['cached']['fits'] == fits
        assert calls == ['run', 'fit', 'predict', 'fit', 'predict']
        assert ns['cached'] == original_run()
        assert ns['fixture_sha256'] == 'b8aba0deee165d5bcd4f53d570b8f3f0a39fd72afea9bfd6c09c0b099f2e4413'
        assert len(ns['metrics']) == 4 and len(ns['deltas']) == 2
        for ax in (ns['ax_sizes'], *ns['axes']):
            assert ax.get_ylim()[0] == 0
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    finally:
        ns['plt'].close('all')
