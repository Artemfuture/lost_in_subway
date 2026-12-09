import os
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

test_url = os.environ.get("TEST_DATABASE_URL", "")
if not test_url or not test_url.rsplit("/", 1)[-1].endswith("_test"):
    raise RuntimeError("Tests require an isolated PostgreSQL TEST_DATABASE_URL ending in _test")
os.environ["DATABASE_URL"] = test_url

from app.api import app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Candidate, FoundItem, LostRequest, Station, User  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def schema():
    Base.metadata.create_all(engine)


@pytest.fixture(autouse=True)
def reset_database():
    with engine.begin() as conn:
        names = ",".join('"' + t.name + '"' for t in Base.metadata.sorted_tables)
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    with SessionLocal() as db:
        for username, role in [("anna", "passenger"), ("ivan", "passenger"), ("operator", "staff")]:
            db.add(
                User(
                    username=username,
                    display_name=username,
                    role=role,
                    password_hash=hash_password("metro-demo-2026"),
                )
            )
        for sid, order in [("a", 1), ("z", 20)]:
            db.add(
                Station(
                    id=sid,
                    name=sid,
                    line_id="1",
                    line_name="Красная",
                    line_color="E42313",
                    order=order,
                    terminal=True,
                )
            )
        db.commit()


@pytest.fixture
def clients():
    result = {}
    for username, portal in [("anna", "passenger"), ("ivan", "passenger"), ("operator", "staff")]:
        client = TestClient(app, headers={"X-App-Client": portal})
        response = client.post(
            f"/api/auth/{portal}/login", json={"username": username, "password": "metro-demo-2026"}
        )
        assert response.status_code == 200, response.text
        result[username] = client
    yield result
    for client in result.values():
        client.close()


@pytest.fixture
def payload():
    return {
        "description": "Чёрный рюкзак с нашивкой лисы",
        "lost_from": "2026-12-01",
        "lost_to": "2026-12-01",
        "station_id": "a",
    }


@pytest.fixture
def candidate_factory():
    def create(owner="anna", item_id=None, state="proposed"):
        from sqlalchemy import select

        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.username == owner))
            req = LostRequest(
                owner_id=user.id,
                description="Чёрный рюкзак с лисой",
                lost_from=date(2026, 12, 1),
                lost_to=date(2026, 12, 1),
                station_id="a",
                status="searching",
                create_key=str(uuid.uuid4()),
                create_hash="test",
            )
            db.add(req)
            if item_id is None:
                item = FoundItem(
                    code=str(uuid.uuid4()),
                    title="Рюкзак",
                    description="Чёрный рюкзак с лисой",
                    control_details="Секрет: бирка внутри 7654",
                    found_date=date(2026, 12, 2),
                    station_id="z",
                    storage_location="Склад Север",
                )
                db.add(item)
                db.flush()
                item_id = item.id
            else:
                item = db.get(FoundItem, item_id)
            db.flush()
            c = Candidate(
                request_id=req.id,
                item_id=item_id,
                request_version=req.version,
                item_version=item.version,
                engine_version="test",
                state=state,
                rank_score=1,
                lexical_score=1,
                cosine=0.9,
                reasons=["Тест"],
                differences=[],
            )
            db.add(c)
            db.commit()
            return str(req.id), str(c.id), str(item_id)

    return create
