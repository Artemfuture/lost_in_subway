import uuid

from app.db import SessionLocal
from app.dispatcher import dispatch_once
from app.models import Outbox


def test_publish_failure_retains_event_then_success_marks_it(monkeypatch):
    from app import dispatcher

    with SessionLocal() as db:
        event = Outbox(kind="request", aggregate_id=uuid.uuid4(), version=1)
        db.add(event)
        db.commit()
        eid = event.id

    def fail(**kwargs):
        raise ConnectionError("broker unavailable")

    monkeypatch.setattr(dispatcher.process_event, "apply_async", fail)
    assert dispatch_once() == 0
    with SessionLocal() as db:
        event = db.get(Outbox, eid)
        assert event.published_at is None and event.attempts == 1
    sent = []
    monkeypatch.setattr(
        dispatcher.process_event, "apply_async", lambda **kwargs: sent.append(kwargs)
    )
    assert dispatch_once() == 1 and len(sent) == 1
    with SessionLocal() as db:
        assert db.get(Outbox, eid).published_at is not None
    assert dispatch_once() == 0
