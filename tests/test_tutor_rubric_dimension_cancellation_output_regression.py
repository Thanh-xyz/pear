"""AP597: compare actual HTML output, not cached result objects or PNG bytes.

Strict completeness is intentional: an abbreviated 72-row repr is not evidence
for 72 displayed criterion cells. Do not weaken this contract to accept ellipses.
"""
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from notebooks.tutor_rubric_dimension_cancellation_view import (
    CRITERIA, LABELS, run_experiment,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/tutor_rubric_dimension_cancellation_offline.ipynb"
MIME = "application/vnd.ap597.figure+json"
BOOTSTRAP = '''
import socket, sys, importlib.abc
def _ap597_denied(*args, **kwargs):
    raise RuntimeError('AP597 offline guard')
socket.socket.connect = socket.socket.connect_ex = _ap597_denied
socket.create_connection = socket.getaddrinfo = _ap597_denied
class _AP597NoBackend(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'openai', 'ollama', 'transformers', 'sentence_transformers'}:
            raise RuntimeError('AP597 real backend forbidden: ' + fullname)
sys.meta_path.insert(0, _AP597NoBackend())
# chain_eval imports chain constants; allow that module but forbid execution.
# Check the real module interfaces before patching: a stale name must fail closed.
import src.chains.chain as _ap597_chain
for _name in ('run_chain', '_default_client_factory'):
    assert callable(getattr(_ap597_chain, _name)), _name
    setattr(_ap597_chain, _name, _ap597_denied)
    try:
        getattr(_ap597_chain, _name)()
    except RuntimeError as exc:
        assert str(exc) == 'AP597 offline guard'
    else:
        raise AssertionError('missing chain guard: ' + _name)
for _connect in (socket.create_connection, socket.socket().connect, socket.socket().connect_ex, socket.getaddrinfo):
    try:
        _connect('192.0.2.1', 443)
    except RuntimeError as exc:
        assert str(exc) == 'AP597 offline guard'
    else:
        raise AssertionError('missing offline guard')
'''
FIGURE_CAPTURE = '''
display({'application/vnd.ap597.figure+json': {
    'title': fig._suptitle.get_text(),
    'axes': [{'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
        'ticks': [t.get_text() for t in ax.get_xticklabels()],
        'legend': [t.get_text() for t in ax.get_legend().get_texts()],
        'lines': [{'label': line.get_label(), 'x': list(map(float, line.get_xdata())),
                   'y': list(map(float, line.get_ydata()))} for line in ax.lines]
    } for ax in fig.axes]
}}, raw=True)
'''


class _HTMLTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.value = None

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


def _outputs(nb):
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code)
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    return outputs


def _tables(outputs):
    tables = []
    for output in outputs:
        html = output.get('data', {}).get('text/html')
        if html:
            parser = _HTMLTable()
            parser.feed(html if isinstance(html, str) else ''.join(html))
            tables.append(pd.DataFrame([r[1:] for r in parser.rows[1:]],
                                       columns=parser.rows[0][1:]))
    assert len(tables) == 5
    return tables


