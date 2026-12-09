import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api import app
from app.db import SessionLocal
from app.models import FoundItem, History, Issue, LostRequest, Outbox, Reservation


def create(client, payload, key="one"):
    return client.post("/api/requests", json=payload, headers={"Idempotency-Key": key})


def test_persistent_request_atomic_history_outbox_and_idempotency(clients, payload):
    first = create(clients["anna"], payload)
    assert first.status_code == 201, first.text
    assert first.json()["number"].startswith("R-")
    second = create(clients["anna"], payload)
    assert second.status_code == 200 and second.json()["id"] == first.json()["id"]
    changed = create(clients["anna"], {**payload, "description": "Другой рюкзак с узором"})
    assert changed.status_code == 409
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(LostRequest)) == 1
        assert db.scalar(select(func.count()).select_from(History)) == 1
        assert db.scalar(select(func.count()).select_from(Outbox)) == 1


def test_owner_scope_and_no_catalog_leaks(clients, candidate_factory):
    rid, cid, _ = candidate_factory()
    assert clients["ivan"].get("/api/requests/" + rid).status_code == 404
    body = clients["anna"].get("/api/requests/" + rid).json()
    assert not {"candidates", "items", "control_details", "score", "owner_id"} & body.keys()
    assert "7654" not in str(body)
    assert clients["anna"].get("/api/staff/items").status_code in {401, 403}
    assert clients["anna"].get("/api/staff/requests/" + rid).status_code in {401, 403}
    assert clients["anna"].post(
        "/api/staff/candidates/" + cid + "/actions",
        json={"action": "confirm", "note": "Любой текст от пассажира"},
    ).status_code in {401, 403}


def test_validation_and_csrf(clients, payload):
    assert create(clients["anna"], {**payload, "lost_to": "2026-11-30"}).status_code == 422
    assert create(clients["anna"], {**payload, "station_id": "nonexistent"}).status_code == 422
    assert create(clients["anna"], {**payload, "lost_to": "2099-01-01"}).status_code == 422
    assert create(clients["anna"], {**payload, "description": "     "}).status_code == 422
    response = clients["anna"].post(
        "/api/requests",
        json=payload,
        headers={"Origin": "https://evil.example", "Idempotency-Key": "evil"},
    )
    assert response.status_code == 403
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/auth/passenger/login",
                json={"username": "anna", "password": "metro-demo-2026"},
            ).status_code
            == 403
        )


def test_edit_stale_version_and_cancel(clients, payload):
    body = create(clients["anna"], payload).json()
    rid = body["id"]
    edited = clients["anna"].patch(
        "/api/requests/" + rid,
        json={**payload, "description": "Чёрный рюкзак с лисой и ремешком", "version": 1},
    )
    assert edited.status_code == 200 and edited.json()["version"] == 2
    assert (
        clients["anna"].patch("/api/requests/" + rid, json={**payload, "version": 1}).status_code
        == 409
    )
    cancelled = clients["anna"].post("/api/requests/" + rid + "/cancel", json={"version": 2})
    assert cancelled.status_code == 200 and cancelled.json()["closed_reason"] == "cancelled"
    assert (
        clients["anna"].patch("/api/requests/" + rid, json={**payload, "version": 3}).status_code
        == 409
    )


def test_issue_requires_verification_and_reservation(clients, candidate_factory):
    rid, cid, item_id = candidate_factory()
    url = "/api/staff/candidates/" + cid + "/actions"
    staff = clients["operator"]
    assert staff.post(url, json={"action": "issue"}).status_code == 409
    assert staff.post(url, json={"action": "reserve"}).status_code == 409
    assert (
        staff.post(url, json={"action": "confirm", "note": "Не проверял, совпал score"}).status_code
        == 409
    )
    assert staff.post(url, json={"action": "review"}).status_code == 200
    assert staff.post(url, json={"action": "confirm", "note": "Да"}).status_code == 422
    assert (
        staff.post(
            url,
            json={
                "action": "confirm",
                "note": "В демо сверены контрольные приметы и подтверждающие сведения заявителя.",
            },
        ).status_code
        == 200
    )
    assert staff.post(url, json={"action": "reserve"}).status_code == 200
    assert staff.post(url, json={"action": "issue"}).status_code == 200
    assert staff.post(url, json={"action": "issue"}).status_code == 200
    passenger = clients["anna"].get("/api/requests/" + rid).json()
    assert passenger["status"] == "closed" and passenger["closed_reason"] == "returned"
    assert "7654" not in str(passenger)
    with SessionLocal() as db:
        assert db.get(FoundItem, uuid.UUID(item_id)).status == "issued"
        assert db.scalar(select(func.count()).select_from(Issue)) == 1


