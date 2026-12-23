"""AP687: source-keyed HTML contracts and presentation mutation sensitivity.

Execute the existing notebook, never duplicate its fit/evaluator. Proper-loss
oracles use scalar arithmetic on the actual held-out targets and predictions.
Styler UUIDs, CSS and row positions are deliberately not snapshot-tested.
"""
from html.parser import HTMLParser
import math
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/loso_single_class_offline.ipynb'


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None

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
            assert self.row is not None
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def table(html, key):
    parser = TableParser()
    parser.feed(html)
    headers, *rows = parser.rows
    assert '...' not in headers
    assert len(headers) == len(set(headers))
    assert all(len(row) == len(headers) for row in rows)
    records = [dict(zip(headers, row, strict=True)) for row in rows]
    assert len({r[key] for r in records}) == len(records)
    return {r[key]: r for r in records}


def number(row, column, expected):
    actual = float(row[column])
    assert math.isfinite(actual), (column, actual)
    # Six printed decimals: absolute rounding error, not relative tolerance.
    assert actual == pytest.approx(expected, abs=0.00000051, rel=0)


def rank_auc(targets, scores):
    """Tiny pair-count oracle; no sklearn or notebook aggregation reuse."""
    pos = [p for y, p in zip(targets, scores, strict=True) if y == 1]
    neg = [p for y, p in zip(targets, scores, strict=True) if y == 0]
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def assert_contract(htmls, stream, folds):
    assert len(htmls) == 2
    sources, coverage = table(htmls[0], 'source'), table(htmls[1], 'unit')
    expected = {'synthetic-A': (4, 4, 0), 'synthetic-B': (6, 0, 6),
                'synthetic-C': (8, 4, 4), 'synthetic-D': (10, 5, 5)}
    assert set(sources) == set(expected) == {f['held_out_source'] for f in folds}
    by_source = {f['held_out_source']: f for f in folds}
    valid_aucs, targets, scores = [], [], []
    for source, (n, zero, one) in expected.items():
        row, fold = sources[source], by_source[source]
        y, p = fold['targets'], fold['scores']
        assert len(y) == len(p) == n
        assert y.count(0) == zero and y.count(1) == one
        for column, value in {'n_samples': n, 'n_groups': n, 'n_train': 28-n,
                              'class_0': zero, 'class_1': one,
                              'n_eval_classes': 1 if not zero or not one else 2}.items():
            number(row, column, value)
        assert int(row['class_0']) + int(row['class_1']) == int(row['n_samples'])
        assert row['fit_completed'] == 'True'
        number(row, 'brier_per_eval_row', sum((a-b)**2 for a, b in zip(y, p)) / n)
        assert all(0 < score < 1 for score in p)
        number(row, 'log_loss_per_eval_row',
               -sum(math.log(score if target else 1-score)
                    for target, score in zip(y, p)) / n)
        if not zero or not one:
            assert row['auc'] == 'undefined (see auc_reason)'
            assert row['auc_reason'] == 'single_class_evaluation'
        else:
            auc = rank_auc(y, p)
            number(row, 'auc', auc)
            assert row['auc_reason'] == 'undefined (see auc_reason)'
            valid_aucs.append(auc)
        targets.extend(y)
        scores.extend(p)
    assert set(coverage) == {'held-out folds', 'evaluation rows'}
    for unit, valid, undefined, total in [('held-out folds', 2, 2, 4),
                                           ('evaluation rows', 18, 10, 28)]:
        row = coverage[unit]
        for column, value in {'valid_auc': valid, 'undefined_auc': undefined,
                              'total': total, 'coverage_fraction': valid/total}.items():
            number(row, column, value)
    macro = re.findall(r'^Macro valid-fold AUC:\s*([0-9.eE+-]+)\s*$', stream, re.M)
    pooled = re.findall(r'^Pooled OOF AUC:\s*([0-9.eE+-]+)\s*$', stream, re.M)
    assert len(macro) == len(pooled) == 1
    assert float(macro[0]) == pytest.approx(sum(valid_aucs)/len(valid_aucs), abs=1e-12)
    assert float(pooled[0]) == pytest.approx(rank_auc(targets, scores), abs=1e-12)
    assert float(macro[0]) != float(pooled[0])


