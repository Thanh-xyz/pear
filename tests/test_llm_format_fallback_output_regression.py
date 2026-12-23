"""AP628: independent synthetic oracle against rendered HTML, not helper variables."""
from copy import deepcopy
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_format_fallback_offline.ipynb'
CONDITIONS = ('standard', 'broken_json', 'duplicate_key', 'wrong_type', 'client_error')
# Deliberately not imported from the replay/router/helper: locked raw schedule.
SCHEDULE = (
    ('format-001', 1, 0, False, True),
    ('format-002', 2, 0, True, False),
    ('format-003', 3, 1, True, False),
    ('format-004', 4, 2, True, True),
    ('format-005', 5, 2, False, False),
    ('format-006', 1, 0, True, None),
)
METRICS = {'input_tokens': '10', 'output_tokens': '2', 'thinking_tokens': '0',
           'cost_usd': '0.001', 'latency_s': '0.02'}


class TableParser(HTMLParser):
    """Small stdlib parser preserving text and expanding pandas rowspans."""
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None
        self.pending = {}

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell = []
            self.span = int(dict(attrs).get('rowspan', 1))

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append((''.join(self.cell).strip(), self.span))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            expanded, col = [], 0
            def inherited():
                nonlocal col
                while col in self.pending:
                    text, left = self.pending.pop(col)
                    expanded.append(text)
                    if left > 1:
                        self.pending[col] = (text, left - 1)
                    col += 1
            for text, span in self.row:
                inherited()
                expanded.append(text)
                if span > 1:
                    self.pending[col] = (text, span - 1)
                col += 1
            inherited()
            self.rows.append(expanded)
            self.row = None


def html_tables(notebook, cell_index):
    tables = []
    for output in notebook.cells[cell_index].get('outputs', []):
        html = output.get('data', {}).get('text/html')
        if html:
            parser = TableParser()
            parser.feed(html)
            tables.append(parser.rows)
    return tables


def records(table):
    # Ordinary DataFrame HTML has a leading index header/cell.
    return [dict(zip(table[0][1:], row[1:], strict=True)) for row in table[1:]]


def boolean(value):
    return 'None' if value is None else str(value)


def check_output(notebook, ids):
    selected = [r for t in html_tables(notebook, 4) for r in records(t)]
    assert len(selected) == len(ids) * 5
    assert len({(r['id'], r['condition']) for r in selected}) == len(selected)
    expected = {}
    for id_, difficulty, tier, correct, pro_correct in SCHEDULE:
        for condition in CONDITIONS:
            normal = condition == 'standard'
            expected[id_, condition] = {
                'id': id_, 'condition': condition,
                'difficulty': str(difficulty) if normal else 'None',
                'parse_error': str(condition in CONDITIONS[1:4]),
                'error': 'client_error' if condition == 'client_error' else 'None',
                'client_error': str(condition == 'client_error'),
                'fallback': str(not normal), 'tier': str(tier if normal else 2),
                'correctness': boolean(correct if normal else pro_correct),
                'review_status': 'not_reviewed',
            }
    assert {r['id'] for r in selected} == set(ids)
    for row in selected:
        assert row == expected[row['id'], row['condition']]

    summary, transitions, comparisons = html_tables(notebook, 5)
    summary = records(summary)
    assert [r['condition'] for r in summary] == list(CONDITIONS)
    for row, condition, count in zip(summary, CONDITIONS, (0, 6, 6, 6, 6), strict=True):
        assert row == dict(condition=condition, n_ids='6', fallback_count=str(count),
                           parse_error_count=str(6 if condition in CONDITIONS[1:4] else 0),
                           client_error_count=str(6 if condition == 'client_error' else 0),
                           fallback_rate_pct='100.0' if count else '0.0')

    # Inspect all 36 cells, including zeros, using raw per-ID schedule pairs.
    assert transitions[:2] == [['', 'variant_tier', '0', '1', '2'],
                               ['condition', 'standard_tier', '', '', '']]
    actual = {}
    for condition, source, *counts in transitions[2:]:
        assert len(counts) == 3
        for target, count in enumerate(counts):
            key = condition, int(source), target
            assert key not in actual
            actual[key] = int(count)
    expected_cells = {}
    for condition in CONDITIONS[1:]:
        raw_pairs = [(r[2], 2) for r in SCHEDULE]
        for source in range(3):
            for target in range(3):
                expected_cells[condition, source, target] = raw_pairs.count((source, target))
    assert actual == expected_cells

    for row, condition in zip(records(comparisons), CONDITIONS[1:], strict=True):
        pairs = [(r[3], r[4]) for r in SCHEDULE if r[4] is not None]
        assert row == dict(condition=condition, n_ids='6',
                           parse_error='0' if condition == 'client_error' else '6',
                           client_error='6' if condition == 'client_error' else '0', fallback='6',
                           observed_correctness_pairs=str(len(pairs)), unobserved_correctness_pairs='1',
                           improved=str(sum(not a and b for a, b in pairs)),
                           degraded=str(sum(a and not b for a, b in pairs)),
                           unchanged=str(sum(a == b for a, b in pairs)))

    overhead, = html_tables(notebook, 7)
    overhead = records(overhead)
    assert len(overhead) == 25
    assert {(r['condition'], r['measurement']) for r in overhead} == {
        (c, m) for c in CONDITIONS for m in METRICS}
    for row in overhead:
        assert row == dict(condition=row['condition'], measurement=row['measurement'],
                           known_count='1', unknown_count='5',
                           known_subtotal=METRICS[row['measurement']], strict_total='None')


