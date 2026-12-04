"""Broadcasts: nothing without a confirmation, once per user, resumable, opt-out,
blocked users, tracked link, scheduling, cancel."""
import asyncio
import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from telegram.error import BadRequest, Forbidden, TimedOut

from app import config, strings
from app.bot import broadcast
from app.bot.broadcast_ui import parse_button, parse_when
from app.db import get_conn, init_db
from app.services import broadcasts, prefs, transactions, users
from app.web.server import create_app
from tests.fake_telegram import CHAT, UID, USER, Harness, run


@pytest.fixture
def db(fresh_db, monkeypatch):
    init_db()
    monkeypatch.setattr(config, "ADMIN_CHAT_ID", UID)
    monkeypatch.setattr(config, "PUBLIC_URL", "https://example.test")
    for user_id in (UID, 1, 2, 3, 4):
        users.register_user(user_id)
        users.seen(user_id, datetime.now(timezone.utc).date().isoformat())
    prefs.set_language(2, "es")
    prefs.set_news(3, False)          # opted out
    users.mark_inactive(4)            # blocked the bot earlier
    users.seen(1, "2020-01-01")


async def reply_command(h, command="/broadcast", **content):
    """The admin replies to an earlier message of theirs with a command."""
    n = h._next()
    original = {"message_id": 500, "date": 0, "chat": CHAT, "from": USER, **(content or {"text": "500 big news"})}
    return await h._process({"update_id": n, "message": {
        "message_id": 1000 + n, "date": 0, "chat": CHAT, "from": USER, "text": command, "reply_to_message": original,
        "entities": [{"type": "bot_command", "offset": 0, "length": len(command.split()[0])}]}})


def copies(h, chat_id=None):
    return [p for e, p in h.request.calls if e == "copyMessage" and (chat_id is None or int(p["chat_id"]) == chat_id)]


def confirmed(audience="all", **fields):
    bid = broadcasts.create(UID, 500, "hello", audience)
    if fields:
        broadcasts.update_draft(bid, **fields)
    broadcasts.schedule(bid)
    return bid


async def settle():
    for _ in range(100):
        await asyncio.sleep(0.02)
        if not broadcast._lock.locked() and broadcasts.next_to_send() is None:
            return


def test_the_whole_flow_and_nothing_before_the_last_tap(db):
    async def scenario():
        async with Harness() as h:
            out = await reply_command(h)
            assert strings.EN["admin.bc_preview"] in out.texts and strings.EN["admin.bc_who"] in out.texts
            assert [int(p["chat_id"]) for p in copies(h)] == [UID]                 # the preview only
            await h.tap("bc:1:aud:all")
            out = await h.text("Open the app | t.me/Wallet_buddy_bot")             # not logged as an expense
            assert "2 people will receive it (1 opted out" in out.texts[-1].replace("<b>All users</b>: ", "")
            markup = copies(h, UID)[-1]["reply_markup"]
            assert "https://t.me/Wallet_buddy_bot" in str(markup)
            out = await h.tap("bc:1:ok")
            assert strings.EN["admin.bc_now_button"] in str(out.buttons())
            assert not copies(h, 1) and broadcasts.get(1)["status"] == "draft"
            await h.tap("bc:1:now")
            await settle()
            assert [len(copies(h, u)) for u in (1, 2, 3, 4)] == [1, 1, 0, 0]
            assert broadcasts.numbers(1) == {"sent": 2, "blocked": 0, "failed": 0, "skipped": 1, "left": 0,
                                             "clicked": 0}
            assert "Sent 2 · blocked 0 · failed 0 · opted out 1" in h.request.sent[-1][1]["text"]
            await h.tap("bc:1:now")                                                # an old button
            await broadcast.send_batch(h.app.bot, rate=1000)
            assert len(copies(h, 1)) == 1
            assert transactions.list_recent(UID) == []
            listed = await h.text("/broadcasts")
            assert "#1" in listed.texts[0] and "Sent 2" in listed.texts[0]

    run(scenario())


def test_send_me_the_message_when_there_is_no_reply(db):
    async def scenario():
        async with Harness() as h:
            out = await h.text("/broadcast")
            assert out.texts == [strings.EN["admin.bc_send_me"]]
            out = await h.text("500 off today")
            assert strings.EN["admin.bc_who"] in out.texts and transactions.list_recent(UID) == []

    run(scenario())


