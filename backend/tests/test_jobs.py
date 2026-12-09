import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Candidate, LostRequest
from app.tasks import process_item, process_request


class FakeSearch:
    engine_version = "fake-contract-only"

    def __init__(self, item_id, request_id):
        self.item_id, self.request_id = item_id, request_id
        self.calls = 0
        self.fail = False
        self.before_return = None

    def index_records(self, kind, records):
        pass

    def mark_ready(self):
        pass

    def lookup(self, kind, description, department, role="query", **kwargs):
        self.calls += 1
        if self.fail:
            raise RuntimeError("search is unavailable")
        if self.before_return:
            self.before_return()
        key = self.item_id if kind == "item" else self.request_id
        return {"lexical_ids": [key], "dense_ids": [key], "cosines": {key: 0.91}, "mode": "hybrid"}


def test_stale_event_cannot_overwrite_current_request(candidate_factory):
    rid, cid, item_id = candidate_factory()
    with SessionLocal() as db:
        r = db.get(LostRequest, uuid.UUID(rid))
        r.version = 2
        db.commit()
    search = FakeSearch(item_id, rid)
    assert process_request(rid, 1, search)["stale"]
    assert search.calls == 0


def test_closed_during_search_is_not_reopened(candidate_factory):
    rid, cid, item_id = candidate_factory()
    search = FakeSearch(item_id, rid)

    def close():
        with SessionLocal() as db:
            req = db.get(LostRequest, uuid.UUID(rid))
            req.status, req.closed_reason, req.version = "closed", "cancelled", 2
            db.commit()

    search.before_return = close
    assert process_request(rid, 1, search)["stale"]
    with SessionLocal() as db:
        assert db.get(LostRequest, uuid.UUID(rid)).status == "closed"


def test_repeat_processing_no_duplicate_candidates(candidate_factory):
    rid, cid, item_id = candidate_factory()
    search = FakeSearch(item_id, rid)
    process_request(rid, 1, search)
    process_request(rid, 1, search)
    with SessionLocal() as db:
        rows = db.scalars(select(Candidate).where(Candidate.request_id == uuid.UUID(rid))).all()
        assert len(rows) == 1 and str(rows[0].id) == cid


def test_late_item_rechecks_active_request(candidate_factory):
    rid, cid, item_id = candidate_factory()
    with SessionLocal() as db:
        db.delete(db.get(Candidate, uuid.UUID(cid)))
        db.commit()
    search = FakeSearch(item_id, rid)
    process_item(item_id, 1, search)
    with SessionLocal() as db:
        assert db.scalar(select(Candidate).where(Candidate.request_id == uuid.UUID(rid)))
        assert db.get(LostRequest, uuid.UUID(rid)).search_state == "ready"


def test_failure_marks_error_and_keeps_request_active(candidate_factory):
    import pytest

    rid, cid, item_id = candidate_factory()
    search = FakeSearch(item_id, rid)
    search.fail = True
    with pytest.raises(RuntimeError):
        process_request(rid, 1, search)
    with SessionLocal() as db:
        r = db.get(LostRequest, uuid.UUID(rid))
        assert r.search_state == "error" and r.status != "closed"
