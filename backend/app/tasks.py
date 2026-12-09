import logging
import uuid

from celery import Celery
from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .matching import rank_candidates
from .models import Candidate, FoundItem, LostRequest, Station, User, now
from .search import get_search

log = logging.getLogger(__name__)
celery = Celery("metro", broker=settings().broker_url)
celery.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_transport_options={"confirm_publish": True},
    task_publish_retry_policy={
        "max_retries": 3,
        "interval_start": 0,
        "interval_step": 1,
        "interval_max": 3,
    },
)


def item_record(item):
    return {
        "id": str(item.id),
        "description": item.description,
        "station_id": item.station_id,
        "found_date": item.found_date,
        "status": item.status,
        "department": item.department,
        "version": item.version,
        "active": item.status == "available",
    }


def request_record(req, department):
    return {
        "id": str(req.id),
        "description": req.description,
        "lost_from": req.lost_from,
        "lost_to": req.lost_to,
        "station_id": req.station_id,
        "department": department,
        "version": req.version,
        "active": req.status != "closed",
    }


def process_request(rid, version=None, search=None):
    search = search or get_search()
    rid = uuid.UUID(str(rid))
    with SessionLocal() as db:
        req = db.get(LostRequest, rid)
        if not req or (version is not None and req.version != version):
            return {"stale": True}
        department = db.get(User, req.owner_id).department
        snapshot = request_record(req, department)
        if req.status == "closed":
            search.index_records("request", [snapshot])
            return {"closed": True}
    try:
        search.index_records("request", [snapshot])
        retrieved = search.lookup(
            "item", snapshot["description"], department, min_found_date=snapshot["lost_from"]
        )
        ids = list(dict.fromkeys(retrieved["lexical_ids"] + retrieved["dense_ids"]))
        with SessionLocal() as db:
            items = (
                db.scalars(
                    select(FoundItem).where(
                        FoundItem.id.in_([uuid.UUID(x) for x in ids]),
                        FoundItem.department == department,
                    )
                ).all()
                if ids
                else []
            )
            records = [item_record(i) for i in items]
            stations = {
                s.id: {"line_id": s.line_id, "order": s.order} for s in db.scalars(select(Station))
            }
        ranked = rank_candidates(
            snapshot,
            records,
            retrieved["lexical_ids"],
            retrieved["dense_ids"],
            retrieved["cosines"],
            stations,
        )
        by_id = {r["id"]: r for r in records}
        with SessionLocal() as db:
            req = db.scalar(select(LostRequest).where(LostRequest.id == rid).with_for_update())
            if req.version != snapshot["version"] or req.status == "closed":
                return {"stale": True}
            existing = {
                str(c.item_id): c
                for c in db.scalars(select(Candidate).where(Candidate.request_id == rid))
            }
            keep = set()
            for row in ranked:
                item = db.get(FoundItem, uuid.UUID(row["id"]))
                if (
                    not item
                    or item.status != "available"
                    or item.version != by_id[row["id"]]["version"]
                ):
                    continue
                keep.add(row["id"])
                c = existing.get(row["id"])
                same = bool(
                    c and c.request_version == req.version and c.item_version == item.version
                )
                if c and same and c.state in {"rejected", "confirmed", "checking"}:
                    continue
                if c is None:
                    c = Candidate(request_id=rid, item_id=item.id)
                    db.add(c)
                c.request_version, c.item_version, c.engine_version, c.state = (
                    req.version,
                    item.version,
                    search.engine_version,
                    "proposed",
                )
                for name in ["rank_score", "lexical_score", "cosine", "reasons", "differences"]:
                    setattr(c, name, row[name])
            for key, c in existing.items():
                if key not in keep and c.state == "proposed":
                    c.state = "stale"
            if req.status == "accepted":
                req.status = "searching"
            req.search_state = "ready" if retrieved["mode"] == "hybrid" else "degraded"
            req.search_engine = (
                search.engine_version if retrieved["mode"] == "hybrid" else "lexical-degraded"
            )
            req.search_completed_at = now()
            db.commit()
        return {"stale": False, "candidates": len(keep), "mode": retrieved["mode"]}
    except Exception:
        with SessionLocal() as db:
            req = db.scalar(select(LostRequest).where(LostRequest.id == rid).with_for_update())
            if req and req.version == snapshot["version"] and req.status != "closed":
                req.search_state = "error"
                db.commit()
        raise


def process_item(iid, version=None, search=None):
    search = search or get_search()
    iid = uuid.UUID(str(iid))
    with SessionLocal() as db:
        item = db.get(FoundItem, iid)
        if not item or (version is not None and item.version != version):
            return {"stale": True}
        record = item_record(item)
    search.index_records("item", [record])
    if not record["active"]:
        return {"inactive": True}
    found = search.lookup(
        "request",
        record["description"],
        record["department"],
        role="passage",
        max_lost_from=record["found_date"],
    )
    ids = list(dict.fromkeys(found["lexical_ids"] + found["dense_ids"]))
    for rid in ids:
        process_request(rid, search=search)
    return {"rechecked": len(ids)}


def reconcile_sync(search=None):
    search = search or get_search()
    with SessionLocal() as db:
        items = [item_record(i) for i in db.scalars(select(FoundItem))]
        requests = [
            (str(r.id), r.version)
            for r in db.scalars(select(LostRequest).where(LostRequest.status != "closed"))
        ]
    search.index_records("item", items)
    search.mark_ready()
    failed = []
    for rid, version in requests:
        try:
            process_request(rid, version, search)
        except Exception:
            failed.append(rid)
            log.exception("Reconciliation failed for one request; continuing with the rest")
    return {"indexed": len(items), "requests": len(requests), "failed": len(failed)}


@celery.task(
    name="metro.event",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    max_retries=5,
)
def process_event(kind, aggregate_id, version):
    if kind == "request":
        return process_request(aggregate_id, version)
    if kind == "item":
        return process_item(aggregate_id, version)
    if kind == "rebuild":
        return reconcile_sync()
    raise ValueError("Unknown event type")


@celery.task(name="metro.reconcile", autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def reconcile():
    return reconcile_sync()