def test_saved_html_contract():
    check_output(nbformat.read(NOTEBOOK, 4), ['format-001'])


def test_clean_kernel_all_id_html(tmp_path):
    notebook_hash = hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest()
    old_root = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP281'
    before = {str(p.relative_to(old_root)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in old_root.rglob('*') if p.is_file()}
    notebook = nbformat.read(NOTEBOOK, 4)
    # Wrap imported export in the CHILD kernel. Keep real ROOT for source hashes;
    # return a relative display path without changing notebook's export cell.
    notebook.cells[1].source += f'''
_original_export = export_view
def export_view(*args, **kwargs):
    kwargs['artifact_root'] = {str(tmp_path)!r}
    run, manifest = _original_export(*args, **kwargs)
    assert all((ROOT / p).is_file() for p in manifest['source_sha256'])
    class DisplayPath:
        def relative_to(self, root):
            assert root == ROOT
            return run
    return DisplayPath(), manifest
'''
    original_selection = notebook.cells[4].source
    notebook.cells[4].source = '\n'.join(
        original_selection.replace("selected_id = 'format-001'", f'selected_id = {row[0]!r}')
        for row in SCHEDULE)
    executed = NotebookClient(notebook, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    check_output(executed, [r[0] for r in SCHEDULE])
    assert hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest() == notebook_hash
    assert before == {str(p.relative_to(old_root)): hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in old_root.rglob('*') if p.is_file()}
    manifests = list(tmp_path.glob('*/manifest.json'))
    assert len(manifests) == 1
    manifest = json.loads(manifests[0].read_text())
    for path, digest in manifest['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
    for path, digest in manifest['files'].items():
        assert hashlib.sha256((manifests[0].parent / path).read_bytes()).hexdigest() == digest


@pytest.mark.parametrize('mutation', ['tier', 'error_kind', 'strict_total'])
def test_output_negative_controls(mutation):
    notebook = deepcopy(nbformat.read(NOTEBOOK, 4))
    cell = 7 if mutation == 'strict_total' else 4
    for output in notebook.cells[cell].outputs:
        if 'text/html' not in output.get('data', {}):
            continue
        html = output.data['text/html']
        if mutation == 'tier':
            old, new = '<td>0</td>', '<td>2</td>'
        elif mutation == 'error_kind':
            old = '<td>True</td>\n      <td>None</td>\n      <td>False</td>'
            new = '<td>False</td>\n      <td>client_error</td>\n      <td>True</td>'
        else:
            old, new = '<td>None</td>', '<td>10</td>'
        assert old in html
        output.data['text/html'] = html.replace(old, new, 1)
        break
    with pytest.raises(AssertionError):
        check_output(notebook, ['format-001'])
