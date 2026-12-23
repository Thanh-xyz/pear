"""AP655: validate actual HTML cells, not only notebook kernel variables.

The quadratic reference below is intentionally independent of pair_counts:
it is a tiny-fixture test oracle, not another production metric implementation.
"""
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
from itertools import combinations, product
import re

import nbformat
from nbclient import NotebookClient
import pytest

from examples.phobert_sigmoid_rank_saturation_offline import run_diagnostic
from test_phobert_sigmoid_rank_saturation_notebook import GUARD, NOTEBOOK, ROOT


class TableCells(HTMLParser):
    """Read semantic table sections, including Styler, ignoring every CSS ID."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.headers, self.rows = [], []
        self.section = self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in ('thead', 'tbody'):
            self.section = tag
        elif tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ('th', 'td'):
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr':
            if self.section == 'thead':
                self.headers = self.row
            elif self.section == 'tbody':
                self.rows.append(self.row)
        elif tag in ('thead', 'tbody'):
            self.section = None

    def records(self):
        assert self.headers and len(set(self.headers)) == len(self.headers)
        assert all(len(row) == len(self.headers) for row in self.rows)
        return [dict(zip(self.headers[1:], row[1:])) for row in self.rows]


@pytest.fixture(scope='module')
def rendered_html():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    executed = NotebookClient(
        notebook, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}},
    ).execute()
    code = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code)
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    html = [o.data['text/html'] for c in code for o in c.outputs
            if 'text/html' in o.get('data', {})]
    assert len(html) == 4
    return html


def indexed(records, keys):
    result = {tuple(row[k] for k in keys): row for row in records}
    assert len(result) == len(records), 'duplicate displayed identity'
    return result


def validate_tables(html):
    manifest, fixture, harness_summary = run_diagnostic()
    tables = [TableCells(text) for text in html]
    assert len(tables) == 4
    provenance = {row[0]: row[1] for row in tables[0].rows}
    expected_provenance = dict(
        manifest, notebook_task_id='AP569',
        source_sha256=sha256((ROOT / 'examples/phobert_sigmoid_rank_saturation_offline.py')
                             .read_bytes()).hexdigest(),
    )
    assert set(provenance) == set(expected_provenance)
    for key, value in expected_provenance.items():
        # Plain pandas HTML intentionally truncates long provenance values.
        shown = provenance[key]
        if shown.endswith('...'):
            assert len(shown) >= 40 and str(value).startswith(shown[:-3])
        else:
            assert shown == str(value)

    score_rows, summary_rows, trace_rows = [table.records() for table in tables[1:]]
    assert (len(score_rows), len(summary_rows), len(trace_rows)) == (24, 12, 48)
    identity = ('scenario', 'tier', 'question_id')
    scores = indexed(score_rows, identity)
    expected_scores = indexed(fixture.to_dict('records'), identity)
    assert scores.keys() == expected_scores.keys()
    for key, expected in expected_scores.items():
        shown = scores[key]
        assert set(shown) == set(expected) | {'review_status'}
        for column, value in expected.items():
            formatted = (format(value, '.1f') if column == 'logit' else
                         format(value, '.17g') if column == 'probability' else str(value))
            assert shown[column] == formatted, (key, column)
        assert shown['review_status'] == 'not_reviewed'

    group_keys = ('scenario', 'tier', 'score')
    summaries = indexed(summary_rows, group_keys)
    harness = indexed(harness_summary.to_dict('records'), group_keys)
    assert summaries.keys() == harness.keys()
    trace_keys = group_keys + ('positive_id', 'negative_id')
    traces = indexed(trace_rows, trace_keys)
    expected_trace_keys = set()
    for key, expected in harness.items():
        scenario, tier, score = key
        group = [r for r in expected_scores.values()
                 if r['scenario'] == scenario and r['tier'] == tier]
        positives = [r for r in group if r['correctness'] == 1]
        negatives = [r for r in group if r['correctness'] == 0]
        credits = Counter()
        for pos, neg in product(positives, negatives):
            trace_key = key + (pos['question_id'], neg['question_id'])
            expected_trace_keys.add(trace_key)
            shown = traces[trace_key]
            a, b = pos[score], neg[score]
            credit = 1 if a > b else 0 if a < b else .5
            credits[credit] += 1
            assert shown == dict(zip(group_keys, key), positive_id=pos['question_id'],
                                 negative_id=neg['question_id'],
                                 positive_score=format(a, '.17g'),
                                 negative_score=format(b, '.17g'),
                                 concordant=str(int(credit == 1)),
                                 discordant=str(int(credit == 0)),
                                 tied_cross_label=str(int(credit == .5)))
        n_pairs = len(positives) * len(negatives)
        assert n_pairs == 4 and sum(credits.values()) == n_pairs
        independent = dict(
            n_questions=len(group), concordant=credits[1], discordant=credits[0],
            tied_cross_label=credits[.5], n_cross_label_pairs=n_pairs,
            tied_all_pairs=sum(a[score] == b[score] for a, b in combinations(group, 2)),
            auc_pairwise=(credits[1] + .5 * credits[.5]) / n_pairs,
        )
        shown = summaries[key]
        assert set(shown) == set(expected)
        for column, value in expected.items():
            if column.startswith('auc_'):
                assert shown[column] == format(value, '.3f')
                assert float(shown[column]) == pytest.approx(independent['auc_pairwise'], abs=.0005)
            else:
                assert shown[column] == str(value)
                if column in independent:
                    assert int(shown[column]) == independent[column]
    assert traces.keys() == expected_trace_keys


def test_all_rendered_cells_match_harness_and_independent_id_pairs(rendered_html):
    validate_tables(rendered_html)


def test_displayed_precision_preserves_control_and_saturation(rendered_html):
    rows = TableCells(rendered_html[1]).records()
    for tier in ('local', 'flash', 'pro'):
        control = [r for r in rows if r['tier'] == tier and r['scenario'] == 'moderate_control']
        saturated = [r for r in rows if r['tier'] == tier and r['scenario'] == 'positive_saturation']
        assert len({float(r['probability']) for r in control}) == 4
        assert all(0 < float(r['probability']) < 1 for r in control)
        assert {r['probability'] for r in saturated} == {'1'}
    summary = indexed(TableCells(rendered_html[2]).records(), ('scenario', 'tier', 'score'))
    changes = [float(summary['positive_saturation', t, 'probability']['auc_pairwise']) -
               float(summary['positive_saturation', t, 'logit']['auc_pairwise'])
               for t in ('local', 'flash', 'pro')]
    assert changes == [-.5, .5, 0.]  # Not a claim that sigmoid always lowers AUC.


def corrupt_cell(html, row_number, column, replacement):
    """Mutate only one displayed td; never kernel state or source files."""
    headers = TableCells(html).headers[1:]
    column_number = headers.index(column)
    body = re.search(r'<tbody>(.*?)</tbody>', html, re.S)
    rows = list(re.finditer(r'<tr[^>]*>.*?</tr>', body.group(1), re.S))
    row = rows[row_number]
    cells = list(re.finditer(r'(<td\b[^>]*>)(.*?)(</td>)', row.group(), re.S))
    cell = cells[column_number]
    start = body.start(1) + row.start() + cell.start(2)
    end = body.start(1) + row.start() + cell.end(2)
    return html[:start] + replacement + html[end:]


@pytest.mark.parametrize('table,column,value', [
    (3, 'positive_score', '999'),
    (2, 'tied_cross_label', '1'),
    (3, 'score', 'probability'),
])
def test_corrupted_rendered_html_is_rejected(rendered_html, table, column, value):
    mutated = list(rendered_html)
    mutated[table] = corrupt_cell(mutated[table], 0, column, value)
    assert mutated != rendered_html
    with pytest.raises((AssertionError, KeyError)):
        validate_tables(mutated)


def test_css_ids_are_not_lineage_keys(rendered_html):
    renamed = [re.sub(r'T_[0-9a-f]+', 'T_css_changed', text) for text in rendered_html]
    validate_tables(renamed)
