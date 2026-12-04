"""All user-facing text lives in app/strings.py, ready for translation."""
import re
import string
from datetime import date, datetime
from pathlib import Path

import pytest

from app import i18n, strings
from app.strings import EN, placeholders, t

APP = Path(__file__).resolve().parent.parent / "app"
SOURCES = {p: p.read_text(encoding="utf-8") for p in APP.rglob("*.py") if p.name != "strings.py"}

# Keys built at run time, e.g. t(f"history.empty_{type_}"), and what they expand to.
DYNAMIC = {
    "admin.bc_audience_": ["all", "active", "test"],
    "history.empty_": ["expense", "income", "transfer"],
    "history.": ["all", "expense", "income", "transfer"],
    "categories.": ["expense", "income"],
    "categories.new_prompt_": ["expense", "income"],
    "error.unknown_category_": ["expense", "income"],
    "error.category_limit_": ["expense", "income"],
    "csv.": ["expense", "income", "transfer"],
    "region.": ["africa", "americas", "asia", "europe", "oceania"],
    "settings.": ["weekly_on", "weekly_off", "monthly_on", "monthly_off"],
    "gate.alert_": ["not_admin", "no_invite"],
    "account.": ["cash", "bank", "card", "mobile_money"],
    "category.": [f"expense.{k}" for k in ("food", "transport", "bills", "shopping", "fun", "other")]
                 + [f"income.{k}" for k in ("salary", "freelance", "business", "gift", "other")],
    "date.": ["today", "yesterday", "other"],
    "recurring.every_": ["weekly", "monthly"],
    "flow.ask_": ["expense", "income"],
    "flow.example_": ["expense", "income"],
    "cmd.": ["start", "help", "settings", "language", "export", "cancel", "announce_languages", "reset_me", "broadcast", "broadcast_test", "broadcasts", "broadcast_cancel", "recap_now", "backup_now", "gate_status", "gate_list",
             "gate_schedule", "gate_stats", "gate_add", "gate_remove", "gate_on", "gate_off", "gate_links", "gate_test"],
}


def used_keys():
    static, dynamic = set(), set()
    for text in SOURCES.values():
        static |= set(re.findall(r"""\bt\(\s*["']([a-z_]+\.[a-z0-9_.]+)["']""", text))
        dynamic |= set(re.findall(r"""\bt\(\s*f["']([a-z_]+\.[a-z0-9_]*)\{""", text))
        # keys chosen inside the call too: t("recap.up" if pct > 0 else "recap.down", ...)
        static |= set(re.findall(r"""["']([a-z_]+\.[a-z0-9_]+)["']""", text)) & EN.keys()
    return static, dynamic


def test_every_key_the_code_uses_exists():
    static, dynamic = used_keys()
    assert len(static) > 250
    assert static - EN.keys() == set()
    assert dynamic <= DYNAMIC.keys(), dynamic - DYNAMIC.keys()
    for prefix in dynamic:
        for suffix in DYNAMIC[prefix]:
            assert prefix + suffix in EN, prefix + suffix


def test_every_key_is_used():
    static, dynamic = used_keys()
    expanded = {p + s for p in dynamic for s in DYNAMIC[p]}
    unused = {k for k in EN.keys() - static - expanded if not k.startswith("app.")}   # app.*: the Mini App's
    assert unused == set(), unused


DUMMY = {"day": date(2026, 11, 23), "since": datetime(2026, 11, 23), "start": datetime(2026, 11, 16),
         "end": datetime(2026, 11, 23), "last": datetime(2026, 11, 22), "rate": 12.0, "size_kb": 3.0, "max": 100}


@pytest.mark.parametrize("key", sorted(EN))
def test_every_text_formats(key):
    values = {name: DUMMY.get(name, f"<{name}>") for name in placeholders(EN[key])}
    text = t(key, **values) if values else t(key)
    assert text and "{" not in text


OTHERS = [code for code in i18n.CODES if code != "en"]


def tags(text):
    return sorted(re.findall(r"</?[a-z]+>", text))