def test_cancel_releases_reserved_item(clients, candidate_factory):
    rid, cid, item_id = candidate_factory(state="checking")
    staff = clients["operator"]
    url = "/api/staff/candidates/" + cid + "/actions"
    assert (
        staff.post(
            url,
            json={
                "action": "confirm",
                "note": "Сверены контрольные сведения по демонстрационному регламенту.",
            },
        ).status_code
        == 200
    )
    assert staff.post(url, json={"action": "reserve"}).status_code == 200
    assert (
        clients["anna"].post("/api/requests/" + rid + "/cancel", json={"version": 1}).status_code
        == 200
    )
    assert staff.post(url, json={"action": "issue"}).status_code == 409
    with SessionLocal() as db:
        assert db.get(FoundItem, uuid.UUID(item_id)).status == "available"
        assert (
            db.scalar(
                select(func.count())
                .select_from(Reservation)
                .where(Reservation.released_at.is_(None))
            )
            == 0
        )


def test_competing_reservations_only_one_succeeds(clients, candidate_factory):
    _, a, item_id = candidate_factory(state="checking")
    _, b, _ = candidate_factory(owner="ivan", item_id=uuid.UUID(item_id), state="checking")
    staff = clients["operator"]
    for cid in [a, b]:
        assert (
            staff.post(
                "/api/staff/candidates/" + cid + "/actions",
                json={
                    "action": "confirm",
                    "note": "Проверка синтетического владения выполнена по регламенту.",
                },
            ).status_code
            == 200
        )

    def reserve(cid):
        with TestClient(app, headers={"X-App-Client": "staff"}, cookies=staff.cookies) as client:
            return client.post(
                "/api/staff/candidates/" + cid + "/actions", json={"action": "reserve"}
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve, [a, b])) == [200, 409]


def test_stale_candidate_cannot_be_confirmed(clients, candidate_factory, payload):
    rid, cid, _ = candidate_factory(state="checking")
    assert (
        clients["anna"].patch("/api/requests/" + rid, json={**payload, "version": 1}).status_code
        == 200
    )
    assert (
        clients["operator"]
        .post(
            "/api/staff/candidates/" + cid + "/actions",
            json={"action": "confirm", "note": "Проверка старой версии должна быть отклонена."},
        )
        .status_code
        == 409
    )


def test_department_scope(clients, candidate_factory):
    rid, cid, item_id = candidate_factory()
    with SessionLocal() as db:
        item = db.get(FoundItem, uuid.UUID(item_id))
        item.department = "other"
        db.commit()
    response = clients["operator"].get("/api/staff/requests/" + rid)
    assert response.status_code == 200 and not response.json()["candidates"]
    assert (
        clients["operator"]
        .post("/api/staff/candidates/" + cid + "/actions", json={"action": "review"})
        .status_code
        == 404
    )


def test_request_department_protects_history_and_clarification(clients, candidate_factory):
    from app.models import User

    rid, cid, _ = candidate_factory()
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.username == "anna"))
        owner.department = "other"
        db.commit()
    staff = clients["operator"]
    assert staff.get("/api/staff/requests/" + rid).status_code == 404
    assert (
        staff.post(
            "/api/staff/requests/" + rid + "/clarifications",
            json={"message": "Уточнение другому подразделению недоступно"},
        ).status_code
        == 404
    )
    assert (
        staff.post(
            "/api/staff/candidates/" + cid + "/actions", json={"action": "review"}
        ).status_code
        == 404
    )
    assert not staff.get("/api/staff/requests").json()["items"]


def test_swagger_documents_client_marker_and_allows_own_api_origin(clients, payload):
    schema = clients["anna"].get("/api/openapi.json").json()
    parameters = schema["paths"]["/api/requests"]["post"]["parameters"]
    assert any(p["name"].lower() == "x-app-client" for p in parameters)
    response = clients["anna"].post(
        "/api/requests",
        json=payload,
        headers={"Idempotency-Key": "swagger-origin", "Origin": "http://localhost:18092"},
    )
    assert response.status_code == 201


@pytest.mark.parametrize("station_id", ["", "   "])
def test_blank_station_id_is_validation_error_not_database_conflict(clients, payload, station_id):
    response = create(clients["anna"], {**payload, "station_id": station_id})
    assert response.status_code == 422
    valid = create(clients["anna"], payload, key="valid-for-edit").json()
    response = clients["anna"].patch(
        "/api/requests/" + valid["id"], json={**payload, "station_id": station_id, "version": 1}
    )
    assert response.status_code == 422
