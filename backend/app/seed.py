import json
import uuid
from datetime import date
from pathlib import Path

from sqlalchemy import select

from .auth import hash_password
from .config import settings
from .db import SessionLocal
from .models import FoundItem, Station, User
from .service import emit


def seed():
    data = Path(settings().data_dir)
    with SessionLocal() as db:
        for username, name, role in [
            ("anna", "Анна", "passenger"),
            ("ivan", "Иван", "passenger"),
            ("operator", "Сотрудник бюро", "staff"),
        ]:
            if not db.scalar(select(User).where(User.username == username)):
                db.add(
                    User(
                        id=uuid.uuid5(uuid.NAMESPACE_URL, "metro-demo/user/" + username),
                        username=username,
                        display_name=name,
                        role=role,
                        password_hash=hash_password(settings().demo_password),
                    )
                )
        for station in json.loads((data / "stations.json").read_text(encoding="utf-8"))["stations"]:
            if not db.get(Station, station["id"]):
                db.add(Station(**station))
        db.flush()
        added = 0
        for raw in json.loads((data / "items.json").read_text(encoding="utf-8"))["items"]:
            if db.scalar(select(FoundItem.id).where(FoundItem.code == raw["code"])):
                continue
            row = dict(raw)
            row["found_date"] = date.fromisoformat(row["found_date"]) if row["found_date"] else None
            db.add(
                FoundItem(
                    id=uuid.uuid5(uuid.NAMESPACE_URL, "metro-demo/item/" + row["code"]), **row
                )
            )
            added += 1
        db.flush()
        if added:
            emit(db, "rebuild", uuid.uuid4(), 1)
        db.commit()
        print(f"Seed complete: added {added} synthetic items; existing data preserved")


if __name__ == "__main__":
    seed()
