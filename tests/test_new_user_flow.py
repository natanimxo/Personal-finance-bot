"""A brand-new user: language, currency, timezone, then the channel join screen (only
if the gate is on, in their language), then the welcome with Open App. The same in
the chat and in the Mini App; the gate never shows or checks before step 4."""
import pytest
from fastapi.testclient import TestClient

from app import config, i18n, strings
from app.bot.keyboards import BTN_HISTORY
from app.db import init_db
from app.services import gate, prefs, transactions
from app.web.auth import make_init_data
from app.web.server import create_app, mini_app_url
from tests.fake_telegram import UID, USER, Harness, run
from tests.test_gate import LINKS, ONE, db, three  # noqa: F401  (the `three` fixture and what it needs)
from tests.test_join_browser import ORIGIN, STATIC, STUB, launch

NEWCOMER = 8
ES = strings.table("es")


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "x" * 32)
    monkeypatch.setattr(config, "PUBLIC_URL", "https://example.test")


def is_join_screen(out):
    return any(b.get("callback_data") == "recheck_sub" for i in range(len(out)) for b in out.buttons(i))


def test_the_exact_order_with_the_gate_on(three, web, monkeypatch):
    monkeypatch.setitem(USER, "language_code", "es")

    async def scenario():
        async with Harness(setup=None) as h:
            h.request.member_status = "left"                       # not in the channel at all

            one = await h.text("/start")                           # 1. language
            assert one.texts == ["🌐 Choose your language"]
            assert [b["text"] for b in one.buttons()] == [
                "🇪🇸 Español", "🇬🇧 English", "🇪🇹 አማርኛ", "🇰🇪 Kiswahili", "🇸🇦 العربية", "🇧🇷 Português",
                "🇫🇷 Français", "🇷🇺 Русский"]
            two = await h.tap("ob:lang:es")                        # 2. currency
            assert two.texts[-1] == ES["onboard.currency"]
            three_ = await h.tap("ob:cur:EUR")                     # 3. timezone
            assert ES["onboard.timezone"] in three_.texts
            for out in (one, two, three_, await h.text(BTN_HISTORY)):
                assert not is_join_screen(out)
            assert h.request.member_checks == 0                    # the gate hasn't even looked

            four = await h.tap("tz:z:Europe/Madrid")               # 4. the join screen
            assert four.texts[-1] == ES["gate.text"] and is_join_screen(four)
            assert four.buttons(len(four) - 1)[0]["url"] == LINKS[ONE]
            assert not any(ES["start.welcome"] == x for x in four.texts)

            still = await h.tap("recheck_sub")                     # not joined yet: no welcome
            assert ES["start.welcome"] not in still.texts

            h.request.member_status = "member"
            five = await h.tap("recheck_sub")                      # 5. the welcome
            assert ES["onboard.done"] in five.texts and ES["start.welcome"] in five.texts
            buttons = [b for i in range(len(five)) for b in five.buttons(i)]
            assert {"text": ES["start.open_app"], "web_app": {"url": mini_app_url()}} in buttons
            assert not prefs.welcome_pending(UID)

    run(scenario())


def test_with_the_gate_off_the_welcome_follows_the_timezone(three, web):
    gate.set_on(False)

    async def scenario():
        async with Harness(setup=None) as h:
            h.request.member_status = "left"
            await h.text("/start")
            await h.tap("ob:lang:en")
            await h.tap("ob:cur:USD")
            out = await h.tap("tz:z:UTC")
            assert strings.EN["start.welcome"] in out.texts and not is_join_screen(out)

    run(scenario())


def test_old_buttons_cannot_jump_ahead(three):
    async def scenario():
        async with Harness(setup=None) as h:
            h.request.member_status = "left"
            for data in ("ob:cur:USD", "tz:z:UTC"):
                out = await h.tap(data)
                assert out.texts == ["🌐 Choose your language"], data
            assert not (await h.tap("recheck_sub")).texts and h.request.member_checks == 0
            await h.tap("ob:lang:en")
            out = await h.tap("tz:z:UTC")
            assert out.texts == [strings.EN["onboard.currency"]]
            assert prefs.get_prefs(UID)["timezone"] is None

    run(scenario())


def test_existing_users_are_not_asked(db, monkeypatch):
    async def scenario():
        async with Harness() as h:                  # currency and timezone, no language chosen
            out = await h.text("/start")
            assert "🌐 Choose your language" not in out.texts and strings.EN["start.welcome"] in out.texts

    run(scenario())