@pytest.fixture(scope='module')
def rendered(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell('''import socket
def denied(*args, **kwargs):
    raise AssertionError('AP687 forbids network')
socket.socket.connect = socket.socket.connect_ex = denied
socket.create_connection = socket.getaddrinfo = socket.gethostbyname = denied
'''))
    nb.cells.append(nbformat.v4.new_code_cell('''display(JSON({'oracle_folds': [
    {'held_out_source': f['held_out_source'],
     'targets': [r['target'] for r in f['eval_rows']], 'scores': f['scores']}
    for f in report['folds']]}))'''))
    NotebookClient(nb, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code)+1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    stream = '\n'.join(o.get('text', '') for o in outputs)
    folds = [o.data['application/json']['oracle_folds'] for o in outputs
             if 'oracle_folds' in o.get('data', {}).get('application/json', {})]
    assert len(folds) == 1
    nbformat.write(nb, tmp_path_factory.mktemp('AP687') / 'executed.ipynb')
    return htmls, stream, folds[0]


def test_clean_kernel_rendered_contract(rendered):
    assert_contract(*rendered)


def test_saved_html_contract(rendered):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    assert_contract(htmls, '\n'.join(o.get('text', '') for o in outputs), rendered[2])


def replace_cell(html, key, value, column, replacement):
    parser = TableParser()
    parser.feed(html)
    headers = parser.rows[0]
    changed = 0

    def mutate(match):
        nonlocal changed
        row = match.group()
        cells = list(re.finditer(r'<t[dh]\b[^>]*>.*?</t[dh]>', row, re.S))
        if len(cells) != len(headers):
            return row
        text = re.sub(r'<[^>]*>', '', cells[headers.index(key)].group()).strip()
        if text != value:
            return row
        changed += 1
        cell = cells[headers.index(column)]
        return row[:cell.start()] + f'<td>{replacement}</td>' + row[cell.end():]

    result = re.sub(r'<tr\b[^>]*>.*?</tr>', mutate, html, flags=re.S)
    assert changed == 1
    return result


@pytest.mark.parametrize('index,key,value,column,replacement', [
    (0, 'source', 'synthetic-A', 'auc', '0'),
    (0, 'source', 'synthetic-B', 'auc', '0.5'),
    (0, 'source', 'synthetic-A', 'auc_reason', 'failed_fit'),
    (0, 'source', 'synthetic-B', 'fit_completed', 'False'),
    (0, 'source', 'synthetic-A', 'brier_per_eval_row', '0'),
    (0, 'source', 'synthetic-B', 'log_loss_per_eval_row', 'nan'),
    (1, 'unit', 'evaluation rows', 'valid_auc', '2'),
    (1, 'unit', 'evaluation rows', 'total', '4'),
    (1, 'unit', 'evaluation rows', 'coverage_fraction', '0.500000'),
])
def test_cell_mutations_rejected(rendered, index, key, value, column, replacement):
    htmls, stream, folds = rendered
    mutated = list(htmls)
    mutated[index] = replace_cell(mutated[index], key, value, column, replacement)
    with pytest.raises(AssertionError):
        assert_contract(mutated, stream, folds)


def test_source_swap_rejected(rendered):
    htmls, stream, folds = rendered
    swapped = htmls[0].replace('synthetic-A', 'TEMP').replace('synthetic-B', 'synthetic-A').replace('TEMP', 'synthetic-B')
    with pytest.raises(AssertionError):
        assert_contract([swapped, htmls[1]], stream, folds)


@pytest.mark.parametrize('destination,origin', [
    ('Macro valid-fold AUC:', 'Pooled OOF AUC:'),
    ('Pooled OOF AUC:', 'Macro valid-fold AUC:'),
])
def test_estimand_substitution_rejected(rendered, destination, origin):
    htmls, stream, folds = rendered
    value = re.search(re.escape(origin) + r'\s*([0-9.eE+-]+)', stream).group(1)
    mutated, count = re.subn(re.escape(destination) + r'\s*[0-9.eE+-]+',
                             destination + ' ' + value, stream)
    assert count == 1
    with pytest.raises(AssertionError):
        assert_contract(htmls, mutated, folds)


def test_uuid_and_row_order_are_not_contract(rendered):
    htmls, stream, folds = rendered
    changed = re.sub(r'T_[a-zA-Z0-9]+', 'T_ignored_uuid', htmls[0])
    body = re.search(r'<tbody>(.*?)</tbody>', changed, re.S)
    rows = re.findall(r'<tr\b[^>]*>.*?</tr>', body.group(1), re.S)
    changed = changed[:body.start(1)] + ''.join(reversed(rows)) + changed[body.end(1):]
    assert_contract([changed, htmls[1]], stream, folds)
