import hashlib
import json
import uuid

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from .models import (
    Audit,
    Candidate,
    FoundItem,
    History,
    Issue,
    LostRequest,
    Outbox,
    Reservation,
    Station,
    User,
    Verification,
    now,
)


def fail(message, code=409):
    raise HTTPException(code, message)


def fingerprint(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()


def station_view(db, station_id):
    s = db.get(Station, station_id) if station_id else None
    return (
        {"id": s.id, "name": s.name, "line_name": s.line_name, "line_color": s.line_color}
        if s
        else None
    )


def validate_station(db, station_id):
    if station_id and not db.get(Station, station_id):
        fail("Выберите станцию из справочника или укажите, что место неизвестно", 422)


def history(db, req, kind, message, actor=None, public=True):
    db.add(
        History(
            request_id=req.id,
            kind=kind,
            message=message,
            actor_id=actor.id if actor else None,
            public=public,
        )
    )


def audit(db, actor, action, entity_id, detail=None):
    db.add(
        Audit(
            actor_id=actor.id if actor else None,
            action=action,
            entity_id=entity_id,
            detail=detail or {},
        )
    )


def emit(db, kind, aggregate_id, version):
    db.execute(
        insert(Outbox)
        .values(id=uuid.uuid4(), kind=kind, aggregate_id=aggregate_id, version=version, attempts=0)
        .on_conflict_do_nothing(index_elements=["kind", "aggregate_id", "version"])
    )


def owned_request(db, rid, user, lock=False):
    query = select(LostRequest).where(LostRequest.id == rid, LostRequest.owner_id == user.id)
    if lock:
        query = query.with_for_update()
    req = db.scalar(query)
    if not req:
        fail("Обращение не найдено", 404)
    return req


def staff_request(db, rid, user, lock=False):
    query = select(LostRequest).where(LostRequest.id == rid)
    if lock:
        query = query.with_for_update()
    req = db.scalar(query)
    if not req or db.get(User, req.owner_id).department != user.department:
        fail("Обращение не найдено", 404)
    return req


def request_view(db, req, staff=False):
    query = select(History).where(History.request_id == req.id)
    if not staff:
        query = query.where(History.public.is_(True))
    events = db.scalars(query.order_by(History.id)).all()
    result = {
        "id": str(req.id),
        "number": f"R-{req.number:06}",
        "description": req.description,
        "lost_from": req.lost_from,
        "lost_to": req.lost_to,
        "station_id": req.station_id,
        "station": station_view(db, req.station_id),
        "status": req.status,
        "closed_reason": req.closed_reason,
        "search_state": req.search_state,
        "version": req.version,
        "created_at": req.created_at,
        "updated_at": req.updated_at,
        "history": [
            {"id": e.id, "kind": e.kind, "message": e.message, "created_at": e.created_at}
            for e in events
        ],
    }
    if staff:
        result["owner"] = db.get(User, req.owner_id).display_name
        result["search_engine"] = req.search_engine
    return result


def item_view(db, item):
    return {
        "id": str(item.id),
        "code": item.code,
        "title": item.title,
        "description": item.description,
        "control_details": item.control_details,
        "found_date": item.found_date,
        "registered_at": item.registered_at,
        "station_id": item.station_id,
        "station": station_view(db, item.station_id),
        "storage_location": item.storage_location,
        "status": item.status,
        "version": item.version,
    }


def staff_detail(db, req, user):
    result = request_view(db, req, staff=True)
    candidates = db.scalars(
        select(Candidate)
        .join(FoundItem, FoundItem.id == Candidate.item_id)
        .where(Candidate.request_id == req.id, FoundItem.department == user.department)
        .order_by(Candidate.rank_score.desc())
    ).all()
    result["candidates"] = []
    for c in candidates:
        item = db.get(FoundItem, c.item_id)
        reservation = db.scalar(
            select(Reservation).where(
                Reservation.item_id == item.id, Reservation.released_at.is_(None)
            )
        )
        v = db.scalar(select(Verification).where(Verification.candidate_id == c.id))
        result["candidates"].append(
            {
                "id": str(c.id),
                "state": c.state,
                "rank_score": c.rank_score,
                "lexical_score": c.lexical_score,
                "cosine": c.cosine,
                "reasons": c.reasons,
                "differences": c.differences,
                "current": c.request_version == req.version and c.item_version == item.version,
                "reserved_for_this_request": bool(reservation and reservation.request_id == req.id),
                "item": item_view(db, item),
                "verification_note": v.evidence if v else None,
            }
        )
    return result


def create_request(db, user, payload, key):
    if not key or len(key) > 120:
        fail("Нужен корректный Idempotency-Key", 422)
    digest = fingerprint(payload)
    existing = db.scalar(
        select(LostRequest).where(LostRequest.owner_id == user.id, LostRequest.create_key == key)
    )
    if existing:
        if existing.create_hash != digest:
            fail("Этот ключ уже использован для другого содержания обращения")
        return existing, False
    validate_station(db, payload["station_id"])
    req = LostRequest(**payload, owner_id=user.id, create_key=key, create_hash=digest)
    db.add(req)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(LostRequest).where(
                LostRequest.owner_id == user.id, LostRequest.create_key == key
            )
        )
        if existing and existing.create_hash == digest:
            return existing, False
        fail("Обращение с этим ключом уже существует")
    history(
        db, req, "created", "Обращение принято. Номер сохранён, поиск начнётся автоматически.", user
    )
    emit(db, "request", req.id, req.version)
    audit(db, user, "request_created", req.id)
    db.commit()
    return req, True


