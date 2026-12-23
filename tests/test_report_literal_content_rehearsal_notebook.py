"""Check actual rendered HTML, parsed text and saved notebook table output."""
import json
from pathlib import Path
import runpy
import socket

import pytest


ROOT = Path(__file__).resolve().parents[1]
VIEW = runpy.run_path(str(ROOT / 'notebooks/report_literal_content_rehearsal_view.py'))
Document = runpy.run_path(str(ROOT / 'tests/test_offline_report_table_fidelity.py'))['Document']


def display_values(frame):
    # pandas renders control newlines visibly as \\n in its HTML table cells.
    # Renderer textContent above is checked exactly, without normalization.
    return [str(value).replace('\n', r'\n')
            for row in frame.itertuples(index=False, name=None) for value in row]


def test_rehearsal_real_renderer_and_text_content(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail('unexpected network attempt')
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    frame, summary, meta, documents = VIEW['rehearse']()
    assert len(frame) == 66 == len(documents) == summary['cases'].sum()
    assert meta['fixture_sha256'] == VIEW['fixture_hash']()
    assert set(frame.review_status) == {'not_reviewed'}
    for row, html in zip(frame.to_dict('records'), documents):
        tree = VIEW['SafetyTree'](html)
        tree.assert_inert()
        assert ''.join(tree.main_text) == row['dom_text_observed']
        assert row['payload_original'] in row['dom_text_observed']
    # Inspect the rich display itself, not just escaped strings in source.
    displayed = Document(VIEW['safe_table'](frame))
    assert len(displayed.cells) == (66 + 1) * len(frame.columns)
    assert not any(tag in ('script', 'img', 'iframe', 'object', 'embed')
                   for tag, _ in displayed.tags)
    assert not any(key.startswith('on') for _, attrs in displayed.tags for key in attrs)
    assert displayed.cells[len(frame.columns):] == display_values(frame)


def test_saved_run_all_actual_output_tables():
    path = ROOT / 'notebooks/report_literal_content_rehearsal_offline.ipynb'
    notebook = json.loads(path.read_text(encoding='utf-8'))
    code = [cell for cell in notebook['cells'] if cell['cell_type'] == 'code']
    assert all(cell['execution_count'] is not None for cell in code)
    outputs = [output for cell in code for output in cell.get('outputs', [])]
    assert not any(output['output_type'] == 'error' for output in outputs)
    html_outputs = [''.join(output.get('data', {}).get('text/html', [])) for output in outputs
                    if 'text/html' in output.get('data', {})]
    assert len(html_outputs) == 2
    frame, summary, metadata, _ = VIEW['rehearse']()
    for actual, expected in zip(html_outputs, (summary, frame)):
        parsed = Document(actual)
        assert parsed.cells == list(expected.columns) + display_values(expected)
        tree = VIEW['SafetyTree'](actual)
        tree.assert_inert()
    text = '\n'.join(''.join(output.get('text', [])) for output in outputs)
    assert metadata['fixture_sha256'] in text
    assert metadata['renderer_sha256'] in text
    assert '66/66' in text
