"""A real-browser test of the Mini App's join screen: tapping Join must call
Telegram.WebApp.openTelegramLink with the channel's stored invite link (then openLink, then
window.open, if the earlier ones are missing). The link comes from the real server-side code
(join_details); the page is the real index.html / app.js, with Telegram's script and the API
stubbed in the browser. Skipped when Playwright or a browser isn't installed (for example in
the Docker build, where the rest of the suite runs)."""
import json
import os
from pathlib import Path

import pytest

from app import config
from app.bot import membership
from app.services import gate
from tests.fake_telegram import Harness, run
from tests.test_gate import LINKS, ONE, db, three  # noqa: F401  (the `three` fixture and what it needs)

pytest.importorskip("playwright.sync_api")
STATIC = Path(__file__).resolve().parent.parent / "app" / "web" / "static"
ORIGIN = "http://mini-app.test"

# A Telegram.WebApp that does nothing, but records which way a link was opened.
STUB = """
(() => {
  const opened = (window.__opened = []);
  const noop = () => {};
  const missing = __MISSING__;
  const loose = (obj) => new Proxy(obj, { get: (t, k) => (k in t ? t[k] : missing.includes(k) ? undefined : noop) });
  const app = {
    initData: "signed-by-the-test", platform: "ios", version: "8.0", colorScheme: "light", themeParams: {},
    initDataUnsafe: { user: { id: 8, first_name: "Sam" } },
    MainButton: loose({}), BackButton: loose({}), HapticFeedback: loose({}),
    openTelegramLink: (u) => opened.push(["openTelegramLink", u]),
    openLink: (u) => opened.push(["openLink", u]),
  };
  for (const name of missing) delete app[name];
  window.Telegram = { WebApp: loose(app) };
  window.open = (u) => { opened.push(["window.open", u]); return null; };
})();
"""


def launch(p):
    for options in ({"channel": "chrome"}, {"channel": "msedge"}, {}):
        try:
            return p.chromium.launch(headless=True, **options)
        except Exception:
            continue
    pytest.skip("no browser available for Playwright")


def join_screen_details():
    async def scenario():
        async with Harness() as h:
            h.request.member_status = "left"
            return await membership.join_details(h.app.bot, 8, gate.current())

    return run(scenario())


def open_join_screen(browser, details, missing):
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()

    def serve(route):
        url = route.request.url
        path = url[len(ORIGIN):].split("?")[0] or "/"
        if url.startswith("https://telegram.org/"):
            return route.fulfill(status=200, content_type="text/javascript", body=STUB.replace("__MISSING__", json.dumps(missing)))
        if path.startswith("/api/"):
            return route.fulfill(status=403, content_type="application/json",
                                 body=json.dumps({"detail": {"error": "not_subscribed", **details}}))
        name = "index.html" if path == "/" else path.lstrip("/")
        file = STATIC / name
        if not file.is_file():
            return route.fulfill(status=404, body="")
        types = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}
        return route.fulfill(status=200, content_type=types.get(file.suffix, "application/octet-stream"),
                             body=file.read_bytes())

    context.route("**/*", serve)
    page.goto(ORIGIN + "/")
    page.wait_for_selector(".state.join .btn")
    return context, page


@pytest.mark.parametrize("missing, expected", [
    ([], "openTelegramLink"),
    (["openTelegramLink"], "openLink"),
    (["openTelegramLink", "openLink"], "window.open"),
])
def test_tapping_join_opens_the_stored_link(three, missing, expected):
    from playwright.sync_api import sync_playwright

    details = join_screen_details()
    assert details["join_link"] == LINKS[ONE]                   # the stored link, straight from the server code
    with sync_playwright() as p:
        browser = launch(p)
        try:
            context, page = open_join_screen(browser, details, missing)
            assert page.inner_text(".state.join .btn") == details["join_button"]
            page.click(".state.join .btn")
            assert page.evaluate("window.__opened") == [[expected, LINKS[ONE]]]
            context.close()
        finally:
            browser.close()
