"""Offline crash boundaries. Only synthetic jobs and registries under tmp_path."""
from hashlib import sha256
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

import src.collection_ledger as durable


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.setenv('PYTHON_DOTENV_DISABLED', '1')
    import src.resumable_collection as collection
    return collection


@pytest.fixture
def job(tmp_path, monkeypatch):
    root = tmp_path / 'job'
    registry = tmp_path / 'registry.json'
    manifest = tmp_path / 'base.json'
    manifest.write_text('{"sources": []}')
    slots = [dict(slot_key=str(i), id=str(i), tier='local' if i < 4 else 'flash')
             for i in range(5)]
    plan = dict(job_key='offline', dataset_sha256='synthetic', input_pins=[], runtime_pins=[],
                base_manifest_path=str(manifest), dataset_path=str(tmp_path / 'dataset'), contract={},
                policy=dict(max_http=10, max_generation_attempts=5, max_output_tokens=500,
                            max_aux_http=1, max_modeled_cost_usd=1))
    durable.initialize(root, plan, slots, registry_path=registry)
    ledger_class = durable.Ledger

    def isolated(path):
        assert path == root
        return ledger_class(path, registry_path=registry)

    monkeypatch.setattr(durable, 'Ledger', isolated)
    with isolated(root) as ledger:
        for slot in slots[:4]:
            attempt = ledger.begin_attempt(slot['slot_key'], 'chunk')
            ledger.http_result(ledger.reserve_http(attempt, 'generation', 20, 0.01), 200)
            ledger.finish_attempt(attempt, 'complete', dict(id=slot['id'], tier='local',
                                                           run_id='chunk', text='Đáp án: 2'))
    return root


def rows(ledger, query):
    return [tuple(row) for row in ledger.db.execute(query)]


@pytest.mark.parametrize('generation', [False, True], ids=['metadata-only', 'H1-no-body'])
def test_crash_after_200_reopen_three_times(job, generation):
    """H1 after HTTP 200 before body persistence must block replay and retain reservations."""
    complete = ("SELECT attempt_id, CAST(response AS BLOB), response_sha256 FROM attempts "
                "WHERE state='complete' ORDER BY rowid")
    http = 'SELECT * FROM http ORDER BY http_id'
    with durable.Ledger(job) as ledger:
        attempt = ledger.begin_attempt('4', 'chunk')
        ledger.http_result(ledger.reserve_http(attempt, 'metadata'), 200)
        if generation:
            ledger.http_result(ledger.reserve_http(attempt, 'generation', 30, 0.02), 200)
        before = ledger.snapshot()
        assert before['slot_counts'] == {'complete': 4, 'reserved': 1}
        assert ledger.attempt_records()[-1]['state'] == 'started'
        bodies = rows(ledger, complete)
        assert len(bodies) == 4
        assert all(sha256(body).hexdigest() == digest for _, body, digest in bodies)
        reservations = rows(ledger, http)
        assert before['generation_attempts'] == 4 + int(generation)

    state, status = ('uncertain', 'uncertain') if generation else ('not_sent', 'pending')
    reason = 'crash_after_generation_intent' if generation else 'crash_before_generation_intent'
    for _ in range(3):
        with durable.Ledger(job) as ledger:
            records = ledger.attempt_records()
            assert len(records) == 5
            assert records[-1]['attempt_id'] == attempt and records[-1]['state'] == state
            assert ledger.snapshot() == {**before, 'slot_counts': {'complete': 4, status: 1},
                                         'manual_blocked': generation}
            assert rows(ledger, complete) == bodies
            assert rows(ledger, http) == reservations
            assert rows(ledger, 'SELECT * FROM stopped_chunks') == [('chunk', reason)]
            if generation:
                with pytest.raises(durable.LedgerBlocked):
                    ledger.begin_attempt('4', 'next')


class TruncatedExport(Exception):
    pass


@pytest.mark.parametrize('fragment', [b'', b'{"id":'], ids=['empty', 'broken-json'])
@pytest.mark.xfail(strict=False, raises=TruncatedExport, reason='M1: Existing artifact differs: local.jsonl')
def test_reexport_truncated_jsonl(job, runner, monkeypatch, fragment):
    """Known M1 gap: Existing artifact differs: local.jsonl prevents rebuilding a partial file."""
    # Keep the real ledger and export writer, omit unrelated dataset grading.
    monkeypatch.setattr(runner, 'load_dataset', lambda path: (pd.DataFrame(), {}))
    summary = dict(assigned_rows=0, unknown_rows=5, label_counts={})
    monkeypatch.setattr(runner, 'build_labels_from_manifest', Mock(return_value=(pd.DataFrame(), summary, [])))
    path = job / 'exports/chunk/local.jsonl'
    path.parent.mkdir(parents=True)
    path.write_bytes(fragment)
    with durable.Ledger(job) as ledger:
        expected = ledger.responses()
    try:
        runner.export_collection(job)
    except ValueError as exc:
        assert str(exc) == 'Existing artifact differs: local.jsonl'
        with durable.Ledger(job) as ledger:
            assert ledger.responses() == expected
        raise TruncatedExport(str(exc)) from exc
    assert [json.loads(line) for line in path.read_bytes().splitlines()] == expected


class OrphanDispatch(Exception):
    pass


@pytest.mark.xfail(strict=False, raises=OrphanDispatch, reason='H2: parent checked only at ticket consumption')
def test_parent_lost_after_ticket_blocks_next_http(job, runner, monkeypatch):
    """Known H2 gap: simulate reparenting after ticket consumption without killing a process."""
    ticket = job / 'sessions/test/worker-ticket.json'
    free = job / 'free.json'
    monkeypatch.setattr(runner.os, 'getppid', lambda: 12345)
    runner.write_new(ticket, dict(parent_pid=12345, job=str(job), max_ids=1, deadline_seconds=60,
                                  free_path=str(free), free_sha256='fake'))
    runner.consume_worker_ticket(ticket, job, free, 'fake', 1, 60)
    monkeypatch.setattr(runner.os, 'getppid', lambda: 1)
    send = Mock(side_effect=OrphanDispatch('worker reached mock HTTP after parent loss'))
    with durable.Ledger(job) as ledger:
        before = ledger.snapshot()['http']
        limits = SimpleNamespace(check=lambda: None, remaining_seconds=lambda: 60)
        transport = runner.CollectionTransport(ledger, None, None, limits, send)
        try:
            transport.send(SimpleNamespace(), 'GET', 'http://localhost:11434/api/tags')
        except durable.LedgerBlocked:
            pass
        send.assert_not_called()
        assert ledger.snapshot()['http'] == before
