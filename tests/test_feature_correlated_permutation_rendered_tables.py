"""AP674: clean-kernel CSV -> rendered HTML and plotted numeric contract (offline)."""
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/feature_correlated_permutation_offline.ipynb'


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.value = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('td', 'th'):
            self.value = ''

    def handle_data(self, data):
        if self.value is not None:
            self.value += data

    def handle_endtag(self, tag):
        if tag in ('td', 'th'):
            self.row.append(self.value.strip())
            self.value = None
        if tag == 'tr':
            self.rows.append(self.row)


def parse_table(html):
    parser = TableParser()
    parser.feed(html)
    return pd.DataFrame(parser.rows[1:], columns=parser.rows[0]).set_index('intervention')


def assert_summary(html, scores):
    actual = parse_table(html)
    expected = scores.groupby('intervention', sort=False).agg(
        accuracy_mean=('accuracy', 'mean'), delta_mean_pp=('delta_accuracy_pp', 'mean'),
        delta_sd_pp=('delta_accuracy_pp', 'std'), delta_min_pp=('delta_accuracy_pp', 'min'),
        delta_max_pp=('delta_accuracy_pp', 'max'), n_permutations=('permutation_seed', 'count'),
        n_eval=('n_eval', 'first'))
    assert list(actual.index) == list(expected.index)
    assert list(actual.columns) == list(expected.columns)
    for column in expected:
        np.testing.assert_allclose(pd.to_numeric(actual[column]), expected[column], rtol=0, atol=5.00001e-5)
    return expected


@pytest.fixture(scope='module')
def rendered(tmp_path_factory):
    directory = tmp_path_factory.mktemp('AP674-clean-kernel')
    artifact = directory / 'artifacts'
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    bootstrap = nbformat.v4.new_code_cell(f'''
from pathlib import Path
import socket
ARTIFACT_ROOT = Path({str(artifact)!r})
def deny_network(*args, **kwargs):
    raise AssertionError('AP674 clean Run All must stay offline')
socket.socket.connect = deny_network
socket.create_connection = deny_network
import sklearn.linear_model
fit_calls = []
original_fit = sklearn.linear_model.LogisticRegression.fit
def recording_fit(self, X, y, *args, **kwargs):
    fit_calls.append((X.copy(deep=True), y.copy(deep=True)))
    return original_fit(self, X, y, *args, **kwargs)
sklearn.linear_model.LogisticRegression.fit = recording_fit
''')
    audit = nbformat.v4.new_code_cell('''
assert len(fit_calls) == 1
pd.testing.assert_frame_equal(fit_calls[0][0], train.loc[:, FEATURES])
pd.testing.assert_series_equal(fit_calls[0][1], train.target)
assert input_hashes == {'train': frame_hash(train), 'evaluation': frame_hash(evaluation)}
assert pickle.dumps(head) == fitted_bytes
assert head.get_params() == dict(C=1.0, class_weight=None, dual=False, fit_intercept=True,
    intercept_scaling=1, l1_ratio=None, max_iter=2000, multi_class='deprecated', n_jobs=None,
    penalty='l2', random_state=443, solver='lbfgs', tol=0.0001, verbose=0, warm_start=False)
container = ax.containers[0]
points = container.lines[0]
segments = container.lines[2][0].get_segments()
plot_evidence = {'x': points.get_xdata().tolist(), 'y': points.get_ydata().tolist(),
    'segments': [s.tolist() for s in segments],
    'ticks': [t.get_text() for t in ax.get_xticklabels()],
    'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(), 'title': ax.get_title(),
    'legend': [t.get_text() for t in ax.get_legend().get_texts()],
    'fit_calls': len(fit_calls), 'nonmutation': True}
(ARTIFACT_ROOT / 'plot_evidence.json').write_text(json.dumps(plot_evidence, indent=2))
''')
    # Compare the full frozen parameter dictionary with the original estimator defaults,
    # rather than making this contract dependent on a particular sklearn version.
    audit.source = audit.source.replace(audit.source[audit.source.index('assert head.get_params()'):audit.source.index('container =')],
        "assert head.get_params() == LogisticRegression(C=1.0, solver='lbfgs', max_iter=2000, random_state=443).get_params()\n")
    notebook.cells = [bootstrap, *notebook.cells, audit]
    NotebookClient(notebook, timeout=180, kernel_name='python3', resources={'metadata': {'path': str(ROOT)}}).execute()
    nbformat.write(notebook, directory / 'executed_with_guards.ipynb')
    # Retain only the notebook's own cells for the saved clean output.
    notebook.cells = notebook.cells[1:-1]
    nbformat.write(notebook, directory / 'executed.ipynb')
    html = [o['data']['text/html'] for c in notebook.cells if c.cell_type == 'code'
            for o in c.outputs if 'text/html' in o.get('data', {})]
    return artifact, notebook, html