def test_cancel_before_confirming(db):
    async def scenario():
        async with Harness() as h:
            await reply_command(h)
            await h.tap("bc:1:cancel")
            await h.tap("bc:1:aud:all")
            await h.tap("bc:1:now")
            await broadcast.send_batch(h.app.bot, rate=1000)
            assert [int(p["chat_id"]) for p in copies(h)] == [UID]

    run(scenario())


def test_only_the_admin(db, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_CHAT_ID", 999)
    confirmed_id = broadcasts.create(999, 500, "x", "all")

    async def scenario():
        async with Harness() as h:
            for command in ("/broadcast", "/broadcast_test"):
                assert not (await reply_command(h, command)).texts
            for command in ("/broadcasts", "/broadcast_cancel"):
                assert not (await h.text(command)).texts
            await h.tap(f"bc:{confirmed_id}:now")
            assert broadcasts.get(confirmed_id)["status"] == "draft" and not copies(h)

    run(scenario())


def test_a_test_goes_to_the_admin_only(db):
    async def scenario():
        async with Harness() as h:
            await reply_command(h, "/broadcast_test Join | https://example.com/x")
            await settle()
            assert [int(p["chat_id"]) for p in copies(h)] == [UID]
            assert "https://example.test/b/1/" in str(copies(h)[0]["reply_markup"])

    run(scenario())


@pytest.mark.parametrize("audience, fields, expected", [
    ("all", {}, [1, 2]), ("active", {}, [2]), ("lang", {"languages": "es"}, [2]),
    ("lang", {"languages": "en,fr"}, [1])])
def test_audiences(db, audience, fields, expected):
    bid = confirmed(audience, **fields)
    broadcasts.start(bid, UID)
    assert [u for u, _ in broadcasts.pending(bid, 100)] == expected


class Bot:
    def __init__(self, errors=None):
        self.got, self.errors = [], errors or {}

    async def copy_message(self, chat_id, **kwargs):
        if chat_id in self.errors:
            raise self.errors[chat_id]
        self.got.append(chat_id)

    async def send_message(self, **kwargs):
        pass


def test_a_restart_resumes_and_never_repeats(db):
    bid = confirmed()
    run(broadcast.send_batch(Bot(), rate=1000, batch=1))       # one of two, then the process stops
    assert broadcasts.get(bid)["status"] == "sending"
    second = Bot()
    run(broadcast.send_batch(second, rate=1000))
    assert second.got == [2] and broadcasts.numbers(bid)["sent"] == 2
    assert broadcasts.get(bid)["status"] == "done"


def test_a_recipient_caught_mid_send_by_a_restart_is_not_sent_again(db):
    bid = confirmed()
    broadcasts.start(bid, UID)
    assert broadcasts.claim(bid, 1) == "send"                  # ...and the process dies here
    bot = Bot()
    run(broadcast.send_batch(bot, rate=1000))
    assert bot.got == [2] and broadcasts.numbers(bid)["failed"] == 1


def test_blocked_and_failed(db):
    bid = confirmed()
    run(broadcast.send_batch(Bot({1: Forbidden("blocked"), 2: TimedOut()}), rate=1000))
    n = broadcasts.numbers(bid)
    assert (n["blocked"], n["failed"], n["sent"]) == (1, 1, 0) and not users.is_active(1)


def test_a_deleted_original_stops_the_broadcast(db):
    bid = confirmed()
    run(broadcast.send_batch(Bot({1: BadRequest("Message to copy not found")}), rate=1000))
    assert broadcasts.get(bid)["status"] == "failed" and broadcasts.numbers(bid)["sent"] == 0


def test_opting_out_while_it_is_being_sent(db):
    bid = confirmed()
    broadcasts.start(bid, UID)
    prefs.set_news(2, False)
    bot = Bot()
    run(broadcast.send_batch(bot, rate=1000))
    assert bot.got == [1] and broadcasts.numbers(bid)["skipped"] == 2


def test_it_keeps_under_the_rate(db):
    confirmed()

    async def scenario():
        loop = asyncio.get_running_loop()
        start = loop.time()
        await broadcast.send_batch(Bot(), rate=10)
        assert loop.time() - start >= 0.09

    run(scenario())
    assert broadcast.RATE <= 25


def test_cancel_stops_one_in_progress(db):
    bid = confirmed()
    run(broadcast.send_batch(Bot(), rate=1000, batch=1))

    async def scenario():
        async with Harness() as h:
            out = await h.text("/broadcast_cancel")
            assert "stopped" in out.texts[0] and "Sent 1" in out.texts[0] and "left 1" in out.texts[0]
            await broadcast.send_batch(h.app.bot, rate=1000)
            assert not copies(h) and broadcasts.get(bid)["status"] == "cancelled"

    run(scenario())


def test_scheduling_in_the_admins_timezone(db):
    prefs.set_prefs(UID, "KES", timezone="Africa/Nairobi")

    async def scenario():
        async with Harness() as h:
            await reply_command(h)
            await h.tap("bc:1:aud:all")
            await h.tap("bc:1:nobtn")
            await h.tap("bc:1:ok")
            out = await h.tap("bc:1:sched")
            assert "Africa/Nairobi" in out.texts[-1]
            assert "future" in (await h.text("yesterday")).texts[0]
            out = await h.text("2099-01-02 09:30")
            assert "2099-01-02 09:30" in out.texts[0]
            assert broadcasts.get(1)["send_at"] == "2099-01-02T06:30:00"       # UTC
            await broadcast.send_batch(h.app.bot, rate=1000)
            assert not copies(h, 1)                                            # not due yet
            with get_conn() as conn:
                conn.execute("UPDATE broadcasts SET send_at = '2000-01-01T00:00:00'")
            await broadcast.send_batch(h.app.bot, rate=1000)
            assert len(copies(h, 1)) == 1

    run(scenario())


def test_reading_times_and_buttons():
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)      # 15:00 in Nairobi
    zone = "Africa/Nairobi"
    assert parse_when("16:00", zone, now).strftime("%d %H:%M") == "04 16:00"
    assert parse_when("14:00", zone, now).strftime("%d %H:%M") == "05 14:00"
    assert parse_when("tomorrow 09:00", zone, now).strftime("%d %H:%M") == "05 09:00"
    for bad in ("today 14:00", "2026-12-01 09:00", "25:00", "soon", ""):
        assert parse_when(bad, zone, now) is None, bad
    assert parse_button("Go | t.me/x") == ("Go", "https://t.me/x")
    for bad in ("Go", "| https://a.com", "Go | javascript:alert(1)", "Go | nonsense", "x" * 65 + " | https://a.com"):
        assert parse_button(bad) is None, bad


