"""Languages: choosing one, what changes with it, and what never does."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import config, i18n, strings
from app.bot import commands
from app.services import accounts, categories, money, prefs, quick_entry, transactions, validation
from app.strings import t
from app.web.auth import make_init_data
from app.web.server import create_app
from tests.fake_telegram import UID, USER, Harness, run

OTHERS = [c for c in i18n.CODES if c != "en"]


@pytest.fixture
def db(fresh_db):
    from app.db import init_db
    init_db()


@pytest.fixture(autouse=True)
def english_afterwards():
    with i18n.use("en"):
        yield


def test_telegram_language_codes_are_detected():
    assert [i18n.detect(c) for c in ("pt-br", "en-GB", "AR", "ru", "de", "", None)] == \
        ["pt", "en", "ar", "ru", "en", "en", "en"]


def test_numbers_and_dates_follow_the_language():
    assert [i18n.number(150050, c) for c in ("en", "es", "fr", "ru")] == \
        ["1,500.50", "1.500,50", "1 500,50", "1 500,50"]
    with i18n.use("es"):
        assert money.fmt(150000, "EUR") == "EUR 1.500"
        assert t("summary.header", title="x", since=date(2026, 11, 23)).endswith("(desde lun 23 nov)")


@pytest.mark.parametrize("code,text", [("es", "12,50"), ("pt", "12,50"), ("fr", "12,50"), ("ru", "12,50"),
                                       ("en", "12.50"), ("es", "12.50"), ("ar", "12.50")])
def test_the_languages_own_decimal_mark_is_read(code, text):
    with i18n.use(code):
        assert validation.parse_amount_minor(text) == 1250


def test_grouped_numbers_in_a_comma_language():
    with i18n.use("es"):
        assert validation.parse_amount_minor("1.500,00") == 150000
        assert validation.parse_amount_minor("1.500") == 150000
    assert validation.parse_amount_minor("1,500") == 150000


@pytest.mark.parametrize("code", OTHERS)
def test_quick_entry_understands_the_language_and_english(code, fresh_db):
    from app.db import init_db
    init_db()
    prefs.set_prefs(UID, "USD", timezone="UTC")
    prefs.set_language(UID, code)
    loc = i18n.locale(code)
    for word in (loc.CATEGORY_WORDS["expense"]["food"][0], "food",
                 t("category.expense.food").split(" ", 1)[1].lower()):
        parsed = quick_entry.parse(f"500 {word}", quick_entry.user_categories(UID), quick_entry.user_accounts(UID))
        assert (parsed.type, parsed.category) == ("expense", "food"), word
    word = loc.CATEGORY_WORDS["income"]["salary"][0]
    parsed = quick_entry.parse(f"+500 {word} {loc.YESTERDAY_WORDS[0]}",
                               quick_entry.user_categories(UID), quick_entry.user_accounts(UID))
    assert (parsed.type, parsed.category, parsed.day is not None) == ("income", "salary", True)


def test_default_names_are_translated_and_typed_names_never(fresh_db):
    from app.db import init_db
    init_db()
    prefs.set_prefs(UID, "USD", timezone="UTC")
    accounts.ensure_accounts(UID)
    categories.rename_category(UID, "expense", "fun", "Fun money")   # the user's own words
    prefs.set_language(UID, "es")
    names = dict(categories.choices(UID, "expense"))
    assert names["food"] == "🍔 Comida" and names["fun"] == "Fun money"
    assert dict(accounts.choices(UID))["cash"] == "💵 Efectivo"
    prefs.set_language(UID, "en")
    assert dict(categories.choices(UID, "expense"))["food"] == "🍔 Food"
    assert dict(accounts.choices(UID))["cash"] == "💵 Cash"


def test_a_new_user_gets_the_detected_language_marked_and_then_everything_in_it(db, monkeypatch):
    monkeypatch.setitem(USER, "language_code", "es")

    async def scenario():
        async with Harness(setup=None) as h:
            out = await h.text("/start")
            assert "¿Qué idioma prefieres?" in out.texts[0]
            marked = [b["text"] for b in out.buttons() if "Español" in b["text"]]
            assert marked and marked[0] != f"{i18n.FLAGS['es']} Español"   # highlighted
            out = await h.tap("ob:lang:es")
            assert "¿Qué moneda usas?" in out.texts[-1]
            await h.tap("ob:cur:EUR")
            await h.tap("tz:z:Europe/Madrid")
            assert prefs.chosen_language(UID) == "es"
            out = await h.text("500 comida almuerzo")
            assert "Anotado" in out.texts[0] and "Comida" in out.texts[0] and "EUR 500" in out.texts[0]
            assert transactions.list_recent(UID)[0]["category"] == "food"
            out = await h.text(strings.EN["menu.history"])          # an old keyboard still works
            assert "lo más nuevo primero" in out.texts[0]
            with i18n.use("es"):
                button = t("menu.history")
            out = await h.text(button)
            assert "lo más nuevo primero" in out.texts[0]

    run(scenario())


@pytest.mark.parametrize("code", OTHERS)
def test_language_command_and_the_main_screens(db, code):
    async def scenario():
        async with Harness() as h:
            out = await h.text("/language")
            assert {f"lang:{c}" for c in i18n.CODES} <= {b["callback_data"] for b in out.buttons()}
            await h.tap(f"lang:{code}")
            assert prefs.chosen_language(UID) == code
            table = strings.table(code)
            await h.text("500 food")
            for key in ("menu.history", "menu.summary", "menu.budgets", "menu.accounts", "menu.help",
                        "menu.settings", "menu.add", "menu.cancel"):
                assert (await h.text(table[key])).texts, key     # the fake also checks the HTML
            assert (await h.text("/help")).texts

    run(scenario())


def test_existing_users_stay_in_english_until_they_choose(db, monkeypatch):
    monkeypatch.setitem(USER, "language_code", "ru")

    async def scenario():
        async with Harness() as h:                  # already set up
            return (await h.text("/help")).texts[0]

    assert "How Wallet Buddy works" in run(scenario())


def test_the_bot_profile_and_commands_are_set_per_language(db):
    async def scenario():
        async with Harness() as h:
            await commands.set_profile(h.app.bot)
            await commands.set_profile(h.app.bot)          # nothing changed: nothing is sent again
            sets = [p for e, p in h.request.calls if e == "setMyDescription"]
            assert len(sets) == len(i18n.CODES)
            assert h.request.descriptions["es"] == strings.table("es")["bot.description"]
            assert h.request.short_descriptions[""] == strings.EN["bot.short_description"]

    run(scenario())


def headers(language_code=None):
    user = {"id": UID, "first_name": "Ann"}
    if language_code:
        user["language_code"] = language_code
    return {"Authorization": "tma " + make_init_data(user, config.BOT_TOKEN)}


@pytest.fixture
def api(fresh_db, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "s3cret-" + "x" * 30)
    monkeypatch.setattr(config, "PUBLIC_URL", "https://example.test")
    harness = Harness()
    with TestClient(create_app(application=harness.app)) as client:
        yield client


def test_the_app_gets_its_strings_direction_and_separators(api):
    body = api.get("/api/strings", params={"lang": "ar-EG"}).json()
    assert (body["lang"], body["dir"]) == ("ar", "rtl")
    assert body["strings"]["tab_home"] == strings.table("ar")["app.tab_home"]
    assert [x["code"] for x in body["languages"]] == list(i18n.CODES)

    me = api.get("/api/me", headers=headers("fr")).json()          # new user: detected
    assert (me["lang"], me["dir"], me["decimal"]) == ("fr", "ltr", ",")


def test_the_app_changes_the_language_and_errors_follow(api):
    prefs.set_prefs(UID, "KES", timezone="UTC")
    assert api.get("/api/me", headers=headers("fr")).json()["lang"] == "en"     # existing user
    assert api.put("/api/settings", headers=headers(), json={"language": "ru"}).status_code == 200
    assert prefs.chosen_language(UID) == "ru"
    me = api.get("/api/me", headers=headers()).json()
    assert me["lang"] == "ru" and "Еда" in json.dumps(me, ensure_ascii=False)
    bad = api.put("/api/settings", headers=headers(), json={"language": "xx"})
    assert bad.status_code == 422


def test_the_review_document_is_up_to_date():
    from pathlib import Path

    from scripts.translations_doc import OUT, build

    assert Path(OUT).read_text(encoding="utf-8") == build(), "run: python scripts/translations_doc.py"
