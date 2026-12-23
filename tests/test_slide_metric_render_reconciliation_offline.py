"""CSV/manifest can pass while a rendered metric is in the wrong DOM cell."""

import builtins
from hashlib import sha256
import json
from pathlib import Path
import socket
import urllib.request

import pytest

from examples.slide_metric_render_reconciliation_offline import (
    DOM, run_harness, write_fixture,
)
from scripts.render_offline_slides import render_outline


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Network/model loading forbidden')

    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(urllib.request, 'urlopen', forbidden)
    original = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name.split('.')[0] in {'torch', 'transformers', 'sentence_transformers',
                                  'huggingface_hub', 'onnxruntime', 'openai'}:
            forbidden()
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', guarded)


@pytest.fixture
def sample(tmp_path):
    targets = write_fixture(tmp_path)
    outline = (tmp_path / 'outline.md').read_text(encoding='utf-8')
    return tmp_path, targets, outline


def test_end_to_end_synthetic_and_unresolved(sample):
    root, targets, _ = sample
    before = {p.name: sha256(p.read_bytes()).hexdigest() for p in root.iterdir()}
    result = run_harness(root, targets)
    assert result['status'] == result['provenance']['status'] == 'WARN'
    assert [c['status'] for c in result['checks']] == ['PASS'] * 3
    assert all(c['candidate_count'] == 1 for c in result['checks'])
    assert [c['observed_display'] for c in result['checks']] == ['0.92', '12.35', '0.0012']
    assert [c['observed_unit'] for c in result['checks']] == ['fraction', 'ms', 'USD/request']
    assert len(result['provenance']['uncovered_slide_ids']) == 13
    placeholders = [u['token'] for u in result['unresolved'] if u['reason'] == 'placeholder']
    assert placeholders == ['[PENDING_TEST_RESULT]', '[PENDING_VAL_RESULT]']
    assert result['official_verification'] == 'not_performed'
    assert result['scope'] == 'value_binding_only_not_data_quality'
    assert result['evidence_kind'] == 'synthetic'
    assert all(c['evidence_kind'] == 'synthetic' for c in result['provenance']['checks'])
    assert before == {p.name: sha256(p.read_bytes()).hexdigest() for p in root.iterdir()}


@pytest.mark.parametrize('fault,reason', [
    ('value', 'rendered_value_mismatch'),
    ('unit', 'rendered_unit_mismatch'),
    ('slide', 'missing_or_ambiguous_metric_cell'),
    ('notes_only', 'missing_or_ambiguous_metric_cell'),
    ('caption_only', 'missing_or_ambiguous_metric_cell'),
    ('other_cell', 'rendered_value_mismatch'),
    ('duplicate', 'missing_or_ambiguous_metric_cell'),
    ('duplicate_wrong', 'missing_or_ambiguous_metric_cell'),
])
def test_valid_csv_does_not_excuse_wrong_html(sample, fault, reason):
    root, targets, outline = sample
    html = render_outline(outline)
    row = ('<tr><td>accuracy</td><td>train-fixture n=8 toy-accuracy</td>'
           '<td>0.92</td><td>fraction</td></tr>')
    assert html.count(row) == 1
    if fault == 'value':
        html = html.replace(row, row.replace('0.92', '9.92'))
    elif fault == 'unit':
        html = html.replace(row, row.replace('fraction', '%'))
    elif fault == 'slide':
        html = html.replace('id="slide-1"', 'id="temporary"').replace(
            'id="slide-4"', 'id="slide-1"').replace('id="temporary"', 'id="slide-4"')
    elif fault == 'notes_only':
        # Notes already contain the exact value and unit; put the entire row there too.
        html = html.replace(row, '').replace('Decoys:', '<table>' + row + '</table>Decoys:', 1)
    elif fault == 'caption_only':
        html = html.replace(row, '').replace('Synthetic caption,',
                                              '<table>' + row + '</table>Synthetic caption,', 1)
    elif fault == 'other_cell':
        html = html.replace(row, row.replace('0.92', '9.92') +
                            '<tr><td>unrelated</td><td>elsewhere</td>'
                            '<td>0.92</td><td>fraction</td></tr>')
    else:
        html = html.replace(row, row + (row if fault == 'duplicate' else
                                       row.replace('0.92', '9.92')))
    result = run_harness(root, targets, rendered_html=html)
    assert all(c['status'] == 'PASS' for c in result['provenance']['checks'])
    assert result['status'] == 'FAIL'
    assert result['checks'][0]['reason'] == reason
    assert result['official_verification'] == 'not_performed'


def test_unbound_claim_is_warn_not_silent_pass(sample):
    root, targets, _ = sample
    del targets['synthetic-accuracy']
    result = run_harness(root, targets)
    assert result['status'] == 'WARN'
    assert result['checks'][0]['status'] == 'WARN'
    assert any(u.get('reason') == 'unbound_claim' for u in result['unresolved'])


def test_invalid_csv_still_fails_before_dom_match(sample):
    root, targets, _ = sample
    csv = root / 'synthetic.csv'
    csv.write_text(csv.read_text().replace('0.925', '0.123'), encoding='utf-8')
    result = run_harness(root, targets)
    assert result['status'] == 'FAIL'
    assert result['checks'][0]['reason'] == 'invalid_provenance'


def test_official_evidence_is_not_promoted(sample):
    root, targets, _ = sample
    csv = root / 'synthetic.csv'
    csv.write_text(csv.read_text().replace('synthetic', 'official'), encoding='utf-8')
    manifest = root / 'manifest.json'
    data = json.loads(manifest.read_text())
    for claim in data['claims']:
        claim['evidence_kind'] = 'official'
    manifest.write_text(json.dumps(data), encoding='utf-8')
    result = run_harness(root, targets)
    assert all(c['status'] == 'PASS' for c in result['provenance']['checks'])
    assert result['status'] == 'FAIL'
    assert all(c['reason'] == 'synthetic_only_harness' for c in result['checks'])


def test_rendered_document_has_real_tables_and_16_slides(sample):
    _, _, outline = sample
    dom = DOM(render_outline(outline)).root
    assert len(list(dom.descendants('section', 'slide'))) == 16
    assert len(list(dom.descendants('table'))) == 3


def test_fixture_refuses_overwrite(sample):
    root, _, _ = sample
    before = (root / 'synthetic.csv').read_bytes()
    with pytest.raises(FileExistsError):
        write_fixture(root)
    assert (root / 'synthetic.csv').read_bytes() == before
