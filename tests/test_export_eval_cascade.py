import json
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.collect_cascade import collect_one
from scripts.export_eval_cascade import main
from src.collection_ledger import Ledger, initialize
from src.labeling import TIERS


def _make_cascade_fixture(tmp_path: Path):
    dataset = tmp_path / 'dataset.jsonl'
    dataset.write_text(
        '{"id":"001","split":"val"}\n'
        '{"id":"002","split":"test"}\n'
        '{"id":"003","split":"test"}\n',
        encoding='utf-8',
    )
    dataset_sha = sha256(dataset.read_bytes()).hexdigest()

    job_dir = tmp_path / 'cascade-job'
    registry = tmp_path / 'cascade-registry.json'
    plan = dict(
        job_key='offline-cascade-test',
        dataset_path=str(dataset),
        dataset_sha256=dataset_sha,
        ordered_ids=['001', '002', '003'],
        collection_mode='cascade',
        input_pins=[],
        runtime_pins=[],
        policy=dict(
            max_http=20,
            max_generation_attempts=10,
            max_aux_http=1,
            max_output_tokens=500,
            max_modeled_cost_usd=1,
        ),
    )
    slots = [
        dict(id=ident, tier=tier, slot_key=f'{ident}/{tier}')
        for ident in ('001', '002', '003')
        for tier in TIERS
    ]
    initialize(job_dir, plan, slots, registry_path=registry)

    def generate(ledger, attempt, identifier, tier):
        ledger.http_result(ledger.reserve_http(attempt, 'generation', 25, 0.015), 200)
        return dict(id=identifier, tier=tier, text='synthetic')

    def grade(row):
        if row['id'] == '001':
            return row['tier'] == 'local'  # assigned=0, skips flash & pro
        if row['id'] == '002':
            return row['tier'] == 'flash'  # assigned=1, skips pro
        if row['id'] == '003':
            return None if row['tier'] == 'local' else False  # unknown_review
        return False

    with Ledger(job_dir, registry) as ledger:
        for ident in ('001', '002', '003'):
            collect_one(ledger, ident, 'chunk-1', generate, grade)

    return job_dir, registry


def test_export_and_eval_writes_outputs_and_summary(tmp_path, capsys):
    job_dir, registry = _make_cascade_fixture(tmp_path)
    out_dir = tmp_path / 'out'

    rc = main([
        '--job-dir', str(job_dir),
        '--registry', str(registry),
        '--out-dir', str(out_dir),
    ])
    assert rc == 0

    out_jsonl = out_dir / 'labels-cascade.jsonl'
    out_sha = out_dir / 'labels-cascade.jsonl.sha256'
    out_json = out_dir / 'eval-cascade.json'
    out_md = out_dir / 'eval-cascade.md'
    for path in (out_jsonl, out_sha, out_json, out_md):
        assert path.exists(), f'Missing output {path}'

    digest = sha256(out_jsonl.read_bytes()).hexdigest()
    assert out_sha.read_text(encoding='utf-8').strip() == f'{digest}  labels-cascade.jsonl'

    report = json.loads(out_json.read_text(encoding='utf-8'))
    assert report['protocol'] == 'cascade'
    assert report['assigned'] == 2
    assert report['assigned_by_split'] == {'val': 1, 'test': 1}
    assert report['accuracy'] == 1.0
    assert report['accuracy_reason'] is None
    assert report['unknown_review'] == 1
    assert report['incomplete'] == 0
    assert report['skipped_by_id'] == {'001': ['flash', 'pro'], '002': ['pro']}
    assert report['http'] == 4
    assert report['modeled_cost_reserved_usd'] == pytest.approx(0.06)
    assert report['export_sha256'] == digest

    stdout = capsys.readouterr().out
    assert 'val = 1' in stdout and 'test = 1' in stdout
    assert '100.00%' in stdout
    assert 'Skipped_cascade (tiers): 3' in stdout
    assert 'Unknown_review: 1' in stdout
    assert 'HTTP total: 4' in stdout
    assert '$0.060000' in stdout
    assert digest in stdout
    assert out_md.read_text(encoding='utf-8').strip() in stdout


def test_dry_run_writes_nothing(tmp_path, capsys):
    job_dir, registry = _make_cascade_fixture(tmp_path)
    out_dir = tmp_path / 'dry-out'
    ledger_before = sha256((job_dir / 'ledger.sqlite').read_bytes()).hexdigest()

    rc = main([
        '--job-dir', str(job_dir),
        '--registry', str(registry),
        '--out-dir', str(out_dir),
        '--dry-run',
    ])
    assert rc == 0
    assert not out_dir.exists()
    assert not (job_dir / 'exports').exists()
    ledger_after = sha256((job_dir / 'ledger.sqlite').read_bytes()).hexdigest()
    assert ledger_before == ledger_after

    stdout = capsys.readouterr().out
    assert '[dry-run]' in stdout
    assert 'export_cascade' in stdout


def test_locked_ledger_returns_clear_error(tmp_path, capsys):
    job_dir, registry = _make_cascade_fixture(tmp_path)
    out_dir = tmp_path / 'locked-out'

    with Ledger(job_dir, registry):
        rc = main([
            '--job-dir', str(job_dir),
            '--registry', str(registry),
            '--out-dir', str(out_dir),
        ])

    assert rc == 2
    assert not out_dir.exists()
    stderr = capsys.readouterr().err
    assert 'LedgerBlocked' in stderr
    assert 'collection_locked' in stderr
    assert 'driver' in stderr.lower()


def test_reuses_collect_and_eval_functions(tmp_path):
    job_dir, registry = _make_cascade_fixture(tmp_path)
    with patch('scripts.export_eval_cascade.export_cascade',
               wraps=__import__('scripts.collect_cascade', fromlist=['export_cascade']).export_cascade) as mock_exp, \
         patch('scripts.export_eval_cascade.summarize',
               wraps=__import__('scripts.eval_cascade', fromlist=['summarize']).summarize) as mock_sum, \
         patch('scripts.export_eval_cascade.markdown',
               wraps=__import__('scripts.eval_cascade', fromlist=['markdown']).markdown) as mock_md:
        rc = main(['--job-dir', str(job_dir), '--registry', str(registry)])
        assert rc == 0
        mock_exp.assert_called_once_with(job_dir, registry)
        mock_sum.assert_called_once()
        mock_md.assert_called_once()
