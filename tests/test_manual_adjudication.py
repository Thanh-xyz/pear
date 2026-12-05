"""Synthetic adversarial checks for opt-in review snapshots; no provider calls."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.make_labels import main
from src.answer_extract import grade
from src.data_adapters import content_hash
from src.labeling import TIERS, LATENCY_SCOPE, build_labels, load_dataset
from src.manual_adjudication import SCHEMA, record_sha256


def jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows))


def fixture_case(tmp_path, *, target=None, later=None):
    data = [dict(id=f'{i:04}', question='1+1', gold='2', answer_type='number',
                 source='synthetic', split='train', group_id=f'g{i}') for i in range(2)]
    dataset = tmp_path / 'version' / 'dataset.jsonl'
    jsonl(dataset, data)
    dataset.with_name('manifest.json').write_text(json.dumps({'version': 'synthetic-v1', 'files': [
        {'path': dataset.name, 'size_bytes': dataset.stat().st_size,
         'sha256': sha256(dataset.read_bytes()).hexdigest()}]}))
    _, identity = load_dataset(dataset)
    contract = {**identity, 'tier_order': list(TIERS), 'tiers': {
        t: dict(model='synthetic-' + t, generation_config_sha256=str(i + 1) * 64)
        for i, t in enumerate(TIERS)}}
    responses = {t: [] for t in TIERS}
    for t in TIERS:
        for item in data:
            text = "Ở dòng 'Đáp án:' chỉ ghi: 2" if t == 'local' and item['id'] == '0000' else 'Đáp án: 2'
            row = {**identity, **contract['tiers'][t], **{k: item[k] for k in
                   ('id', 'source', 'split', 'gold', 'answer_type')}, 'tier': t,
                   'question_content_sha256': content_hash(item), 'text': text,
                   'error': None, 'finish_reason': 'STOP', 'cost_usd': .01,
                   'input_tokens': 10, 'output_tokens': 5, 'thinking_tokens': 0,
                   'latency_s': 1, 'extra': {'latency_scope': LATENCY_SCOPE}}
            if t == 'local' and item['id'] == '0000':
                row.update(target or {})
            row['pred'], row['correct'] = grade(row['text'], item['gold'], item['answer_type'])
            responses[t].append(row)
    if later:
        row = deepcopy(responses['local'][0]); row.update(later)
        row['pred'], row['correct'] = grade(row['text'], row['gold'], row['answer_type'])
        responses['local'].append(row)
    root = tmp_path / 'responses'
    namespace = identity['dataset_version'] + '-' + identity['dataset_sha256'][:12]
    paths = {t: root / namespace / (t + '.jsonl') for t in TIERS}
    for t, path in paths.items():
        jsonl(path, responses[t])
    row = responses['local'][0]
    original = dict(id=row['id'], source=row['source'], split=row['split'],
                    answer_type=row['answer_type'], question_content_sha256=row['question_content_sha256'],
                    response_text_sha256=sha256(row['text'].encode()).hexdigest(),
                    raw_response_file_sha256=sha256(paths['local'].read_bytes()).hexdigest(),
                    source_gold='2', model_final_candidate='2', manual_correct=True,
                    disposition='accepted_correct', evidence='Independently derived 1+1=2 in this synthetic fixture.',
                    reviewer='assistant_session', review_method='synthetic_test_only',
                    human_review=False, independent_reviewer=False)
    source = tmp_path / 'original-review.jsonl'; jsonl(source, [original])
    review = {**original, **identity, **contract['tiers']['local'], 'schema_version': SCHEMA,
              'gold': '2', 'tier': 'local', 'review_id': 'review-1', 'review_status': 'active',
              'response_record': 1, 'response_record_sha256': record_sha256(row),
              'manual_pred': '2', 'automatic_pred': row['pred'], 'automatic_correct': row['correct'],
              'source_review_ledger_path': source.name, 'source_review_record': 1,
              'source_review_record_sha256': record_sha256(original),
              'source_review_ledger_sha256': sha256(source.read_bytes()).hexdigest()}
    ledger = tmp_path / 'reviewed.jsonl'; jsonl(ledger, [review])
    contract_path = tmp_path / 'contract.json'; contract_path.write_text(json.dumps(contract))
    return dict(data=data, identity=identity, contract=contract, responses=responses, paths=paths,
                dataset=dataset, root=root, contract_path=contract_path, source=source,
                review=review, ledger=ledger)


def build(c, **kwargs):
    return build_labels(c['data'], c['identity'], c['responses'], contract=c['contract'],
                        manual_review_path=c['ledger'], response_paths=c['paths'], **kwargs)


def test_opt_in_rescues_unknown_preserves_raw_attribution_and_input(tmp_path):
    c = fixture_case(tmp_path); before = deepcopy(c['responses'])
    raw = build_labels(c['data'], c['identity'], c['responses'], contract=c['contract'])
    assert raw[1]['assigned_rows'] == 1 and 'manual_adjudication' not in raw[1]
    labels, summary, findings = build(c)
    assert summary['assigned_rows'] == 2 and summary['manual_adjudication']['applied_records'] == 1
    row = labels.iloc[0]
    assert row['id'] == '0000' and row['correct_local'] and pd.isna(row['automatic_correct_local'])
    assert pd.isna(row['logged_correct_local']) and row['manual_reviewer_local'] == 'assistant_session'
    assert row['grade_source_local'] == 'manual_adjudication' and not row['manual_human_review_local']
    assert row['manual_review_ledger_sha256_local'] == sha256(c['ledger'].read_bytes()).hexdigest()
    assert row['manual_source_review_ledger_sha256_local'] == sha256(c['source'].read_bytes()).hexdigest()
    assert row['manual_disposition_local'] == 'accepted_correct' and row['manual_evidence_local']
    assert summary['manual_adjudication']['human_review_records'] == 0
    assert findings == raw[2] and c['responses'] == before
    assert 'grade_source_local' not in raw[0].columns


def test_missing_tier_stays_unknown_even_with_manual_correct(tmp_path):
    c = fixture_case(tmp_path); c['responses']['pro'] = []; c['paths']['pro'].unlink()
    labels, summary, _ = build(c)
    assert labels['label'].isna().all() and labels['need_strong'].isna().all()
    assert summary['assigned_rows'] == 0 and summary['unknown_rows'] == 2


@pytest.mark.parametrize('field,value', [
    ('schema_version', 'wrong'), ('dataset_version', 'wrong'), ('dataset_sha256', 'f'*64),
    ('dataset_manifest_sha256', 'f'*64), ('id', 'absent'), ('tier', 'pro'),
    ('model', 'wrong'), ('generation_config_sha256', 'f'*64), ('gold', '3'),
    ('question_content_sha256', 'f'*64), ('raw_response_file_sha256', 'f'*64),
    ('response_record_sha256', 'f'*64), ('response_text_sha256', 'f'*64),
    ('response_record', 100), ('response_record', True), ('review_status', 'not_reviewed'),
    ('reviewer', ''), ('evidence', ''), ('human_review', True), ('independent_reviewer', True),
    ('human_review', 0), ('manual_correct', 1), ('manual_correct', False),
    ('automatic_correct', False), ('automatic_pred', '2'), ('disposition', 'accepted_incorrect'),
    ('source_review_ledger_sha256', 'f'*64), ('source_review_record_sha256', 'f'*64),
    ('source_review_record', 2), ('source_review_ledger_path', 'absent.jsonl')])
def test_snapshot_tampering_fails_closed(tmp_path, field, value):
    c = fixture_case(tmp_path); c['review'][field] = value; jsonl(c['ledger'], [c['review']])
    with pytest.raises(ValueError): build(c)


@pytest.mark.parametrize('duplicate_id', [True, False])
def test_duplicate_id_or_target_is_rejected_including_revocation(tmp_path, duplicate_id):
    c = fixture_case(tmp_path); other = deepcopy(c['review']); other['review_status'] = 'revoked'
    if not duplicate_id: other['review_id'] = 'review-2'
    jsonl(c['ledger'], [c['review'], other])
    with pytest.raises(ValueError, match='duplicate'): build(c)


def test_revoked_review_is_not_applied(tmp_path):
    c = fixture_case(tmp_path); c['review']['review_status'] = 'revoked'; jsonl(c['ledger'], [c['review']])
    labels, summary, _ = build(c)
    assert pd.isna(labels.loc[0, 'label'])
    assert summary['manual_adjudication']['revoked_review_records'] == 1
    assert summary['manual_adjudication']['applied_records'] == 0


@pytest.mark.parametrize('change', [{'error': 'quota'}, {'finish_reason': 'MAX_TOKENS'},
                                    {'finish_reason': None}, {'text': ''}])
def test_manual_cannot_rescue_error_truncation_or_missing_text(tmp_path, change):
    c = fixture_case(tmp_path, target=change)
    with pytest.raises(ValueError, match='cannot be adjudicated'): build(c)


def test_scope_excludes_review_target(tmp_path):
    c = fixture_case(tmp_path)
    with pytest.raises(ValueError, match='scope'): build(c, scope_ids=['0001'])


@pytest.mark.parametrize('which', ['local', 'source'])
def test_file_whitespace_drift_is_not_silently_accepted(tmp_path, which):
    c = fixture_case(tmp_path); p = c['paths']['local'] if which == 'local' else c['source']
    p.write_text(p.read_text() + '\n')
    with pytest.raises(ValueError, match='hash drift'): build(c)


def test_response_paths_must_match_supplied_records(tmp_path):
    c = fixture_case(tmp_path); c['responses']['local'][0]['cost_usd'] = 99
    with pytest.raises(ValueError, match='supplied records'): build(c)


def test_actual_files_are_required_for_manual_review(tmp_path):
    c = fixture_case(tmp_path); c['paths']['local'].unlink()
    with pytest.raises(ValueError, match='missing'): build(c)


@pytest.mark.parametrize('mode', ['missing', 'empty', 'malformed'])
def test_missing_or_broken_ledger_is_an_error(tmp_path, mode):
    c = fixture_case(tmp_path)
    if mode == 'missing': c['ledger'].unlink()
    else: c['ledger'].write_text('' if mode == 'empty' else '{')
    with pytest.raises(ValueError): build(c)


def test_latest_valid_supersedes_manual_but_error_does_not(tmp_path):
    c = fixture_case(tmp_path, later={'text': 'Đáp án: 3'})
    labels, summary, _ = build(c)
    assert labels.loc[0, 'grade_source_local'] == 'automatic' and labels.loc[0, 'label'] == 1
    assert summary['manual_adjudication']['applied_records'] == 1
    assert summary['manual_adjudication']['scope_selected_manual_ids']['local'] == 0
    c = fixture_case(tmp_path / 'error', later={'error': 'quota'})
    labels, _, _ = build(c)
    assert labels.loc[0, 'grade_source_local'] == 'manual_adjudication' and labels.loc[0, 'label'] == 0


def test_manual_does_not_fill_missing_telemetry_or_make_it_free(tmp_path):
    c = fixture_case(tmp_path, target={'extra': {'usage_missing': True}})
    labels, _, _ = build(c)
    assert labels.loc[0, 'correct_local']
    for key in ('cost_usd', 'input_tokens', 'latency_s'):
        assert pd.isna(labels.loc[0, key + '_local'])


def test_cli_explicit_overlay_exports_a_new_view_and_refuses_overwrite(tmp_path, capsys):
    c = fixture_case(tmp_path); output = tmp_path / 'view.jsonl'; summary = tmp_path / 'summary.json'
    args = ['--data', str(c['dataset']), '--responses-dir', str(c['root']), '--contract', str(c['contract_path']),
            '--manual-review-ledger', str(c['ledger']), '--output', str(output), '--summary-output', str(summary)]
    assert main(args) == 0
    result = json.loads(summary.read_text())['summary']
    assert result['manual_adjudication']['ledger_sha256'] == sha256(c['ledger'].read_bytes()).hexdigest()
    assert result['assigned_rows'] == 2
    assert json.loads(output.read_text().splitlines()[0])['grade_source_local'] == 'manual_adjudication'
    with pytest.raises(ValueError, match='overwrite'): main(args)


def test_cli_check_only_with_missing_tier_keeps_unknown(tmp_path, capsys):
    c = fixture_case(tmp_path); c['paths']['pro'].unlink()
    args = ['--data', str(c['dataset']), '--responses-dir', str(c['root']), '--contract', str(c['contract_path']),
            '--manual-review-ledger', str(c['ledger']), '--check-only']
    assert main(args) == 2
    result = json.loads(capsys.readouterr().out)
    assert result['assigned_rows'] == 0 and result['unknown_rows'] == 2
    assert not (tmp_path / 'labels.jsonl').exists()
