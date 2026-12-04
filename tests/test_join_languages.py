"""The channel join screen in every language: the bot's message and button, and the
Mini App's screen in a real browser (skipped without Playwright), right to left in
Arabic, with a Join button that goes through Telegram.WebApp.openTelegramLink."""
import json

import pytest
from fastapi.testclient import TestClient

from app import config, i18n, strings
from app.services import prefs
from app.web.auth import make_init_data
from app.web.server import create_app
from tests.fake_telegram import UID, USER, Harness, run
from tests.test_gate import LINKS, ONE, db, three  # noqa: F401  (the `three` fixture and what it needs)
from tests.test_join_browser import ORIGIN, STATIC, STUB, launch

NEWCOMER = 8


@pytest.mark.parametrize("code", i18n.CODES)
def test_the_bot_join_screen(three, monkeypatch, code):
    monkeypatch.setitem(USER, "language_code", code)
    table = strings.table(code)

    prefs.set_prefs(UID, "KES", timezone="UTC")
    prefs.set_language(UID, code)

    async def scenario():
        async with Harness() as h:
            h.request.member_status = "left"
            return await h.text("/start")

    out = run(scenario())
    join, joined = out.buttons()
    assert out.texts == [table["gate.text"]]
    assert join == {"text": table["gate.join"].format(name=f"Title of {ONE}"), "url": LINKS[ONE]}
    assert joined == {"text": table["gate.subscribed"], "callback_data": "recheck_sub"}


def app_responses(monkeypatch, code):
    """What the real server answers a Mini App user who isn't in the channel."""
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "x" * 32)
    monkeypatch.setattr(config, "PUBLIC_URL", "https://example.test")
    harness = Harness()
    prefs.set_prefs(NEWCOMER, "KES", timezone="UTC")
    prefs.set_language(NEWCOMER, code)
    init = make_init_data({"id": NEWCOMER, "language_code": code}, config.BOT_TOKEN)
    with TestClient(create_app(application=harness.app)) as client:
        harness.request.member_status = "left"
        me = client.get("/api/me", headers={"Authorization": "tma " + init})
        texts = client.get(f"/api/strings?lang={code}")
    assert me.status_code == 403
    return init, texts.json(), me.json()


@pytest.mark.parametrize("code", i18n.CODES)
def test_the_mini_app_join_screen(three, monkeypatch, tmp_path, code):
    sync_api = pytest.importorskip("playwright.sync_api")
    init, texts, refused = app_responses(monkeypatch, code)
    table = strings.table(code)
    assert refused["detail"]["join_link"] == LINKS[ONE] and refused["detail"]["lang"] == code
    stub = STUB.replace("__MISSING__", "[]").replace('"signed-by-the-test"', json.dumps(init))

    def serve(route):
        url = route.request.url
        path = url[len(ORIGIN):].split("?")[0] or "/"
        if url.startswith("https://telegram.org/"):
            return route.fulfill(status=200, content_type="text/javascript", body=stub)
        if path == "/api/strings":
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(texts))
        if path.startswith("/api/"):
            return route.fulfill(status=403, content_type="application/json", body=json.dumps(refused))
        file = STATIC / ("index.html" if path == "/" else path.lstrip("/"))
        if not file.is_file():
            return route.fulfill(status=404, body="")
        types = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}
        return route.fulfill(status=200, content_type=types.get(file.suffix, "application/octet-stream"),
                             body=file.read_bytes())

    with sync_api.sync_playwright() as p:
        browser = launch(p)
        try:
            context = browser.new_context(viewport={"width": 360, "height": 740})
            context.route("**/*", serve)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(ORIGIN + "/")
            page.wait_for_selector(".state.join .btn")
            assert page.evaluate("document.documentElement.dir") == ("rtl" if code == "ar" else "ltr")
            assert page.inner_text(".state.join h1") == table["gate.app_title"]
            assert page.inner_text(".state.join p >> nth=0") == table["gate.app_body"]
            button = page.locator(".state.join .btn").first
            assert button.inner_text() == table["gate.join"].format(name=f"Title of {ONE}")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            button.click()
            assert page.evaluate("window.__opened") == [["openTelegramLink", LINKS[ONE]]]
            assert errors == []
            shots = __import__("os").environ.get("JOIN_SHOTS")
            page.screenshot(path=f"{shots or tmp_path}/join-{code}.png")
        finally:
            browser.close()
