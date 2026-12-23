"""Check persisted rich outputs and rerun real loader with guarded fake CPU."""
import hashlib
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/phobert_onnx_shape_contract_offline.ipynb'


def saved():
    nb = json.loads(NOTEBOOK.read_text())
    code = [c for c in nb['cells'] if c['cell_type'] == 'code']
    assert all(c['execution_count'] is not None for c in code)
    outputs = [o for c in code for o in c['outputs']]
    assert not any(o['output_type'] == 'error' for o in outputs)
    evidence = [o['data']['application/json'] for o in outputs
                if 'application/json' in o.get('data', {})]
    html = [''.join(o['data']['text/html']) for o in outputs
            if 'text/html' in o.get('data', {})]
    assert len(evidence) == len(html) == 1
    return nb, evidence[0], html[0]


def test_saved_shape_table_and_counters():
    _, output, html = saved()
    records = output['records']
    assert len(records) == 7
    assert [(r['tokenize_calls'], r['run_calls']) for r in records] == [
        (0, 0), (0, 0), (1, 0), (1, 0), (2, 1), (2, 2), (2, 2)]
    assert [r['error_type'] for r in records] == [
        'RuntimeError', 'RuntimeError', 'ValueError', 'ValueError', 'ValueError', '', '']
    assert 'rank 2' in records[0]['error']
    assert 'unsupported shape' in records[1]['error']
    assert 'static dimension 1' in records[2]['error']
    assert all('static dimension 0' in r['error'] for r in records[3:5])
    assert records[4]['feed_shapes_batch_tokens'] == [[2, 2]]
    for r in records[5:]:
        assert r['outcome'] == 'accepted'
        assert r['feed_shapes_batch_tokens'] == [[2, 2], [1, 2]]
        assert r['output_ids'] == ['syn-03', 'syn-01', 'syn-02']
    assert all(r['request_rows'] == 3 and r['review_status'] == 'not_reviewed' for r in records)
    # Read actual rendered table cells, not just source strings or companion JSON.
    from html.parser import HTMLParser
    class Cells(HTMLParser):
        def __init__(self):
            super().__init__()
            self.rows, self.row, self.text = [], [], None
        def handle_starttag(self, tag, attrs):
            if tag == 'tr':
                self.row = []
            if tag == 'td':
                self.text = ''
        def handle_data(self, data):
            if self.text is not None:
                self.text += data
        def handle_endtag(self, tag):
            if tag == 'td':
                self.row.append(self.text.strip())
                self.text = None
            if tag == 'tr' and self.row:
                self.rows.append(self.row)
    parser = Cells()
    parser.feed(html)
    assert len(parser.rows) == 7
    for cells, record in zip(parser.rows, records):
        assert cells[0] == record['case']
        assert cells[2] == record['outcome']
        assert [int(x) for x in cells[5:8]] == [record['tokenize_calls'], record['run_calls'], 3]


def test_clean_cell_replay_matches_saved_output(monkeypatch):
    nb, saved_output, _ = saved()
    monkeypatch.chdir(ROOT)
    namespace = {}
    for cell in nb['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
    assert namespace['records'] == saved_output['records']
    assert namespace['SEED'] == saved_output['seed'] == 703
    digest = hashlib.sha256(json.dumps(namespace['PAYLOAD'], sort_keys=True,
                            ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    assert digest == saved_output['input_sha256']
