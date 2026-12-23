"""Offline tests for scripts/local_only_pass.py (no Ollama, no network)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from scripts import local_only_pass as lop


def make_job(tmp_path: Path, ids, local_status='pending'):
    job = tmp_path / 'job'
    job.mkdir()
    ledger = job / 'ledger.sqlite'
    con = sqlite3.connect(ledger)
    con.execute("CREATE TABLE slots (slot_key TEXT PRIMARY KEY, position INTEGER UNIQUE NOT NULL, "
                "payload TEXT NOT NULL, status TEXT NOT NULL, reason TEXT)")
    position = 0
    for identifier in ids:
        for tier in ('local', 'flash', 'pro'):
            position += 1
            status = local_status if tier == 'local' else 'pending'
            con.execute("INSERT INTO slots VALUES (?,?,?,?,NULL)",
                        (f'{identifier}/{tier}', position, '{}', status))
    con.commit()
    con.close()
    return ledger


def test_pending_ids_returns_local_pending_in_plan_order(tmp_path):
    ledger = make_job(tmp_path, ['a', 'b', 'c'])
    assert lop.pending_ids(ledger, set()) == ['a', 'b', 'c']
    assert lop.pending_ids(ledger, {'b'}) == ['a', 'c']


def test_pending_ids_skips_already_complete(tmp_path):
    ledger = make_job(tmp_path, ['a', 'b'], local_status='complete')
    assert lop.pending_ids(ledger, set()) == []


def test_pending_ids_keeps_unknown_review(tmp_path):
    ledger = make_job(tmp_path, ['a'], local_status='unknown_review')
    assert lop.pending_ids(ledger, set()) == ['a']


def test_read_done_ignores_torn_final_line(tmp_path):
    out = tmp_path / 'labels.jsonl'
    out.write_text('{"id": "a"}\n{"id": "b"}\n{"id": "c"', encoding='utf-8')
    assert lop.read_done(out) == {'a', 'b'}


def test_read_done_missing_file(tmp_path):
    assert lop.read_done(tmp_path / 'nope.jsonl') == set()


def test_single_instance_blocks_second_writer(tmp_path):
    lock = tmp_path / 'x.lock'
    handle = lop.single_instance(lock)
    try:
        with pytest.raises(SystemExit, match='another local-only pass holds'):
            lop.single_instance(lock)
    finally:
        handle.close()


@pytest.mark.parametrize('finish,text,expected', [
    ('stop', 'Đáp án: 7', 'complete'),
    ('length', 'Đáp án: 7', 'unknown_finish_reason'),
    ('stop', '   ', 'unknown_empty_output'),
    ('stop', None, 'unknown_empty_output'),
])
def test_score_status_paths(finish, text, expected):
    item = {'gold': '7', 'answer_type': 'number'}
    _, status = lop.score(item, {'finish_reason': finish, 'text': text})
    assert status == expected


def test_score_marks_unknown_grade_without_faking_false(monkeypatch):
    monkeypatch.setattr(lop, 'grade_detailed', lambda *a, **k: {'pred': None, 'correct': None})
    _, status = lop.score({'gold': '1/3', 'answer_type': 'expr'},
                          {'finish_reason': 'stop', 'text': 'Đáp án: \\frac{1}{3}'})
    assert status == 'unknown_grade'


def test_main_blocks_non_cascade_job(tmp_path):
    job = tmp_path / 'job'
    job.mkdir()
    (job / 'plan.json').write_text(json.dumps({'collection_mode': 'full'}))
    with pytest.raises(SystemExit, match='not a cascade job'):
        lop.main(['--job-dir', str(job), '--out', str(tmp_path / 'o.jsonl'), '--dry-run'])
