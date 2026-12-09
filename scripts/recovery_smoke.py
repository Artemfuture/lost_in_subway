"""Stages called around deliberate local broker/worker/API restarts."""

import argparse
import json
import uuid
from pathlib import Path

from smoke import Client, wait_ready

runtime = Path(__file__).resolve().parents[1] / ".runtime"
runtime.mkdir(exist_ok=True)
record = runtime / "recovery.json"
parser = argparse.ArgumentParser()
parser.add_argument("stage", choices=["create", "read", "wait"])
args = parser.parse_args()
client = Client("passenger", "anna")
if args.stage == "create":
    payload = {
        "description": "Жёлтый термос с рисунком гор и чёрной завинчивающейся крышкой.",
        "lost_from": "2026-12-01",
        "lost_to": "2026-12-01",
        "station_id": None,
    }
    req = client.call("POST", "/api/requests", payload, "recovery-" + uuid.uuid4().hex, 201)
    assert req["search_state"] == "pending"
    data = {
        "request_id": req["id"],
        "number": req["number"],
        "accepted_during_broker_worker_outage": True,
    }
else:
    data = json.loads(record.read_text(encoding="utf-8"))
    req = client.call("GET", "/api/requests/" + data["request_id"])
    assert req["number"] == data["number"]
    if args.stage == "read":
        data["persisted_after_api_db_restart"] = True
        assert req["search_state"] == "pending"
    else:
        req = wait_ready(client, data["request_id"])
        staff = Client("staff", "operator")
        detail = staff.call("GET", "/api/staff/requests/" + req["id"])
        assert any(c["item"]["code"] == "M-002" for c in detail["candidates"])
        data["processed_after_broker_worker_return"] = True
        client.call("POST", "/api/requests/" + req["id"] + "/cancel", {"version": req["version"]})
record.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(data))