def test_the_tracked_link(db, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "x" * 32)
    bid = confirmed(button_text="Go", button_url="https://example.com/offer")
    broadcasts.start(bid, UID)
    (_, token), (_, other) = broadcasts.pending(bid, 2)
    assert token != other
    harness = Harness()
    with TestClient(create_app(application=harness.app)) as client:
        for _ in range(2):                                      # counted once per person
            r = client.get(f"/b/{bid}/{token}", follow_redirects=False)
            assert r.status_code == 302 and r.headers["location"] == "https://example.com/offer"
        assert client.get(f"/b/{bid}/wrong", follow_redirects=False).status_code == 404
        assert client.get(f"/b/999/{token}", follow_redirects=False).status_code == 404
    assert broadcasts.numbers(bid)["clicked"] == 1


def test_the_news_switch_in_settings_and_the_app(db, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "x" * 32)

    async def scenario():
        async with Harness() as h:
            out = await h.text("/settings")
            assert "📢 News & offers: On" in str([b["text"] for b in out.buttons()])
            out = await h.tap("set:news")
            assert not prefs.news_enabled(UID)
            assert "📢 News & offers: Off" in str([b["text"] for b in out.buttons()])

    run(scenario())
    from app.web.auth import make_init_data

    prefs.set_prefs(UID, "KES", timezone="UTC")
    harness = Harness()
    head = {"Authorization": "tma " + make_init_data({"id": UID}, config.BOT_TOKEN)}
    with TestClient(create_app(application=harness.app)) as client:
        assert client.get("/api/me", headers=head).json()["settings"]["news_enabled"] is False
        r = client.put("/api/settings", headers=head, json={"news_enabled": True})
        assert r.json()["settings"]["news_enabled"] is True and prefs.news_enabled(UID)
    prefs.set_news(UID, False)
    assert UID not in users.to_announce(999)


def test_activity_is_noted_by_day(db):
    users.seen(UID, "2020-01-01")

    async def scenario():
        async with Harness() as h:
            await h.text("/help")

    run(scenario())
    with get_conn() as conn:
        day = conn.execute("SELECT last_seen_at FROM users WHERE user_id = ?", (UID,)).fetchone()[0]
    assert day == datetime.now(timezone.utc).date().isoformat()
