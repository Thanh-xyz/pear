"""AP303: clean offline execution, harness parity and selector isolation."""
from pathlib import Path
from html.parser import HTMLParser

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples import ablation_winner_optimism_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/ablation_winner_optimism_offline.ipynb'


class _TableParser(HTMLParser):
    """Read pandas' rendered cells without optional lxml/html5lib packages."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.rows.append([])
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td'):
            self.rows[-1].append(''.join(self.cell).strip())
            self.cell = None


def _rendered_table(html):
    parser = _TableParser()
    parser.feed(html)
    header, *rows = parser.rows
    assert rows and all(len(row) == len(header) for row in rows)
    return pd.DataFrame(rows, columns=header)


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        "import socket\n"
        "def deny(*args, **kwargs):\n    raise AssertionError('offline: network forbidden')\n"
        "socket.socket.connect = deny\nsocket.socket.connect_ex = deny\n"
        "socket.create_connection = deny\nsocket.getaddrinfo = deny"))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_fresh_kernel_outputs_and_numerical_parity(executed):
    expected = harness.run_example()
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        tables = [o['data']['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
        assert len(tables) == 6
        html = ''.join(tables)
        # Full provenance must survive HTML formatting, not only capture hooks.
        for marker in (expected['fixture_sha256'], 'not_reviewed', 'n_groups',
                       'confirmatory_delta_pp', 'predictions_sha256', 'negative_control'):
            assert marker in html
        for record in expected['fit_ledger'] + expected['metrics']:
            for key, value in record.items():
                if key.endswith('_sha256'):
                    assert value in html
        ledger = next(_rendered_table(t) for t in tables if 'selection_delta_pp' in t)
        metrics = pd.DataFrame(expected['metrics'])
        for _, row in ledger.iterrows():
            for split, col in [('selection', 'selection_accuracy'), ('evaluation', 'confirmatory_accuracy')]:
                score = metrics.loc[(metrics.variant == row.variant) & (metrics.split == split), 'accuracy'].item()
                assert float(row[col]) == pytest.approx(score, abs=1e-6)


def test_code_imports_once_and_reporting_matches_harness(monkeypatch):
    original = harness.run_example
    expected = original()
    calls = []
    def run():
        calls.append('run')
        return original()
    monkeypatch.setattr(harness, 'run_example', run)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    with harness.network_blocked():
        for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    try:
        assert calls == ['run']
        assert ns['cached'] == expected
        assert ns['baseline'] == harness.VARIANTS[0][0]
        assert ns['winner'] == expected['selectors']['valid']['winner']
        for split, col in [('selection', 'selection_accuracy'), ('evaluation', 'confirmatory_accuracy')]:
            scores = {r['variant']: r['accuracy'] for r in expected['metrics'] if r['split'] == split}
            for name in ns['ledger'].index:
                assert ns['ledger'].loc[name, col] == scores[name]
                assert ns['ledger'].loc[name, col.replace('_accuracy', '_delta_pp')] == pytest.approx(
                    100 * (scores[name] - scores[ns['baseline']]))
        assert ns['summary']['apparent_evaluation_advantage'] == 0
        assert ns['summary']['winner_confirmation_minus_selection_pp'] == pytest.approx(-300 / 13)
        ax = ns['ax']
        assert ax.get_xlabel() and 'percentage points' in ax.get_ylabel() and ax.get_legend()
    finally:
        ns['plt'].close('all')


def test_confirmatory_changes_cannot_select_winner():
    train, selection, evaluation = harness.make_fixture()
    base = harness.run_example(train, selection, evaluation)
    changed = evaluation.copy(deep=True)
    changed['gold'] = changed.gold.map({'positive': 'negative', 'negative': 'positive'})
    altered = harness.run_example(train, selection, changed)
    for key in ('winner', 'scores', 'accessed_split', 'accessed_ids', 'tie_break'):
        assert altered['selectors']['valid'][key] == base['selectors']['valid'][key]
    assert altered['predictions'] == base['predictions']
    assert altered['fit_ledger'] == base['fit_ledger']


def test_heldout_row_order_and_fixed_tie_break():
    train, selection, evaluation = harness.make_fixture()
    base = harness.run_example(train, selection, evaluation)
    reordered = harness.run_example(train, selection.iloc[::-1], evaluation.iloc[::-1])
    for name in ('valid', 'negative_control'):
        for key in ('winner', 'scores', 'selection_accuracy', 'evaluation_accuracy', 'tie_break'):
            assert base['selectors'][name][key] == reordered['selectors'][name][key]
    assert base['fit_ledger'] == reordered['fit_ledger']
    scores = {v[0]: 0.5 for v in reversed(harness.VARIANTS)}
    assert harness.select_winner(scores, 'selection', [])['winner'] == harness.VARIANTS[0][0]
