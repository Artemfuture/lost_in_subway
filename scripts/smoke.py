"""Real HTTP + asynchronous pipeline checks against this local synthetic demo."""

import argparse
import http.cookiejar
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = os.environ.get("DEMO_API_URL", "http://localhost:18092")


class Client:
    def __init__(self, portal, username):
        self.portal = portal
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        self.call(
            "POST",
            f"/api/auth/{portal}/login",
            {"username": username, "password": os.environ.get("DEMO_PASSWORD", "metro-demo-2026")},
        )

    def call(self, method, path, body=None, key=None, expected=200):
        headers = {"Content-Type": "application/json", "X-App-Client": self.portal}
        if key:
            headers["Idempotency-Key"] = key
        req = urllib.request.Request(
            BASE + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers=headers,
            method=method,
        )
        try:
            with self.opener.open(req, timeout=20) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        assert status == expected, (method, path, status, raw.decode()[:500])
        return json.loads(raw)


def wait_ready(client, rid):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        req = client.call("GET", "/api/requests/" + rid)
        if req["search_state"] == "ready":
            return req
        time.sleep(1)
    raise AssertionError("Background hybrid search did not become ready in 120 seconds")


def main(check_existing=None):
    anna, ivan, staff = (
        Client("passenger", "anna"),
        Client("passenger", "ivan"),
        Client("staff", "operator"),
    )
    if check_existing:
        r = anna.call("GET", "/api/requests/" + check_existing)
        return {"persisted": True, "id": r["id"], "number": r["number"], "status": r["status"]}
    stations = anna.call("GET", "/api/stations")
    origin = next(s["id"] for s in stations if s["name"] == "Сокольники" and s["line_id"] == "1")
    terminal = next(s["id"] for s in stations if s["line_id"] == "1" and s["order"] == 0)
    nonce = uuid.uuid4().hex[:8]
    payload = {
        "description": "Чёрный рюкзак с оранжевой лисой на кармане, серые молнии.",
        "lost_from": "2026-12-01",
        "lost_to": "2026-12-01",
        "station_id": origin,
    }
    key = "smoke-fox-" + nonce
    fox = anna.call("POST", "/api/requests", payload, key, 201)
    assert anna.call("POST", "/api/requests", payload, key)["id"] == fox["id"]
    wait_ready(anna, fox["id"])
    detail = staff.call("GET", "/api/staff/requests/" + fox["id"])
    codes = [c["item"]["code"] for c in detail["candidates"] if c["state"] == "proposed"]
    assert "M-001" in codes[:5] and "M-007" not in codes and "M-008" not in codes, codes
    target = next(c for c in detail["candidates"] if c["item"]["code"] == "M-001")
    assert target["item"]["station_id"] != origin
    assert any("другой станции" in reason for reason in target["reasons"])
    ivan.call("GET", "/api/requests/" + fox["id"], expected=404)
    anna.call("GET", "/api/staff/items", expected=401)
    safe = anna.call("GET", "/api/requests/" + fox["id"])
    assert not {"items", "candidates", "control_details", "score"} & safe.keys()
    anna.call("POST", "/api/requests/" + fox["id"] + "/cancel", {"version": safe["version"]})
    late_payload = {
        **payload,
        "description": "Чёрный футляр от скрипки с наклейкой созвездия Ориона. Эпизод " + nonce,
    }
    late = anna.call("POST", "/api/requests", late_payload, "smoke-late-" + nonce, 201)
    wait_ready(anna, late["id"])
    assert not staff.call("GET", "/api/staff/requests/" + late["id"])["candidates"]
    secret = "Вымышленная контрольная метка SMOKE-" + nonce
    item = staff.call(
        "POST",
        "/api/staff/items",
        {
            "title": "Футляр от скрипки " + nonce,
            "description": "Чёрный футляр для скрипки с наклейкой созвездия Ориона. Эпизод "
            + nonce,
            "control_details": secret,
            "found_date": "2026-12-03",
            "station_id": terminal,
            "storage_location": "Демонстрационный склад: место хранения отличается от места обнаружения",
        },
        "smoke-item-" + nonce,
        201,
    )
    deadline = time.monotonic() + 120
    candidate = None
    while time.monotonic() < deadline:
        detail = staff.call("GET", "/api/staff/requests/" + late["id"])
        candidate = next(
            (c for c in detail["candidates"] if c["item"]["id"] == item["id"] and c["current"]),
            None,
        )
        if candidate:
            break
        time.sleep(1)
    assert candidate, "Newly found item did not match existing active request"
    path = "/api/staff/candidates/" + candidate["id"] + "/actions"
    for action in ["review", "confirm", "reserve", "issue"]:
        staff.call(
            "POST",
            path,
            {
                "action": action,
                "note": "В синтетическом сценарии сверены контрольные приметы и подтверждающие сведения.",
            },
        )
    staff.call("POST", path, {"action": "issue"})
    closed = anna.call("GET", "/api/requests/" + late["id"])
    assert closed["status"] == "closed" and closed["closed_reason"] == "returned"
    assert secret not in json.dumps(closed, ensure_ascii=False)
    report = {
        "passed": True,
        "real_services": ["HTTP API", "PostgreSQL", "RabbitMQ/Celery", "OpenSearch", "E5-small"],
        "different_station_and_terminal": True,
        "late_item_reverse_matching": True,
        "idempotent_create": True,
        "owner_and_role_scope": True,
        "private_fields_hidden": True,
        "verified_reservation_issue": True,
        "repeated_issue_idempotent": True,
        "fox_request_id": fox["id"],
        "late_request_id": late["id"],
        "created_item_id": item["id"],
    }
    runtime = Path(__file__).resolve().parents[1] / ".runtime"
    runtime.mkdir(exist_ok=True)
    (runtime / "smoke.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-existing")
    args = parser.parse_args()
    print(json.dumps(main(args.check_existing), ensure_ascii=False, indent=2))