def edit_request(db, req, user, payload):
    if req.status == "closed" or req.version != payload["version"]:
        fail("Обращение изменилось или закрыто. Обновите страницу")
    if db.scalar(
        select(Reservation).where(
            Reservation.request_id == req.id, Reservation.released_at.is_(None)
        )
    ):
        fail("Вещь уже зарезервирована. Уточнения передайте сотруднику")
    validate_station(db, payload["station_id"])
    for key, value in payload.items():
        if key != "version":
            setattr(req, key, value)
    req.version += 1
    req.updated_at = now()
    req.status = "accepted"
    req.search_state = "pending"
    db.execute(update(Candidate).where(Candidate.request_id == req.id).values(state="stale"))
    history(
        db, req, "updated", "Описание обращения дополнено. Поиск будет выполнен повторно.", user
    )
    emit(db, "request", req.id, req.version)
    audit(db, user, "request_updated", req.id, {"version": req.version})
    db.commit()
    return req


def cancel_request(db, req, user, version):
    if req.status == "closed" and req.closed_reason == "cancelled":
        return req
    if req.status == "closed" or req.version != version:
        fail("Обращение изменилось или уже закрыто. Обновите страницу")
    reservation = db.scalar(
        select(Reservation).where(
            Reservation.request_id == req.id, Reservation.released_at.is_(None)
        )
    )
    if reservation:
        item = db.scalar(
            select(FoundItem).where(FoundItem.id == reservation.item_id).with_for_update()
        )
        reservation.released_at = now()
        item.status = "available"
        item.version += 1
        emit(db, "item", item.id, item.version)
    req.status, req.closed_reason = "closed", "cancelled"
    req.version += 1
    req.updated_at = now()
    db.execute(update(Candidate).where(Candidate.request_id == req.id).values(state="stale"))
    history(db, req, "cancelled", "Вы отменили обращение. Поиск остановлен.", user)
    emit(db, "request", req.id, req.version)
    audit(db, user, "request_cancelled", req.id)
    db.commit()
    return req


def create_item(db, user, payload, key):
    if not key or len(key) > 120:
        fail("Нужен корректный Idempotency-Key", 422)
    key = f"{user.id}:{key}"
    digest = fingerprint(payload)
    existing = db.scalar(select(FoundItem).where(FoundItem.create_key == key))
    if existing:
        if existing.create_hash != digest:
            fail("Ключ уже использован с другими данными находки")
        return existing, False
    validate_station(db, payload["station_id"])
    item = FoundItem(
        **payload,
        code="M-" + uuid.uuid4().hex[:10].upper(),
        department=user.department,
        create_key=key,
        create_hash=digest,
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(FoundItem).where(FoundItem.create_key == key))
        if existing and existing.create_hash == digest:
            return existing, False
        fail("Находка с этим ключом уже зарегистрирована")
    emit(db, "item", item.id, item.version)
    audit(db, user, "item_created", item.id)
    db.commit()
    return item, True


