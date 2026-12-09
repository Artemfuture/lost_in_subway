"""Verify a real search outage is an error, then automatically recovers."""

import argparse
import json
import time
import uuid
from pathlib import Path

from smoke import Client, wait_ready

runtime = Path(__file__).resolve().parents[1] / ".runtime"
runtime.mkdir(exist_ok=True)
record = runtime / "search-recovery.json"
parser = argparse.ArgumentParser()
parser.add_argument("stage", choices=["create", "wait"])
args = parser.parse_args()
client = Client("passenger", "anna")
if args.stage == "create":
    payload = {
        "description": "Синий рюкзак с белой полосой и жёлтой пуговицей.",
        "lost_from": "2026-12-01",
        "lost_to": "2026-12-01",
        "station_id": None,
    }
    req = client.call("POST", "/api/requests", payload, "search-recovery-" + uuid.uuid4().hex, 201)
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        req = client.call("GET", "/api/requests/" + req["id"])
        if req["search_state"] == "error":
            break
        time.sleep(1)
    assert req["search_state"] == "error" and req["status"] != "closed"
    data = {
        "request_id": req["id"],
        "error_distinct_from_no_match": True,
        "request_remains_active": True,
    }
else:
    data = json.loads(record.read_text(encoding="utf-8"))
    req = wait_ready(client, data["request_id"])
    staff = Client("staff", "operator")
    detail = staff.call("GET", "/api/staff/requests/" + req["id"])
    assert any(c["item"]["code"] == "M-009" for c in detail["candidates"])
    data["automatically_recovered"] = True
    client.call("POST", "/api/requests/" + req["id"] + "/cancel", {"version": req["version"]})
record.write_text(json.dumps(data, indent=2), encoding="utf-8")
print(json.dumps(data))