def test_reset_me_clears_setup_and_keeps_data(db, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_CHAT_ID", UID)

    async def scenario():
        async with Harness() as h:
            prefs.set_language(UID, "fr")
            await h.text("500 food lunch")
            await h.text("/reset_me")
            assert prefs.get_prefs(UID)["currency"] is None and prefs.chosen_language(UID) is None
            assert prefs.setup_step(UID) == "language"
            assert len(transactions.list_recent(UID)) == 1
            out = await h.text("/start")
            assert out.texts == ["🌐 Choose your language"]

    run(scenario())


def test_reset_me_is_only_for_the_admin(db):
    async def scenario():
        async with Harness() as h:
            out = await h.text("/reset_me")
            assert not out.texts and prefs.is_onboarded(UID)

    run(scenario())


# --- the Mini App ---------------------------------------------------------------------------------
def head(language="es"):
    return {"Authorization": "tma " + make_init_data({"id": NEWCOMER, "language_code": language}, config.BOT_TOKEN)}


def test_the_api_asks_in_order_and_gates_only_afterwards(three, web):
    harness = Harness()
    with TestClient(create_app(application=harness.app)) as client:
        harness.request.member_status = "left"

        def me():
            return client.get("/api/me", headers=head())

        def put(**body):
            assert client.put("/api/settings", headers=head(), json=body).status_code == 200

        setup = me().json()["setup"]
        assert setup["step"] == "language" and setup["prompt"] == "🌐 Choose your language"
        assert [x["code"] for x in setup["languages"]][0] == "es" and len(setup["languages"]) == 8
        put(language="ar")
        assert me().json()["setup"]["step"] == "currency" and me().json()["lang"] == "ar"
        put(currency="EUR")
        assert me().json()["setup"]["step"] == "timezone"
        assert harness.request.member_checks == 0
        put(timezone="Europe/Madrid")

        refused = me()                                              # step 4, in the chosen language
        assert refused.status_code == 403 and refused.json()["detail"]["lang"] == "ar"
        assert client.get("/api/summary", headers=head()).status_code == 403

        harness.request.member_status = "member"
        welcome = me().json()                                       # step 5
        assert welcome["setup"] is None and welcome["welcome"]["button"] == strings.table("ar")["start.open_app"]
        assert "<" not in welcome["welcome"]["text"]
        assert client.post("/api/welcomed", headers=head()).status_code == 200
        assert me().json()["welcome"] is None


def test_the_mini_app_screens_in_order(three, web):
    sync_api = pytest.importorskip("playwright.sync_api")
    harness = Harness()
    init = make_init_data({"id": NEWCOMER, "language_code": "es"}, config.BOT_TOKEN)
    stub = STUB.replace("__MISSING__", "[]").replace('"signed-by-the-test"', __import__("json").dumps(init))
    with TestClient(create_app(application=harness.app)) as client, sync_api.sync_playwright() as p:
        harness.request.member_status = "left"

        def serve(route):
            request = route.request
            path = request.url[len(ORIGIN):] or "/"
            if request.url.startswith("https://telegram.org/"):
                return route.fulfill(status=200, content_type="text/javascript", body=stub)
            if path.startswith("/api/"):
                r = client.request(request.method, path, content=request.post_data,
                                   headers={k: v for k, v in request.headers.items()
                                            if k in ("authorization", "content-type")})
                return route.fulfill(status=r.status_code, content_type="application/json", body=r.content)
            file = STATIC / ("index.html" if path.split("?")[0] == "/" else path.split("?")[0].lstrip("/"))
            if not file.is_file():
                return route.fulfill(status=404, body="")
            types = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}
            return route.fulfill(status=200, content_type=types.get(file.suffix, "application/octet-stream"),
                                 body=file.read_bytes())

        browser = launch(p)
        try:
            context = browser.new_context(viewport={"width": 360, "height": 740})
            context.route("**/*", serve)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            shots = __import__("os").environ.get("JOIN_SHOTS")

            def shot(name):
                if shots:
                    page.screenshot(path=f"{shots}/setup-{name}.png")

            page.goto(ORIGIN + "/")
            page.wait_for_selector("[data-lang]")                    # 1
            assert page.inner_text(".state.setup h1") == "🌐 Choose your language"
            assert page.locator("[data-lang]").first.inner_text() == "🇪🇸 Español"
            shot("1")
            page.click('[data-lang="ar"]')
            page.wait_for_selector("[data-currency]")                # 2
            assert page.evaluate("document.documentElement.dir") == "rtl"
            shot("2")
            page.click('[data-currency="EUR"]')
            page.wait_for_selector('[data-save="timezone"]')         # 3
            assert harness.request.member_checks == 0
            shot("3")
            page.click('[data-save="timezone"]')
            page.wait_for_selector(".state.join")                    # 4
            assert page.inner_text(".state.join h1") == strings.table("ar")["gate.app_title"]
            shot("4")
            harness.request.member_status = "member"
            page.click(".state.join .btn.secondary")
            page.wait_for_selector(".state.welcome")                 # 5
            shot("5")
            page.click(".state.welcome .btn")
            page.wait_for_selector(".stats")
            assert errors == []
        finally:
            browser.close()
