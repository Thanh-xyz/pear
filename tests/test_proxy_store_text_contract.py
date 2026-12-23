"""AP545: text preflight is offline and precedes lock/transaction entry."""
from datetime import datetime, timezone

import pytest

from proxy.store import RequestStore


class HostilePayload:
    def __str__(self):
        raise AssertionError("must not stringify payload")

    def __repr__(self):
        raise AssertionError("must not represent payload")


class ForbiddenLock:
    def __enter__(self):
        raise AssertionError("invalid text entered transaction boundary")

    def __exit__(self, *args):
        return False


def _log(store, **changes):
    values = dict(question_hash="định danh 任意", tier="flash", cached=False,
                  tokens_in=None, tokens_out=None, cost=None,
                  latency_ms=None, router_ms=None)
    values.update(changes)
    return store.log_request(**values)


INVALID_TYPES = [17, 1.5, True, b"private-payload", bytearray(b"private-payload"),
                 [], {}, (), object(), HostilePayload()]
TYPE_IDS = ["int", "float", "bool", "bytes", "bytearray", "list", "dict",
            "tuple", "object", "hostile"]


@pytest.mark.parametrize("field", ["question_hash", "ts", "route_reason", "error"])
@pytest.mark.parametrize("payload", INVALID_TYPES, ids=TYPE_IDS)
def test_wrong_text_type_preflight_and_recovery(tmp_path, monkeypatch, field, payload):
    _assert_rejected(tmp_path, monkeypatch, field, payload)


@pytest.mark.parametrize("field", ["question_hash", "ts"])
@pytest.mark.parametrize("payload", ["", " \t\n", "\u2003\u3000"],
                         ids=["empty", "ascii-space", "unicode-space"])
def test_required_text_cannot_be_blank(tmp_path, monkeypatch, field, payload):
    _assert_rejected(tmp_path, monkeypatch, field, payload)


def test_question_hash_cannot_be_none(tmp_path, monkeypatch):
    _assert_rejected(tmp_path, monkeypatch, "question_hash", None)


def _assert_rejected(tmp_path, monkeypatch, field, payload):
    with RequestStore(tmp_path / "test.sqlite3") as store:
        _log(store, question_hash="committed seed")
        before = store._db.execute("SELECT * FROM requests").fetchall()
        statements = []
        store._db.set_trace_callback(statements.append)
        # Failing before this context proves no lock or DB transaction is entered.
        with monkeypatch.context() as patch:
            patch.setattr(store, "_lock", ForbiddenLock())
            with pytest.raises(ValueError) as caught:
                _log(store, **{field: payload})
        assert str(caught.value) in (
            f"{field} must be a nonblank string",
            f"{field} must be a string or None",
        )
        assert statements == []
        assert not store._db.in_transaction
        assert store._db.execute("SELECT * FROM requests").fetchall() == before
        _log(store, question_hash="khôi phục 🌍", route_reason="lý do 路由",
             error="lỗi Ω")
        assert store._db.execute(
            "SELECT question_hash, route_reason, error FROM requests ORDER BY id DESC LIMIT 1"
        ).fetchone() == ("khôi phục 🌍", "lý do 路由", "lỗi Ω")
        assert store.get_stats()["total_requests"] == len(before) + 1


@pytest.mark.parametrize("marker", [None, "", " \n", "Việt 語 🌍\x00"],
                         ids=["null", "empty", "whitespace", "unicode-nul"])
def test_optional_text_and_historical_timestamp_preserved(tmp_path, marker):
    with RequestStore(tmp_path / "test.sqlite3") as store:
        # Neither a hash algorithm nor a timestamp syntax is imposed here.
        _log(store, question_hash=" x ", ts=" lịch sử không ISO ",
             route_reason=marker, error=marker)
        assert store._db.execute(
            "SELECT question_hash, ts, route_reason, error FROM requests"
        ).fetchone() == (" x ", " lịch sử không ISO ", marker, marker)


def test_none_timestamp_generates_current_utc(tmp_path):
    with RequestStore(tmp_path / "test.sqlite3") as store:
        before = datetime.now(timezone.utc)
        _log(store, ts=None)
        after = datetime.now(timezone.utc)
        ts, = store._db.execute("SELECT ts FROM requests").fetchone()
        parsed = datetime.fromisoformat(ts)
        assert parsed.utcoffset().total_seconds() == 0
        assert before <= parsed <= after
