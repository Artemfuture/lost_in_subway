"""Targeted browser regressions: draft ownership and reordered detail responses."""

import argparse
import json
import os
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from smoke import Client


def main(only_race=False):
    anna = Client("passenger", "anna")
    ivan = Client("passenger", "ivan")
    nonce = uuid.uuid4().hex[:8]
    payload = {
        "description": "Синтетическая проверка переключения обращений " + nonce,
        "lost_from": "2026-12-01",
        "lost_to": "2026-12-01",
        "station_id": None,
    }
    a = anna.call("POST", "/api/requests", payload, "review-a-" + nonce, 201)
    b = ivan.call(
        "POST",
        "/api/requests",
        {**payload, "description": payload["description"] + " второе"},
        "review-b-" + nonce,
        201,
    )
    with sync_playwright() as p:
        channel = os.environ.get("BROWSER_CHANNEL", "msedge")
        browser = p.chromium.launch(
            channel=None if channel == "chromium" else channel, headless=True
        )
        context = browser.new_context(locale="ru-RU", viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        page.goto("http://localhost:18091")
        page.wait_for_load_state("networkidle")
        page.get_by_role("button", name="Войти", exact=True).click()
        page.get_by_role("button", name=a["number"], exact=True).wait_for()
        page.get_by_role("button", name=a["number"], exact=True).click()
        field = page.get_by_role("textbox", name="Запросить уточнение у пассажира", exact=True)
        field.fill("Уточнение только для обращения A, нельзя переносить другому пассажиру.")
        page.get_by_role("button", name=b["number"], exact=True).click()
        expect(page.get_by_role("heading", name=b["number"], exact=True)).to_be_visible()
        if not only_race:
            expect(field).to_have_value("")
            assert page.get_by_role(
                "button", name="Отправить запрос уточнения", exact=True
            ).is_disabled()
        # Deliberately return A after B. The last user selection must win.
        pending = []

        def delayed(route):
            pending.append((route, route.fetch()))

        page.route("**/api/staff/requests/" + a["id"], delayed)
        page.get_by_role("button", name=a["number"], exact=True).click()
        page.wait_for_timeout(150)
        assert pending, "The intentionally delayed A request was not intercepted"
        with page.expect_response(
            lambda r: r.url.endswith("/api/staff/requests/" + b["id"]) and r.request.method == "GET"
        ):
            page.get_by_role("button", name=b["number"], exact=True).click()
        expect(page.get_by_role("heading", name=b["number"], exact=True)).to_be_visible()
        for route, response in pending:
            route.fulfill(response=response)
        page.wait_for_timeout(700)
        expect(page.get_by_role("heading", name=b["number"], exact=True)).to_be_visible()
        page.unroute("**/api/staff/requests/" + a["id"], delayed)
        browser.close()
    for client, r in [(anna, a), (ivan, b)]:
        current = client.call("GET", "/api/requests/" + r["id"])
        client.call("POST", "/api/requests/" + r["id"] + "/cancel", {"version": current["version"]})
    report = {
        "clarification_draft_scoped": not only_race,
        "latest_selection_wins": True,
        "request_ids": [a["id"], b["id"]],
    }
    root = Path(__file__).resolve().parents[1] / ".runtime"
    root.mkdir(exist_ok=True)
    (root / "review-browser.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only-race", action="store_true")
    main(parser.parse_args().only_race)
