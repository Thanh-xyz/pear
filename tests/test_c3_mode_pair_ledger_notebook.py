"""Actual HTML ledger parity, clean kernel, and presentation negative controls."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import math

import nbformat
from nbclient import NotebookClient
import pytest

from examples import c3_mode_pair_offline as helper

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/c3_mode_pair_ledger_offline.ipynb'
GUARD = """
import socket
def _deny(*args, **kwargs):
    raise AssertionError('independent AP691 network block')
socket.socket.connect = _deny
socket.socket.connect_ex = _deny
socket.create_connection = _deny
socket.getaddrinfo = _deny
"""


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = {}
        self.current = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.current = dict(attrs)['id']
            self.tables[self.current] = []
        elif tag == 'tr' and self.current:
            self.tables[self.current].append([])
        elif tag in ('th', 'td') and self.current:
            self.cell = ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.tables[self.current][-1].append(self.cell)
            self.cell = None
        elif tag == 'table':
            self.current = None


def rendered_tables(nb):
    parser = Tables()
    for cell in nb.cells:
        for out in cell.get('outputs', []):
            assert out.output_type != 'error'
            if 'text/html' in out.get('data', {}):
                parser.feed(out.data['text/html'])
    return {key: [dict(zip(rows[0], row)) for row in rows[1:]]
            for key, rows in parser.tables.items()}


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell("""
with offline_guard():
    from src.chains import chain
    for attempt in (
        lambda: socket.create_connection(('offline.invalid', 80)),
        lambda: socket.getaddrinfo('offline.invalid', 80),
        lambda: chain._default_client_factory('pro'),
    ):
        try:
            attempt()
        except AssertionError as exc:
            assert 'AP691 forbids' in str(exc)
        else:
            raise AssertionError('offline guard did not block')
    with socket.socket() as sock:
        for attempt in (lambda: sock.connect(('127.0.0.1', 80)),
                        lambda: sock.connect_ex(('127.0.0.1', 80))):
            try:
                attempt()
            except AssertionError as exc:
                assert 'AP691 forbids' in str(exc)
            else:
                raise AssertionError('offline guard did not block')
"""))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def number(actual, expected):
    if expected is None:
        assert actual == 'unknown'
    else:
        assert actual != 'unknown'
        assert math.isclose(float(actual), expected, rel_tol=1e-8, abs_tol=1e-10)


def check_tables(tables, payload):
    assert set(tables) == {'trace-parity', 'stage-accounting', 'rewrite-overhead', 'safe-outcomes'}
    stages = tables['stage-accounting']
    assert len(stages) == 24
    expected_rows = []
    # Independent accounting from transport ledger, not notebook/harness totals.
    for run in payload['runs']:
        for stage in ('pre_tutor', 'tutor', 'total'):
            entries = [e for e in run['ledger'] if stage == 'total' or
                       (e['step'] == 'tutor') == (stage == 'tutor')]
            expected = dict(question_id=run['question_id'], mode=run['mode'], stage=stage,
                            calls=len(entries))
            for metric in helper.METRICS:
                values = [e['response'].get(metric) for e in entries]
                expected[metric] = None if None in values else sum(values)
                expected[metric + '_unknown_calls'] = values.count(None)
            expected_rows.append(expected)
    for actual, expected in zip(stages, expected_rows):
        assert set(actual) == set(expected)
        for key, value in expected.items():
            if key in ('question_id', 'mode', 'stage'):
                assert actual[key] == value
            else:
                number(actual[key], value)
    assert len(tables['trace-parity']) == 4
    for actual, pair in zip(tables['trace-parity'], payload['pairs']):
        assert actual['question_id'] == pair['question_id']
        assert actual['pre_tutor_equal'] == 'True'
        for mode in helper.MODES:
            run = next(r for r in payload['runs'] if r['question_id'] == pair['question_id'] and r['mode'] == mode)
            traces = [t for t in run['result']['traces'] if t['step'] != 'tutor']
            assert actual[mode + '_pre_tutor_sha256'] == helper.fixture_hash(traces) == pair['pre_tutor_sha256']
        assert actual['review_status'] == 'not_reviewed'
    assert len(tables['rewrite-overhead']) == 12
    for actual in tables['rewrite-overhead']:
        assert actual['contrast'] == 'full - hint'
        selected = {r['mode']: r for r in expected_rows if r['question_id'] == actual['question_id'] and r['stage'] == actual['stage']}
        assert len(selected) == 2
        for metric in ('calls',) + helper.METRICS:
            a, b = selected['full'][metric], selected['hint'][metric]
            number(actual[metric], None if a is None or b is None else a - b)
    assert len(tables['safe-outcomes']) == 8
    for actual, run in zip(tables['safe-outcomes'], payload['runs']):
        assert set(actual) == {'question_id', 'mode', 'verify_passed', 'tutor_calls', 'success', 'final_text', 'review_status'}
        assert actual['question_id'] == run['question_id'] and actual['mode'] == run['mode']
        assert actual['verify_passed'] == str(run['result']['verify_passed'])
        assert actual['success'] == str(run['success'])
        number(actual['tutor_calls'], sum(e['step'] == 'tutor' for e in run['ledger']))
        assert actual['final_text'] == (run['final_text'] or 'unknown')
        assert actual['review_status'] == 'not_reviewed'


def test_clean_kernel_and_saved_html(executed):
    payload = helper.run_example()
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
        check_tables(rendered_tables(nb), payload)
        provenance = [o.data['application/json'] for c in code for o in c.outputs
                      if 'application/json' in o.get('data', {})][0]
        assert provenance['fixture_sha256'] == payload['fixture_sha256']
        assert provenance['synthetic_only'] and provenance['review_status'] == 'not_reviewed'
        import hashlib
        for path, digest in provenance['source_sha256'].items():
            assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
        html = str(rendered_tables(nb))
        for run in payload['runs']:
            if run['diagnostic_text']:
                assert run['diagnostic_text'] not in html


@pytest.mark.parametrize('mutation', ['cost', 'mode', 'unknown', 'hash', 'overhead', 'diagnostic'])
def test_rendered_mutations_rejected(executed, mutation):
    tables = deepcopy(rendered_tables(executed))
    if mutation == 'cost':
        tables['stage-accounting'][0]['cost_usd'] = '99'
    elif mutation == 'mode':
        tables['stage-accounting'][0]['mode'] = 'full'
    elif mutation == 'unknown':
        row = next(r for r in tables['stage-accounting'] if r['cost_usd'] == 'unknown')
        row['cost_usd'] = '0'
    elif mutation == 'hash':
        tables['trace-parity'][0]['full_pre_tutor_sha256'] = '0' * 64
    elif mutation == 'overhead':
        tables['rewrite-overhead'][1]['cost_usd'] = '0'
    else:
        row = next(r for r in tables['safe-outcomes'] if r['success'] == 'False')
        row['final_text'] = 'diagnostic must not be an answer'
    with pytest.raises(AssertionError):
        check_tables(tables, helper.run_example())
