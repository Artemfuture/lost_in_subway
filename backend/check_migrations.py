"""Destructive only to the explicitly isolated *_test database, never to the demo DB."""

import os

from alembic import command
from alembic.config import Config
from sqlalchemy import text

url = os.environ["TEST_DATABASE_URL"]
if not url.rsplit("/", 1)[-1].endswith("_test"):
    raise RuntimeError("Migration cycle requires a dedicated *_test database")
os.environ["DATABASE_URL"] = url
from app import models  # noqa: E402,F401
from app.db import Base, engine  # noqa: E402

Base.metadata.drop_all(engine)
with engine.begin() as conn:
    conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
cfg = Config("alembic.ini")
command.upgrade(cfg, "head")
command.check(cfg)
command.downgrade(cfg, "base")
command.upgrade(cfg, "head")
command.check(cfg)
print("Migration upgrade/check/downgrade/upgrade/check passed in isolated test DB")