def test_clean_run_rendered_tables_and_witness(rendered):
    artifact, notebook, tables = rendered
    scores = pd.read_csv(artifact / 'permutations.csv')
    expected = assert_summary(tables[0], scores)
    saved = pd.read_csv(artifact / 'summary.csv').set_index('intervention')
    pd.testing.assert_frame_equal(saved, expected, check_exact=False, atol=1e-12)
    parser = TableParser()
    parser.feed(tables[1])
    split = pd.DataFrame(parser.rows[1:], columns=parser.rows[0])
    # pandas default split table contains the row-index column.
    split = split.set_index('split')
    assert split.loc['train', ['rows', 'groups']].tolist() == ['1200', '600']
    assert split.loc['synthetic_eval', ['rows', 'groups']].tolist() == ['800', '400']
    witness = parse_table(tables[2])
    assert pd.to_numeric(witness.loc[[f'x_copy_{i}' for i in range(5)], 'delta_accuracy_pp']).eq(0).all()
    assert float(witness.loc['redundant_group', 'delta_accuracy_pp']) == 100
    assert pd.to_numeric(witness.n_eval).eq(16).all()
    metadata = json.loads((artifact / 'metadata.json').read_text())
    assert metadata['synthetic_only'] and metadata['review_status'] == 'not_reviewed'
    assert metadata['real_feature_ablation'] == 'pending'
    assert metadata['permutation_seeds'] == list(range(100, 140))
    assert scores.groupby('intervention').permutation_seed.nunique().eq(40).all()
    assert not any(o.output_type == 'error' for c in notebook.cells if c.cell_type == 'code' for o in c.outputs)


@pytest.mark.parametrize('column', ['delta_mean_pp', 'delta_sd_pp'])
def test_changed_html_fails_without_csv_change(rendered, column):
    artifact, _, tables = rendered
    scores = pd.read_csv(artifact / 'permutations.csv')
    changed = parse_table(tables[0]).reset_index()
    changed.loc[1, column] = str(float(changed.loc[1, column]) + 0.01)
    with pytest.raises(AssertionError):
        assert_summary(changed.to_html(index=False), scores)


def test_actual_plot_coordinates_and_sample_sd(rendered):
    artifact, _, tables = rendered
    expected = assert_summary(tables[0], pd.read_csv(artifact / 'permutations.csv'))
    plot = json.loads((artifact / 'plot_evidence.json').read_text())
    x = np.arange(len(expected))
    np.testing.assert_array_equal(plot['x'], x)
    np.testing.assert_allclose(plot['y'], expected.delta_mean_pp, atol=1e-12)
    segments = np.asarray(plot['segments'])
    np.testing.assert_array_equal(segments[:, :, 0], np.column_stack([x, x]))
    np.testing.assert_allclose(segments[:, :, 1], np.column_stack([
        expected.delta_mean_pp - expected.delta_sd_pp,
        expected.delta_mean_pp + expected.delta_sd_pp]), atol=1e-12)
    assert plot['ticks'] == list(expected.index)
    assert 'percentage points' in plot['ylabel']
    assert '800' in plot['title'] and '400' in plot['title']
    assert plot['legend'] == ['Mean ± sample SD over 40 permutation seeds']
    assert plot['fit_calls'] == 1 and plot['nonmutation']