@pytest.fixture(scope='module')
def notebook_outputs():
    import nbformat
    from nbclient import NotebookClient
    original = NOTEBOOK.read_bytes()
    saved = nbformat.reads(original.decode(), as_version=4)
    fresh = deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    assert all(not c.outputs and c.execution_count is None
               for c in fresh.cells if c.cell_type == 'code')
    fresh.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    fresh.cells.append(nbformat.v4.new_code_cell(FIGURE_CAPTURE))
    try:
        executed = NotebookClient(fresh, timeout=120, kernel_name='python3',
            resources={'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    return {'saved': _outputs(saved), 'fresh': _outputs(executed)}


def _compare(actual, expected, keys):
    """Reconcile by displayed identity, reject missing/duplicate/extra rows."""
    assert list(actual.columns) == list(expected.columns)
    assert len(actual) == len(expected), 'Incomplete displayed table (possibly truncated repr)'
    assert not actual.duplicated(keys).any()
    actual = actual.set_index(keys).sort_index()
    expected = expected.set_index(keys).sort_index()
    assert actual.index.equals(expected.index)
    for col in expected.columns:
        if pd.api.types.is_numeric_dtype(expected[col]):
            np.testing.assert_allclose(pd.to_numeric(actual[col]), expected[col].astype(float),
                                       rtol=1e-12, atol=1e-14)
        else:
            # Pandas' saved HTML abbreviates hashes to display.max_colwidth=50.
            wanted = expected[col].map(lambda x: str(x)[:46] + '...' if len(str(x)) > 50 else str(x))
            assert actual[col].tolist() == wanted.tolist()


def _metric_expected(result):
    columns = ['schedule', 'criterion_vi', 'n_pairs', 'mae', 'signed_difference',
               'exact_agreement', 'pearson', 'spearman']
    return result['metrics'][columns].fillna('unknown')


@pytest.mark.parametrize('version', ['saved', 'fresh'])
def test_actual_display_tables_complete_and_keyed(notebook_outputs, version):
    provenance, metrics, cells, means, aggregate = _tables(notebook_outputs[version])
    expected = run_experiment()
    assert provenance.synthetic_only.tolist() == ['True']
    assert provenance.review_status.tolist() == ['not_reviewed']
    assert provenance.live_calls.tolist() == provenance.human_reviews.tolist() == ['0']
    assert provenance.usage.tolist() == provenance.cost.tolist() == ['None']
    _compare(metrics, _metric_expected(expected), ['schedule', 'criterion_vi'])
    _compare(aggregate, expected['aggregate'], ['schedule'])
    assert pd.to_numeric(aggregate.exact_agreement).eq(1).all()
    assert pd.to_numeric(aggregate.mae).eq(0).all()
    indexed = metrics.set_index(['schedule', 'criterion_vi'])
    for schedule in ('cancel_forward', 'cancel_reverse'):
        witness = indexed.loc[schedule].loc[[LABELS[CRITERIA[0]], LABELS[CRITERIA[2]]]]
        assert pd.to_numeric(witness.mae).eq(1).all()
        assert set(pd.to_numeric(witness.signed_difference)) == {-1, 1}
    for criterion in (CRITERIA[1], CRITERIA[3]):
        assert indexed.xs(LABELS[criterion], level=1)[['pearson', 'spearman']].eq('unknown').all().all()
    cell_columns = ['schedule', 'id', 'mode', 'source', 'payload_hash', 'criterion_vi',
                    'side_a', 'side_b', 'signed_difference', 'review_status']
    _compare(cells, expected['cells'][cell_columns], ['schedule', 'id', 'mode', 'criterion_vi'])
    _compare(means, expected['means'], ['schedule', 'id', 'mode'])


def test_figure_object_data_and_presentation(notebook_outputs):
    figures = [o['data'][MIME] for o in notebook_outputs['fresh'] if MIME in o.get('data', {})]
    assert len(figures) == 1
    figure = figures[0]
    assert figure['title'] == 'Synthetic only: n=6/6 paired IDs per criterion per schedule; one source, full mode'
    assert len(figure['axes']) == 2
    result = run_experiment()
    for ax, field, ylabel in zip(figure['axes'], ('signed_difference', 'mae'),
            ('Mean signed difference B − A (points)', 'Mean absolute error (points)')):
        assert ax['xlabel'] == 'Rubric criterion (integer ratings 1–5)'
        assert ax['ylabel'] == ylabel
        assert ax['ticks'] == [LABELS[c] for c in CRITERIA]
        assert ax['legend'] == list(result['metrics'].schedule.unique())
        lines = {line['label']: line for line in ax['lines'] if line['label'] in ax['legend']}
        assert set(lines) == set(ax['legend'])
        for schedule, line in lines.items():
            np.testing.assert_array_equal(line['x'], range(4))
            frame = result['metrics'].set_index(['schedule', 'criterion']).loc[schedule].loc[list(CRITERIA)]
            np.testing.assert_allclose(line['y'], frame[field].astype(float))
    assert sum('image/png' in o.get('data', {}) for o in notebook_outputs['saved']) == 1


@pytest.mark.parametrize('version', ['saved', 'fresh'])
@pytest.mark.parametrize('mutation', ['signed_difference', 'drop_row'])
def test_mutated_output_rejected(notebook_outputs, version, mutation):
    outputs = deepcopy(notebook_outputs[version])
    # Mutate actual HTML, leaving notebook/helper results untouched.
    table_output = [o for o in outputs if 'text/html' in o.get('data', {})][1]
    frame = _tables(outputs)[1]
    expected = _metric_expected(run_experiment())
    _compare(frame, expected, ['schedule', 'criterion_vi'])
    if mutation == 'signed_difference':
        frame.loc[4, 'signed_difference'] = '-1.0'
    else:
        frame = frame.drop(index=4)
    table_output['data']['text/html'] = frame.to_html()
    with pytest.raises(AssertionError):
        _compare(_tables(outputs)[1], expected, ['schedule', 'criterion_vi'])