def act_candidate(db, user, cid, action, note):
    snapshot = db.get(Candidate, cid)
    if not snapshot:
        fail("Кандидат не найден", 404)
    req = staff_request(db, snapshot.request_id, user, lock=True)
    item = db.scalar(select(FoundItem).where(FoundItem.id == snapshot.item_id).with_for_update())
    if item.department != user.department:
        fail("Кандидат не найден", 404)
    candidate = db.scalar(
        select(Candidate)
        .where(Candidate.id == cid)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    existing_issue = db.scalar(
        select(Issue).where(Issue.item_id == item.id, Issue.request_id == req.id)
    )
    if action == "issue" and existing_issue:
        return req
    if (
        req.status == "closed"
        or candidate.state in {"stale", "rejected"}
        or candidate.request_version != req.version
        or candidate.item_version != item.version
    ):
        fail("Кандидат устарел или обращение закрыто. Обновите данные")
    reservation = db.scalar(
        select(Reservation).where(Reservation.item_id == item.id, Reservation.released_at.is_(None))
    )
    if action == "review":
        if candidate.state not in {"proposed", "checking"} or item.status != "available":
            fail("Начать проверку этого кандидата сейчас нельзя")
        if candidate.state == "proposed":
            candidate.state = "checking"
            req.status = "needs_verification"
            history(
                db,
                req,
                "review",
                "Сотрудник рассматривает обращение. При необходимости потребуется уточнение.",
                user,
            )
    elif action == "confirm":
        if candidate.state == "confirmed":
            return req
        if candidate.state != "checking" or item.status != "available":
            fail("Сначала начните проверку доступного кандидата")
        if len(note.strip()) < 20:
            fail("Опишите, какие подтверждающие сведения были проверены (от 20 символов)", 422)
        candidate.state = "confirmed"
        previous = db.scalar(select(Verification).where(Verification.candidate_id == candidate.id))
        if previous:
            previous.evidence, previous.staff_id, previous.created_at = note, user.id, now()
        else:
            db.add(Verification(candidate_id=candidate.id, staff_id=user.id, evidence=note))
        history(
            db,
            req,
            "verified",
            "Сотрудник проверил подтверждающие сведения. Ожидается оформление возврата.",
            user,
        )
    elif action == "reject":
        if reservation or item.status != "available":
            fail("Нельзя отклонить зарезервированную или выданную вещь")
        candidate.state = "rejected"
        req.status = "searching"
        history(db, req, "search_continues", "Поиск по обращению продолжается.", user)
    elif action == "reserve":
        if reservation and reservation.request_id == req.id:
            return req
        if candidate.state != "confirmed" or item.status != "available":
            fail("Нужна подтверждённая принадлежность и свободная вещь")
        if db.scalar(
            select(Reservation).where(
                Reservation.request_id == req.id, Reservation.released_at.is_(None)
            )
        ):
            fail("По обращению уже есть активный резерв")
        db.add(Reservation(item_id=item.id, request_id=req.id, staff_id=user.id))
        item.status = "reserved"
        item.version += 1
        candidate.item_version = item.version
        emit(db, "item", item.id, item.version)
        history(db, req, "reserved", "Возврат готовится. Следуйте указаниям сотрудника.", user)
    elif action == "issue":
        if (
            candidate.state != "confirmed"
            or not reservation
            or reservation.request_id != req.id
            or item.status != "reserved"
        ):
            fail("Для выдачи нужны подтверждённая проверка и действующий резерв")
        db.add(Issue(item_id=item.id, request_id=req.id, staff_id=user.id))
        reservation.released_at = now()
        item.status = "issued"
        item.version += 1
        candidate.item_version = item.version
        req.status, req.closed_reason = "closed", "returned"
        req.version += 1
        req.search_state = "ready"
        emit(db, "item", item.id, item.version)
        emit(db, "request", req.id, req.version)
        history(db, req, "returned", "Демонстрационная выдача оформлена. Обращение закрыто.", user)
    req.updated_at = now()
    audit(db, user, "candidate_" + action, candidate.id, {"request_id": str(req.id)})
    db.commit()
    return req
