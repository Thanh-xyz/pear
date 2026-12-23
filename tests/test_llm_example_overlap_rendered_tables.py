"""AP682: actual kernel HTML and plotted artists, with an independent fixture oracle."""
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/86_llm_example_overlap_offline.ipynb'


class Table(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.rows, self.row, self.parts = [], None, None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('td', 'th'):
            self.parts = []

    def handle_data(self, value):
        if self.parts is not None:
            self.parts.append(value)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.parts is not None:
            self.row.append(''.join(self.parts).strip())
            self.parts = None
        if tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def records(html):
    rows = Table(html).rows
    assert rows, 'missing HTML table'
    columns = rows[0][1:]
    assert len(set(columns)) == len(columns)
    assert all(len(row) == len(columns) + 1 for row in rows[1:])
    return columns, [dict(zip(columns, row[1:])) for row in rows[1:]]


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             separators=(',', ':')).encode()).hexdigest()


def oracle():
    examples = [dict(id=f'00{i}', question=f'Synthetic exercise {i}: $x+{i+1}$', difficulty=d)
                for i, d in enumerate((1, 2, 3, 3, 4, 5))]
    train = [dict(e, split='train', group_id=f'g{i}') for i, e in enumerate(examples)]
    base = dict(records=train, examples=examples,
                evaluation_records=[dict(id='010', question='Synthetic unseen $y-7$', group_id='other')],
                snapshot=dict(snapshot_id='AP260-synthetic-v1', sha256=digest(train)))
    cases = {n: deepcopy(base) for n in ('clean', 'id', 'question', 'group', 'combined',
             'invalid_evaluation', 'invalid_provenance', 'empty_scope', 'unknown_groups')}
    cases['id']['evaluation_records'][0]['id'] = '000'
    cases['question']['evaluation_records'][0]['question'] = train[0]['question']
    cases['group']['evaluation_records'][0]['group_id'] = 'g0'
    cases['combined']['evaluation_records'] = [dict(train[0]), dict(train[0], id='011')]
    cases['invalid_evaluation']['evaluation_records'][0]['id'] = None
    cases['invalid_provenance']['snapshot']['sha256'] = 'bad'
    cases['empty_scope']['evaluation_records'] = []
    for row in cases['unknown_groups']['records'] + cases['unknown_groups']['evaluation_records']:
        row.pop('group_id')
    cases['unknown_groups']['snapshot']['sha256'] = digest(cases['unknown_groups']['records'])
    # Explicit witnesses, not counts inferred from validator reports.
    witnesses = [('id', 'id_overlap', '000'), ('question', 'question_overlap', '010'),
                 ('group', 'group_overlap', '010'), ('combined', 'id_overlap', '000'),
                 ('combined', 'question_overlap', '000'), ('combined', 'group_overlap', '000'),
                 ('combined', 'question_overlap', '011'), ('combined', 'group_overlap', '011')]
    findings = []
    for name, code, eid in witnesses:
        ev = next(r for r in cases[name]['evaluation_records'] if r['id'] == eid)
        findings.append(dict(scenario=name, code=code, example_id='000', evaluation_id=eid,
            example_question_sha256=sha256(train[0]['question'].encode()).hexdigest(),
            evaluation_question_sha256=sha256(ev['question'].encode()).hexdigest(),
            example_question=train[0]['question'], evaluation_question=ev['question'],
            example_group='g0', evaluation_group=ev.get('group_id'), review_status='not_reviewed'))
    findings += [dict(scenario='invalid_evaluation', code='invalid_evaluation_id', evaluation_index='0.0',
                     question_sha256=sha256(base['evaluation_records'][0]['question'].encode()).hexdigest(),
                     example_question=None, evaluation_question=None, example_group=None, evaluation_group=None,
                     review_status='not_reviewed'),
                 dict(scenario='invalid_provenance', code='example_provenance_failed',
                     example_question=None, evaluation_question=None, example_group=None, evaluation_group=None,
                     review_status='not_reviewed')]
    summary = []
    for name, payload in cases.items():
        fs = [f for f in findings if f['scenario'] == name]
        gate = name in ('invalid_evaluation', 'invalid_provenance')
        coverage = None if gate else dict(n_examples_with_group=0 if name == 'unknown_groups' else 6,
                         n_evaluation_with_group=0 if name in ('unknown_groups', 'empty_scope') else len(payload['evaluation_records']))
        summary.append(dict(scenario=name, status='FAIL' if fs else 'PASS', overlap_checked=not gate,
            n_examples=6, n_evaluation_records=len(payload['evaluation_records']), n_findings=len(fs),
            n_known_example_ids=len({f['example_id'] for f in fs if 'example_id' in f}),
            n_known_evaluation_ids=len({f['evaluation_id'] for f in fs if 'evaluation_id' in f}),
            group_coverage=coverage, fixture_sha256=digest(payload), review_status='not_reviewed'))
    return cases, summary, findings


