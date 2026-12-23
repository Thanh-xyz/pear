"""AP673: validate actual fresh-kernel HTML, not just Python variables."""
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_hint_disclosure_offline.ipynb'
COUNTS = dict(zip(('n_total', 'n_hint', 'n_eligible', 'n_unscannable',
                   'n_out_of_scope', 'n_with_candidates', 'n_findings'),
                  (7, 6, 4, 2, 1, 2, 3)))
IDENTITY = ('config', 'id', 'mode', 'payload_hash', 'packet_hash')


class Tables(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tables, self.rows, self.row, self.parts = [], None, None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.rows = []
        elif tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.parts = []

    def handle_data(self, data):
        if self.parts is not None:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.parts is not None:
            self.row.append(''.join(self.parts).strip())
            self.parts = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == 'table':
            headers = self.rows[0][1:]
            self.tables.append((headers, [dict(zip(headers, r[1:])) for r in self.rows[1:]]))
            self.rows = None


def table(html, *columns):
    matches = [rows for headers, rows in Tables(html).tables if set(columns) <= set(headers)]
    assert len(matches) == 1, (columns, len(matches))
    return matches[0]


@pytest.fixture(scope='module')
def rendered(tmp_path_factory):
    base = tmp_path_factory.mktemp('AP673')
    results = {}
    for name, status, mode in [('default', None, None), ('empty', 'unsupported', 'full')]:
        destination = base / name
        notebook = nbformat.read(NOTEBOOK, as_version=4)
        bootstrap = nbformat.v4.new_code_cell(
            'import socket\n'
            'def no_network(*a, **k):\n    raise AssertionError("offline only")\n'
            'socket.socket.connect = no_network\n'
            'socket.create_connection = no_network\n'
            f'REPORT_ROOT = {str(destination)!r}\n'
            f'STATUS_FILTER = {status!r}\nMODE_FILTER = {mode!r}\n')
        notebook.cells.insert(0, bootstrap)
        NotebookClient(notebook, timeout=120, kernel_name='python3',
                       resources={'metadata': {'path': str(ROOT)}}).execute()
        for cell in notebook.cells:
            if cell.cell_type == 'code':
                assert cell.execution_count is not None
                assert not any(o.output_type == 'error' for o in cell.outputs)
        html = '\n'.join(o.get('data', {}).get('text/html', '')
                         for c in notebook.cells if c.cell_type == 'code' for o in c.outputs)
        artifacts = list(destination.rglob('manifest.json'))
        assert len(artifacts) == 1
        output = artifacts[0].parent
        results[name] = dict(html=html, output=output, notebook=notebook)
    return results


def validate_rendered(html, output):
    manifest = json.loads((output / 'manifest.json').read_text())
    triage = json.loads((output / 'triage.json').read_text())
    spans = json.loads((output / 'span_checks.json').read_text())
    coverage = table(html, 'metric', 'count', 'unit', 'denominator')
    assert {r['metric']: int(r['count']) for r in coverage} == COUNTS
    definitions = [
        ('packet items', 'all packet items'), ('hint items', 'n_total'),
        ('scannable hint items', 'n_hint'), ('unknown/unsupported hint items', 'n_hint'),
        ('full items', 'n_total'), ('items with candidates; NOT errors', 'n_eligible'),
        ('candidate spans; NOT errors', 'n_eligible items (multiple spans possible)')]
    assert [(r['unit'], r['denominator']) for r in coverage] == definitions
    import pandas as pd
    assert pd.read_csv(output / 'coverage.csv').to_dict('records') == [
        {**r, 'count': int(r['count'])} for r in coverage]
    for key, count in COUNTS.items():
        assert triage[key] == manifest[key] == count
    shown_manifest = table(html, 'judge_called', 'rubric_scoring_performed')
    assert len(shown_manifest) == 1
    for key in ('judge_called', 'rubric_scoring_performed'):
        assert manifest[key] is False
        assert shown_manifest[0][key] == 'False'
    assert triage['review_status'] == manifest['review_status'] == 'not_reviewed'
    assert shown_manifest[0]['review_status'] == 'not_reviewed'
    for key, count in COUNTS.items():
        assert int(shown_manifest[0][key]) == count
    assert shown_manifest[0]['packet_hash'] == triage['packet_hash'] == manifest['packet_hash']
    # Validate the preview here as well as span_checks: a mutation in the first
    # findings table must not escape the validator used by negative controls.
    preview = [rows for headers, rows in Tables(html).tables
               if 'matched_text' in headers and 'response_slice' not in headers]
    assert len(preview) == 1
    selection = table(html, 'n_selected_items', 'n_selected_spans')
    assert len(selection) == 1
    selected_count = int(selection[0]['n_selected_spans'])
    assert len(preview[0]) == selected_count
    expected_preview = triage['findings'] if selected_count else []
    assert len(preview[0]) == len(expected_preview)
    for shown, finding in zip(preview[0], expected_preview):
        for key, value in finding.items():
            assert shown[key] == str(value), key
    # Reconstruct the trusted fixture through the shared packet API, not the scanner.
    from eval.tutor_review_packet import build_tutor_review_packet
    # Fixture is independently fixed here to check identities and original character offsets.
    fixture = [
        ('001', 'hint', 'Tính 2 + 2?', 'Gợi ý tiếng Việt: 4. Kiểm lại 4!', '4'),
        ('002', 'full', 'Tính 2 + 2?', 'Kết quả là 4.', '4'),
        ('003', 'hint', 'Tính tổng?', 'Hãy cộng từng bước.', ''),
        ('004', 'hint', 'Tính một nửa?', r'Gợi ý: \frac{1}{2}', r'\frac{1}{2}'),
        ('005', 'hint', 'Có 4 quả, làm gì tiếp?', 'Hãy xét dữ kiện 4 quả.', '4'),
        ('006', 'hint', 'Tính một nửa?', 'Kết quả là 0.5.', '1/2'),
        ('007', 'hint', 'Choose a word.', 'yes', 'Yes')]
    packet = build_tutor_review_packet([
        dict(id=i, config='synthetic-v1', mode=m, question=q, response=r, gold_answer=g)
        for i, m, q, r, g in fixture], rubric_version='week05-v1')
    assert packet['packet_hash'] == triage['packet_hash']
    payloads = {(x['payload']['config'], x['payload']['id'], x['payload']['mode'],
                 x['payload_hash'], packet['packet_hash']): x['payload'] for x in packet['items']}
    shown_spans = table(html, 'response_slice', 'utf8_byte_start')
    assert len(shown_spans) == len(spans) == 3
    byte_difference = False
    for shown, span, finding in zip(shown_spans, spans, triage['findings']):
        for key, value in span.items():
            assert shown[key] == str(value), (key, shown[key], value)
        identity = tuple(shown[k] for k in IDENTITY)
        payload = payloads[identity]
        start, end = int(shown['start']), int(shown['end'])
        assert [start, end] == finding['span']
        assert payload['response'][start:end] == shown['matched_text'] == shown['response_slice']
        assert int(shown['utf8_byte_start']) == len(payload['response'][:start].encode('utf-8'))
        byte_difference |= int(shown['utf8_byte_start']) > start
        assert shown['review_status'] == 'not_reviewed'
    assert byte_difference
    limitations = table(html, 'explanation')
    assert [r['id'] for r in limitations] == ['006', '007']
    assert all(r['n_findings'] == '0' and r['status'] == 'scanned' for r in limitations)
    assert '1/2' in limitations[0]['explanation'] and '0.5' in limitations[0]['explanation']
    assert 'Yes' in limitations[1]['explanation'] and 'yes' in limitations[1]['explanation']


def test_default_html_and_json(rendered):
    result = rendered['default']
    validate_rendered(result['html'], result['output'])
    selected = table(result['html'], 'n_selected_items')
    assert selected == [dict(n_selected_items='7', n_packet_items='7', n_selected_spans='3', preview_limit='20')]
    findings = [rows for headers, rows in Tables(result['html']).tables
                if 'matched_text' in headers and 'response_slice' not in headers]
    expected = json.loads((result['output'] / 'triage.json').read_text())['findings']
    assert len(findings) == 1 and len(findings[0]) == len(expected) == 3
    for shown, finding in zip(findings[0], expected):
        for key, value in finding.items():
            assert shown[key] == str(value), key


def test_empty_filter_keeps_packet_denominators(rendered):
    result = rendered['empty']
    validate_rendered(result['html'], result['output'])
    assert table(result['html'], 'n_selected_items') == [
        dict(n_selected_items='0', n_packet_items='7', n_selected_spans='0', preview_limit='20')]
    tables = Tables(result['html']).tables
    assert any('status' in headers and 'explanation' not in headers and rows == [] for headers, rows in tables)
    assert any('matched_text' in headers and 'response_slice' not in headers and rows == [] for headers, rows in tables)


@pytest.mark.parametrize('mutation', ['count', 'span', 'hash'])
def test_corrupted_html_is_rejected(rendered, mutation):
    result = rendered['default']
    html = result['html']
    if mutation == 'count':
        html = html.replace('<td>7</td>', '<td>700</td>', 1)
    elif mutation == 'span':
        triage = json.loads((result['output'] / 'triage.json').read_text())
        original = str(triage['findings'][0]['span'])
        html = html.replace(f'<td>{original}</td>', '<td>[0, 1]</td>', 1)
    else:
        triage = json.loads((result['output'] / 'triage.json').read_text())
        html = html.replace(triage['packet_hash'], 'corrupt-hash')
    assert html != result['html']
    with pytest.raises(AssertionError):
        validate_rendered(html, result['output'])