@pytest.mark.parametrize("code", OTHERS)
def test_a_language_file_has_every_key_with_the_same_placeholders_and_formatting(code):
    table = strings.table(code)
    wanted = set(strings.translatable_keys())
    assert wanted - table.keys() == set(), "missing translations"
    assert table.keys() - EN.keys() == set(), "keys English does not have"
    for key, value in table.items():
        assert value.strip() or not EN[key].strip(), key
        list(string.Formatter().parse(value))
        assert placeholders(value) == placeholders(EN[key]), key
        assert tags(value) == tags(EN[key]), key
        values = {name: DUMMY.get(name, "x") for name in placeholders(value)}
        value.format(**values) if "{day" not in value and "{since" not in value and "{start" not in value else None
    # the code relies on these shapes
    assert table["entry.word_logged"] in table["entry.logged"]
    assert table["entry.logged"].startswith("{icon} ")
    assert table["csv.header"].count(",") == EN["csv.header"].count(",")
    assert len(table["bot.description"]) <= 512 and len(table["bot.short_description"]) <= 120
    assert all(len(v) <= 256 for k, v in table.items() if k.startswith("cmd."))
    menu = [v for k, v in table.items() if k.startswith("menu.") and k != "menu.button"]
    assert len(menu) == len(set(menu))


@pytest.mark.parametrize("code", OTHERS)
def test_every_translation_formats_in_its_language(code):
    for key in strings.translatable_keys():
        values = {name: DUMMY.get(name, f"<{name}>") for name in placeholders(EN[key])}
        with i18n.use(code):
            text = t(key, **values) if values else t(key)
        assert text and "{" not in text, key


@pytest.mark.parametrize("code", OTHERS)
def test_a_language_file_has_its_names_numbers_and_words(code):
    loc = i18n.locale(code)
    assert len(loc.MONTHS) == len(loc.MONTHS_SHORT) == 12 and len(loc.DAYS) == len(loc.DAYS_SHORT) == 7
    assert loc.DECIMAL != loc.GROUP
    assert set(loc.CATEGORY_WORDS["expense"]) == {"food", "transport", "bills", "shopping", "fun", "other"}
    assert set(loc.CATEGORY_WORDS["income"]) == {"salary", "freelance", "business", "gift", "other"}
    assert set(loc.ACCOUNT_WORDS) == {"cash", "bank", "card", "mobile_money"}
    assert loc.TODAY_WORDS and loc.YESTERDAY_WORDS


def test_a_missing_or_broken_translation_falls_back_to_english(monkeypatch):
    table = strings.table("es")
    monkeypatch.delitem(table, "menu.help")
    monkeypatch.setitem(table, "accounts.added", "✅ {nombre}")
    assert t("menu.help", lang="es") == EN["menu.help"]
    assert t("accounts.added", lang="es", name="X") == EN["accounts.added"].format(name="X")
    assert t("menu.add", lang="es") == table["menu.add"]


SENDS = re.compile(r"""(?:reply_text|edit_message_text|\.answer|InlineKeyboardButton|KeyboardButton|ValidationError|"""
                   r"""HTTPException\(\s*\d+\s*,\s*detail=\{\s*"error"\s*:)\(?\s*f?(["'])(.*?)\1|"""
                   r"""(?:text|caption)=f?(["'])(.*?)\3""")


MACHINE_CODES = {"not_subscribed"}  # error codes the Mini App reads, never shown as text


def test_no_user_facing_text_is_written_inline():
    """Text handed to Telegram (or to a user as an error) must come from strings.t();
    a literal may only glue pieces together (emoji, punctuation, {values})."""
    offenders = []
    for path, text in SOURCES.items():
        for m in SENDS.finditer(text):
            literal = m.group(2) if m.group(2) is not None else m.group(4)
            words = re.sub(r"\{[^}]*\}|\\n", " ", literal or "")
            if re.search(r"[A-Za-z]{2,}", words) and literal not in MACHINE_CODES:
                offenders.append(f"{path.relative_to(APP)}: {literal!r}")
    assert offenders == []


def test_templates_are_valid_format_strings():
    for key, value in EN.items():
        list(string.Formatter().parse(value))   # raises on a stray { or }
