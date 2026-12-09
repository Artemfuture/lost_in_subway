"""Real browser flows plus an explicit 51-row UI pagination fixture."""

import argparse
import json
import re
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright
from smoke import Client, wait_ready

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
RUNTIME.mkdir(exist_ok=True)


def login(page, base, username=None):
    page.goto(base)
    page.wait_for_load_state("networkidle")
    if page.get_by_role("button", name="Войти", exact=True).count():
        if username:
            page.get_by_role("textbox", name="Имя пользователя", exact=True).fill(username)
        page.get_by_role("button", name="Войти", exact=True).click()
    page.get_by_role("button", name="Выйти", exact=True).wait_for()


def submit_request(page):
    with page.expect_response(
        lambda r: r.url.endswith("/api/requests") and r.request.method == "POST"
    ) as event:
        page.get_by_role("button", name="Отправить обращение", exact=True).click()
    response = event.value
    assert response.status == 201, response.text()
    result = response.json()
    expect(page.get_by_role("heading", name=result["number"], exact=True)).to_be_visible()
    return result


def main(channel):
    checks = []
    errors = []
    bad_responses = []
    external = []
    nonce = uuid.uuid4().hex[:8]
    anna = Client("passenger", "anna")
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel=None if channel == "chromium" else channel, headless=True
        )

        def watch(page):
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on(
                "response",
                lambda r: bad_responses.append((r.status, r.url)) if r.status >= 500 else None,
            )
            page.on(
                "request",
                lambda r: (
                    external.append(r.url)
                    if not r.url.startswith(("http://localhost:", "http://127.0.0.1:", "data:"))
                    else None
                ),
            )

        ac = browser.new_context(locale="ru-RU", viewport={"width": 1440, "height": 1000})
        ap = ac.new_page()
        watch(ap)
        login(ap, "http://localhost:18090")
        ap.screenshot(path=str(RUNTIME / "passenger-form-final.png"))
        ap.get_by_role("button", name="Отправить обращение", exact=True).click()
        expect(ap.get_by_role("alert")).to_contain_text("Опишите вещь подробнее")
        ap.get_by_role("button", name="Заполнить пример с рюкзаком", exact=True).click()
        date_input = ap.get_by_label("Дата потери", exact=True)
        date_input.fill("2099-01-01")
        ap.get_by_role("button", name="Отправить обращение", exact=True).click()
        assert date_input.evaluate("(el)=>el.validity.rangeOverflow")
        ap.get_by_role("button", name="Заполнить пример с рюкзаком", exact=True).click()
        fox = submit_request(ap)
        wait_ready(anna, fox["id"])
        checks.append("greeting_form_validation_and_persistent_number")
        sc = browser.new_context(locale="ru-RU", viewport={"width": 1440, "height": 1000})
        sp = sc.new_page()
        watch(sp)
        login(sp, "http://localhost:18091")
        sp.get_by_role("button", name=fox["number"], exact=True).click()
        sp.get_by_role("button", name="Начать проверку M-001", exact=True).wait_for(timeout=90000)
        assert "Бульвар Рокоссовского" in sp.locator("main").inner_text()
        sp.screenshot(path=str(RUNTIME / "staff-candidates-final.png"))
        assert "Контрольные сведения" not in ap.locator("main").inner_text()
        sp.get_by_role("button", name="Начать проверку M-001", exact=True).click()
        expect(ap.get_by_text("Требуется проверка", exact=True).first).to_be_visible(timeout=15000)
        own_row = ap.get_by_role("listitem").filter(
            has=ap.get_by_role("button", name=fox["number"], exact=True)
        )
        expect(own_row).to_contain_text("Требуется проверка", timeout=15000)
        checks.append("staff_candidates_private_other_station_public_status_sync")
        sp.get_by_role("button", name="Отклонить M-001", exact=True).click()
        ap.get_by_role("button", name="Отменить обращение", exact=True).click()
        ap.get_by_role("button", name="Да, отменить обращение", exact=True).click()
        expect(
            ap.get_by_text("Вы отменили обращение. Поиск остановлен.", exact=True)
        ).to_be_visible()
        # A newly registered item must discover an already existing request.
        ap.get_by_role("button", name="Новое обращение", exact=True).click()
        description = (
            "Чёрный футляр для скрипки с наклейкой созвездия Ориона. Браузерный эпизод " + nonce
        )
        ap.get_by_role("textbox", name="Описание потерянной вещи", exact=True).fill(description)
        ap.get_by_label("Дата потери", exact=True).fill("2026-12-01")
        ap.get_by_label("Станция", exact=True).select_option(label="Сокольники — Сокольническая")
        late = submit_request(ap)
        wait_ready(anna, late["id"])
        sp.get_by_role("button", name="Обновить данные", exact=True).click()
        sp.get_by_role("button", name=late["number"], exact=True).click()
        expect(
            sp.get_by_text(
                "Подходящих кандидатов пока нет. Обращение остаётся активным.", exact=True
            )
        ).to_be_visible(timeout=15000)
        sp.get_by_role("button", name="Зарегистрировать находку", exact=True).click()
        expect(
            sp.get_by_role("heading", name="Новая синтетическая находка", exact=True)
        ).to_be_visible()
        sp.get_by_role("textbox", name="Краткое название", exact=True).fill(
            "Футляр для скрипки " + nonce
        )
        sp.get_by_role("textbox", name="Описание находки для поиска", exact=True).fill(description)
        sp.get_by_label("Дата обнаружения").fill("2026-12-03")
        sp.get_by_label("Станция", exact=True).select_option(
            label="Бульвар Рокоссовского — Сокольническая"
        )
        sp.get_by_role("textbox", name="Место хранения", exact=True).fill(
            "Демо-склад на другой станции"
        )
        secret = "Скрытая синтетическая метка BROWSER-" + nonce
        sp.get_by_role("textbox", name="Контрольные приметы", exact=True).fill(secret)
        with sp.expect_response(
            lambda r: r.url.endswith("/api/staff/items") and r.request.method == "POST"
        ) as event:
            sp.get_by_role("button", name="Зарегистрировать и запустить поиск", exact=True).click()
        assert event.value.status == 201, event.value.text()
        item = event.value.json()
        sp.get_by_role("button", name="Обращения", exact=True).click()
        sp.get_by_role("button", name=late["number"], exact=True).click()
        sp.get_by_role("button", name="Начать проверку " + item["code"], exact=True).wait_for(
            timeout=90000
        )
        sp.get_by_role("button", name="Начать проверку " + item["code"], exact=True).click()
        sp.get_by_role("textbox", name="Результат проверки " + item["code"], exact=True).fill(
            "В синтетическом примере сверены подтверждающие сведения и контрольная метка."
        )
        sp.get_by_role(
            "button", name="Подтвердить принадлежность " + item["code"], exact=True
        ).click()
        sp.get_by_role("button", name="Зарезервировать " + item["code"], exact=True).click()
        sp.get_by_role("button", name="Оформить демо-выдачу " + item["code"], exact=True).click()
        expect(
            ap.get_by_text("Демонстрационная выдача оформлена. Обращение закрыто.", exact=True)
        ).to_be_visible(timeout=15000)
        assert secret not in ap.locator("body").inner_text()
        assert "candidates" not in anna.call("GET", "/api/requests/" + late["id"])
        checks.append("late_item_staff_form_reverse_match_verify_reserve_issue")
        # Reload must retain the saved request and permit reopening it.
        ap.reload()
        ap.wait_for_load_state("networkidle")
        ap.get_by_role("button", name=late["number"], exact=True).click()
        expect(
            ap.get_by_text("Демонстрационная выдача оформлена. Обращение закрыто.", exact=True)
        ).to_be_visible()
        checks.append("reload_saved_request")
        # Pagination is a controlled UI fixture; actual access/lifecycle are tested above.
        pp = ac.new_page()
        watch(pp)
        rows = [
            {
                **fox,
                "id": str(uuid.uuid4()),
                "number": f"R-PAG-{i:03}",
                "description": "Синтетическая строка страницы " + str(i),
            }
            for i in range(51)
        ]

        def paginated(route):
            query = parse_qs(urlparse(route.request.url).query)
            offset = int(query.get("offset", ["0"])[0])
            limit = int(query.get("limit", ["50"])[0])
            route.fulfill(
                status=200,
                json={
                    "items": rows[offset : offset + limit],
                    "total": 51,
                    "offset": offset,
                    "limit": limit,
                },
            )

        pp.route(re.compile(r".*/api/requests(?:\?.*)?$"), paginated)
        pp.goto("http://localhost:18090")
        pp.wait_for_load_state("networkidle")
        expect(pp.get_by_role("button", name="R-PAG-000", exact=True)).to_be_visible()
        pp.get_by_role("button", name="Следующие обращения", exact=True).click()
        expect(pp.get_by_role("button", name="R-PAG-020", exact=True)).to_be_visible()
        pp.get_by_role("button", name="Следующие обращения", exact=True).click()
        expect(pp.get_by_role("button", name="R-PAG-050", exact=True)).to_be_visible()
        pp.get_by_role("button", name="Предыдущие обращения", exact=True).click()
        pp.get_by_role("button", name="Предыдущие обращения", exact=True).click()
        expect(pp.get_by_role("button", name="R-PAG-000", exact=True)).to_be_visible()
        pp.close()
        checks.append("pagination_51_rows_mocked_list_response")
        # Mobile, isolation and a real network failure preserving entered fields.
        mc = browser.new_context(
            locale="ru-RU", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
        )
        mp = mc.new_page()
        watch(mp)
        login(mp, "http://localhost:18090", "ivan")
        assert not mp.get_by_role("button", name=late["number"], exact=True).count()
        assert mp.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        mobile_text = "Синие перчатки с вымышленной нашивкой " + nonce
        mp.get_by_role("textbox", name="Описание потерянной вещи", exact=True).fill(mobile_text)

        def abort_create(route):
            if route.request.method == "POST":
                route.abort("failed")
            else:
                route.continue_()

        mp.route("**/api/requests", abort_create)
        mp.get_by_role("button", name="Отправить обращение", exact=True).click()
        expect(mp.get_by_role("alert")).to_contain_text("Не удалось связаться")
        expect(
            mp.get_by_role("textbox", name="Описание потерянной вещи", exact=True)
        ).to_have_value(mobile_text)
        mp.unroute("**/api/requests", abort_create)
        mp.screenshot(path=str(RUNTIME / "mobile-form-final.png"), full_page=True)
        mobile_req = submit_request(mp)
        mp.get_by_role("button", name="Отменить обращение", exact=True).click()
        mp.get_by_role("button", name="Да, отменить обращение", exact=True).click()
        checks.append("mobile_no_overflow_owner_isolation_network_retry")
        # A session reset is explicit; unsaved drafts are not silently promised back.
        mp.get_by_role("button", name="Новое обращение", exact=True).click()
        mp.get_by_role("textbox", name="Описание потерянной вещи", exact=True).fill(
            "Синтетический черновик перед окончанием сессии"
        )
        mc.clear_cookies()
        mp.get_by_role("button", name="Отправить обращение", exact=True).click()
        expect(mp.get_by_text("Время сессии истекло.", exact=False)).to_be_visible()
        expect(mp.get_by_role("textbox", name="Имя пользователя", exact=True)).to_be_visible()
        checks.append("passenger_expired_session_explicit_draft_reset")
        sp.get_by_role("button", name="Зарегистрировать находку", exact=True).click()
        sp.get_by_role("textbox", name="Краткое название", exact=True).fill(
            "Синтетический черновик"
        )
        sp.get_by_role("textbox", name="Описание находки для поиска", exact=True).fill(
            "Описание синтетической вещи для проверки окончания сессии"
        )
        sp.get_by_role("textbox", name="Контрольные приметы", exact=True).fill(
            "Вымышленная контрольная метка"
        )
        sc.clear_cookies()
        sp.get_by_role("button", name="Зарегистрировать и запустить поиск", exact=True).click()
        expect(sp.get_by_text("Время сессии истекло.", exact=False)).to_be_visible()
        checks.append("staff_expired_session_explicit_draft_reset")
        assert not errors, errors
        assert not bad_responses, bad_responses
        assert not external, external
        browser.close()
    report = {
        "passed": True,
        "checks": checks,
        "page_errors": errors,
        "server_5xx": bad_responses,
        "external_requests": external,
        "request_ids": [fox["id"], late["id"], mobile_req["id"]],
        "created_item_id": item["id"],
    }
    (RUNTIME / "browser-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="msedge")
    main(parser.parse_args().channel)
