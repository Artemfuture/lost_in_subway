import logging
import time

from sqlalchemy import select

from .db import SessionLocal
from .models import Outbox, now
from .tasks import process_event, reconcile

log = logging.getLogger(__name__)


def dispatch_once():
    published = 0
    with SessionLocal() as db:
        rows = db.scalars(
            select(Outbox)
            .where(Outbox.published_at.is_(None))
            .order_by(Outbox.created_at)
            .limit(20)
            .with_for_update(skip_locked=True)
        ).all()
        for event in rows:
            event.attempts += 1
            try:
                process_event.apply_async(
                    args=[event.kind, str(event.aggregate_id), event.version], task_id=str(event.id)
                )
            except Exception as exc:
                event.last_error = type(exc).__name__
                log.exception("Outbox delivery failed; event remains pending")
                break
            else:
                event.published_at = now()
                event.last_error = None
                published += 1
        db.commit()
    return published


def run():
    logging.basicConfig(level=logging.INFO)
    last_reconcile = 0.0
    while True:
        try:
            dispatch_once()
            if time.monotonic() - last_reconcile >= 90:
                reconcile.delay()
                last_reconcile = time.monotonic()
        except Exception:
            log.exception("Dispatcher will retry")
        time.sleep(2)


if __name__ == "__main__":
    run()
