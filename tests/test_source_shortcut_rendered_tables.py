"""AP679: reconcile actual displayed HTML, not notebook DataFrame variables."""
from collections import defaultdict
import copy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/source_shortcut_control_offline.ipynb'

# Deliberately no training spies/helper assertions: those belong to AP290.
GUARD = '''
import sys, socket, importlib.abc
def _deny(*args, **kwargs):
    raise AssertionError('AP679: network/model backend forbidden')
class _NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'openai', 'anthropic', 'requests', 'httpx'}:
            _deny()
sys.meta_path.insert(0, _NoModels())
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny)
'''
EXPORT = '''
import json
print('AP679_PAYLOAD=' + json.dumps(dict(
    fixture=cached['fixture'], report=cached['report'],
    paired=cached['paired'].to_dict('records'),
    permuted=cached['permuted_eval'].to_dict('records'),
    state_sha256=hashlib.sha256(pickle.dumps(cached['ablation'])).hexdigest()
), sort_keys=True))
'''


class TableParser(HTMLParser):
    """Keep index TH cells too: provenance is a transposed DataFrame."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def parse(html):
    parser = TableParser()
    parser.feed(html)
    assert parser.rows and len(parser.rows) > 1
    header, *rows = parser.rows
    assert len(set(header)) == len(header)
    assert all(len(row) == len(header) for row in rows), 'truncated HTML table'
    return [dict(zip(header, row)) for row in rows]


def table(htmls, *columns):
    matches = [rows for html in htmls if (rows := parse(html))
               and set(columns) <= rows[0].keys()]
    assert len(matches) == 1, f'expected one displayed table: {columns}'
    return matches[0]


def keyed(rows, *keys):
    result = {tuple(row[k] for k in keys): row for row in rows}
    assert len(result) == len(rows), f'duplicate displayed keys: {keys}'
    return result


def digest(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()


def check_tables(htmls, payload):
    """Independent arithmetic from prediction strings; join by identities."""
    report = payload['report']
    pairs = payload['paired']
    fixture = payload['fixture']
    evaluation = {r['id']: r for r in fixture['eval']}
    permuted = {r['id']: r for r in payload['permuted']}
    assert len(evaluation) == len(permuted) == report['n_eval'] == 8
    assert report['eval_ids_before'] == report['eval_ids_after']
    assert set(evaluation) == set(report['eval_ids_before'])
    pair_keys = keyed(pairs, 'variant', 'id')
    groups = defaultdict(list)
    source_groups = defaultdict(list)
    for row in pairs:
        identity = row['id']
        assert row['target'] == evaluation[identity]['target']
        assert row['source_before'] == evaluation[identity]['source']
        assert row['source_after'] == permuted[identity]['source']
        before = int(row['prediction_before'] == row['target'])
        after = int(row['prediction_after'] == row['target'])
        changed = int(row['prediction_before'] != row['prediction_after'])
        groups[row['variant']].append((before, after, changed))
        source_groups[(row['variant'], row['source_before'], row['source_after'])].append((before, after, changed))
    metrics = keyed(table(htmls, 'accuracy_before', 'delta_accuracy'), 'variant')
    assert set(metrics) == {(name,) for name in groups}
    for name, values in groups.items():
        assert {r['id'] for r in pairs if r['variant'] == name} == set(evaluation)
        row = metrics[(name,)]
        n = len(values)
        before = sum(v[0] for v in values) / n
        after = sum(v[1] for v in values) / n
        assert int(row['n_eval']) == n
        assert float(row['accuracy_before']) == pytest.approx(before)
        assert float(row['accuracy_after']) == pytest.approx(after)
        # HTML rates are fractions, NOT chart percentages/percentage points.
        assert float(row['delta_accuracy']) == pytest.approx(after - before)
        assert int(row['changed_predictions']) == sum(v[2] for v in values)
    sources = keyed(table(htmls, 'change_rate', 'source_before'),
                    'variant', 'source_before', 'source_after')
    assert set(sources) == set(source_groups)
    for key, values in source_groups.items():
        row = sources[key]
        assert int(row['n_eval']) == len(values)
        for column, offset in [('correct_before', 0), ('correct_after', 1), ('changed_predictions', 2)]:
            assert int(row[column]) == sum(v[offset] for v in values)
        assert float(row['change_rate']) == pytest.approx(sum(v[2] for v in values) / len(values))
    membership = keyed(table(htmls, 'eval_id_before', 'source_donor_id'), 'eval_id_before')
    assert set(membership) == {(identity,) for identity in evaluation}
    donors = dict(zip(report['eval_ids_before'], report['source_donor_ids']))
    assert set(donors.values()) == set(evaluation)
    for (identity,), row in membership.items():
        assert row['eval_id_after'] == identity and row['same_id'] == 'True'
        assert row['source_donor_id'] == donors[identity]
        assert evaluation[row['source_donor_id']]['source'] == permuted[identity]['source']
    provenance = {r['']: r['value'] for r in table(htmls, 'value')}
    assert provenance['fixture_sha256'] == report['fixture_sha256'] == digest(fixture)
    assert report['paired_sha256'] == digest(pairs)
    invariants = [{k: v for k, v in r.items() if k != 'source'} for r in fixture['eval']]
    after_invariants = [{k: v for k, v in r.items() if k != 'source'} for r in payload['permuted']]
    for key in ('eval_invariants_sha256', 'permuted_eval_invariants_sha256'):
        assert provenance[key] == report[key] == digest(invariants) == digest(after_invariants)
    assert provenance['fitted_state_unchanged'] == str(report['fitted_state_unchanged']) == 'True'
    for key in ('fitted_state_sha256', 'state_sha256_after_views'):
        assert provenance[key] == report['fitted_state_sha256'] == payload['state_sha256']
    assert int(provenance['seed']) == report['seed'] == 165
    # Pandas pretty-prints tuple string elements without Python repr quotes.
    assert provenance['source_vocabulary'] == '(' + ', '.join(report['source_vocabulary']) + ')'
    selected = [r for r in pairs if r['variant'] == 'embedding_manual_source'
                and r['prediction_before'] != r['prediction_after']]
    counts, = table(htmls, 'selected_pairs', 'all_variant_id_pairs')
    assert int(counts['selected_pairs']) == len(selected) == 8
    assert int(counts['all_variant_id_pairs']) == len(pairs) == 24
    assert int(counts['displayed_pairs']) == min(8, len(selected))
    assert counts['review_status'] == 'not_reviewed'
    sample = keyed(table(htmls, 'id', 'review_status'), 'variant', 'id')
    assert set(sample) == {(r['variant'], r['id']) for r in selected[:8]}
    for key, row in sample.items():
        pair = pair_keys[key]
        for column in ('source_before', 'source_after', 'prediction_before', 'prediction_after'):
            assert row[column] == pair[column]
        assert row['review_status'] == 'not_reviewed'
        assert row['changed'] == str(pair['prediction_before'] != pair['prediction_after'])
        assert int(row['delta_correct']) == int(pair['prediction_after'] == pair['target']) - int(pair['prediction_before'] == pair['target'])


@pytest.fixture(scope='module')
def rendered():
    import nbformat
    from nbclient import NotebookClient

    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(EXPORT))
    nb = NotebookClient(nb, timeout=120, kernel_name='python3',
                        resources={'metadata': {'path': str(ROOT)}}).execute()
    codes = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    payloads = [line.removeprefix('AP679_PAYLOAD=') for o in outputs
                if o.output_type == 'stream' for line in o.text.splitlines()
                if line.startswith('AP679_PAYLOAD=')]
    assert len(htmls) == 8 and len(payloads) == 1
    assert NOTEBOOK.read_bytes() == original, 'must never save executed notebook'
    return htmls, json.loads(payloads[0])


def test_actual_displayed_tables(rendered):
    check_tables(*rendered)


def test_html_row_order_is_not_an_identity(rendered):
    htmls, payload = rendered
    def reverse_rows(match):
        rows = re.findall(r'<tr>.*?</tr>', match[1], flags=re.S)
        return '<tbody>' + ''.join(reversed(rows)) + '</tbody>'
    reordered = [re.sub(r'<tbody>(.*?)</tbody>', reverse_rows, h, flags=re.S) for h in htmls]
    assert reordered != htmls
    check_tables(reordered, payload)


@pytest.mark.parametrize('mutation', ['donor', 'delta_sign', 'selected_denominator',
                                     'invariant_hash', 'sample_prediction', 'by_source_count'])
def test_mutated_html_is_detected(rendered, mutation):
    htmls, payload = rendered
    damaged = copy.copy(htmls)
    changes = {
        'donor': ('source_donor_id', '<td>eval-03</td>', '<td>eval-05</td>'),
        'delta_sign': ('delta_accuracy', '<td>-1.0</td>', '<td>1.0</td>'),
        'selected_denominator': ('selected_pairs', '<td>8</td>', '<td>24</td>'),
        'invariant_hash': ('value', payload['report']['eval_invariants_sha256'], '0' * 64),
        'sample_prediction': ('review_status', '<td>toy_class_0</td>', '<td>toy_class_1</td>'),
        'by_source_count': ('change_rate', '<td>4</td>', '<td>8</td>'),
    }
    column, old, new = changes[mutation]
    matches = [i for i, html in enumerate(htmls) if column in parse(html)[0] and old in html]
    assert len(matches) == 1
    i, = matches
    damaged[i] = damaged[i].replace(old, new, 1)
    assert damaged != htmls
    with pytest.raises(AssertionError):
        check_tables(damaged, payload)