@pytest.fixture(scope='module')
def rendered():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell("""
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd()))
import socket
def no_network(*args, **kwargs):
    raise AssertionError('offline test: network forbidden')
socket.create_connection = socket.getaddrinfo = no_network
import eval.llm_example_overlap as _audit
_real_validator = _audit.validate_example_overlap
_audit_calls = []
def _spy(**kwargs):
    _audit_calls.append(1)
    return _real_validator(**kwargs)
_audit.validate_example_overlap = _spy
"""))
    nb.cells.append(nbformat.v4.new_code_cell("""
from IPython.display import display as _display
_filter_options = [{}, {'record_id': '000'}, {'scenario': 'combined', 'record_id': '011', 'finding_kind': 'question_overlap'}, {'record_id': '0'}, {'finding_kind': ''}, {'scenario': 'clean'}]
_filtered = []
for _opts in _filter_options:
    _f = filter_cached(**_opts)
    _display(_f)
    _filtered.append(len(_f))
_display({'application/json': dict(calls=len(_audit_calls), filtered=_filtered,
    codes=[t.get_text() for t in ax.get_xticklabels()], heights=[p.get_height() for p in ax.patches],
    xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(), title=ax.get_title(), ylim=list(ax.get_ylim()),
    legend=[t.get_text() for t in ax.get_legend().get_texts()],
    fixture_sha256=fixture_sha256, snapshot_digest_verified=[r['snapshot_digest_verified'] for r in cached.values()])}, raw=True)
"""))
    nb = NotebookClient(nb, timeout=120, kernel_name='python3',
                        resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert all(c.execution_count is not None for c in nb.cells if c.cell_type == 'code')
    html = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    meta = next(o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {}))
    return html, meta


def assert_rows(html, expected, columns=None):
    actual_columns, actual = records(html)
    if columns is not None:
        assert actual_columns == columns
    assert len(actual) == len(expected)
    for got, want in zip(actual, expected):
        assert set(want) <= set(got)
        for key in got:
            if key in want:
                assert got[key] == str(want[key]), (key, got[key], want[key])
            else:
                assert got[key] in ('NaN', 'None'), (key, got[key])


def reconcile(html, meta):
    cases, summary, findings = oracle()
    assert len(html) == 11
    assert_rows(html[1], summary, list(summary[0]))
    assert_rows(html[2], findings)
    assert_rows(html[3], [dict(scenario='invalid_provenance', code='missing_or_invalid_snapshot_sha256', review_status='not_reviewed')])
    assert_rows(html[4], findings)
    subsets = [findings, [f for f in findings if f.get('example_id') == '000' or f.get('evaluation_id') == '000'],
               [f for f in findings if f['scenario'] == 'combined' and f.get('evaluation_id') == '011' and f['code'] == 'question_overlap'], [], [], []]
    for table, expected in zip(html[5:], subsets):
        assert_rows(table, expected)
    from collections import Counter
    counts = Counter(f['code'] for f in findings)
    assert meta['codes'] == sorted(counts)
    assert meta['heights'] == [counts[k] for k in sorted(counts)]
    assert sum(meta['heights']) == 10
    assert meta['calls'] == 9 and meta['filtered'] == [10, 8, 1, 0, 0, 0]
    assert meta['xlabel'] == 'Validator finding code (signal type)'
    assert meta['ylabel'] == 'Findings (count)'
    assert meta['legend'] == ['Findings (not unique IDs)']
    assert meta['ylim'][0] == 0
    assert '9 scenarios, 10 findings' in meta['title']
    assert meta['fixture_sha256'] == digest(cases)
    assert meta['snapshot_digest_verified'] == [False] * 9
    markdown = ''.join(''.join(c['source']) for c in json.loads(NOTEBOOK.read_text())['cells'] if c['cell_type'] == 'markdown')
    assert 'not independent dataset samples' in markdown


def test_actual_html_and_bar_data(rendered):
    reconcile(*rendered)


@pytest.mark.parametrize('mutation', ['count', 'id', 'child_in_main', 'bar_count'])
def test_rendered_mutations_are_detected(rendered, mutation):
    html, meta = deepcopy(rendered)
    if mutation == 'count':
        html[1] = html[1].replace('<td>5</td>', '<td>6</td>', 1)
    elif mutation == 'id':
        html[2] = html[2].replace('<td>000</td>', '<td>0</td>', 1)
    elif mutation == 'child_in_main':
        row = '<tr><th>10</th>' + ''.join('<td>missing_or_invalid_snapshot_sha256</td>' for _ in records(html[2])[0]) + '</tr>'
        html[2] = html[2].replace('</tbody>', row + '</tbody>')
    else:
        meta['heights'][0] += 1
    with pytest.raises(AssertionError):
        reconcile(html, meta)
