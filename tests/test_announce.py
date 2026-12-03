"""/announce_languages: admin only, confirmed with a button, once per user."""
import asyncio

import pytest
from telegram.error import BadRequest, Forbidden, TimedOut

from app import config, i18n
from app.bot import announce
from app.db import get_conn, init_db
from app.services import users
from app.strings import EN
from tests.fake_telegram import UID, Harness, run


@pytest.fixture
def db(fresh_db, monkeypatch):
    init_db()
    monkeypatch.setattr(config, "ADMIN_CHAT_ID", 999)
    for user_id in (1, 2, 3, 999):
        users.register_user(user_id)
    users.mark_inactive(3)   # blocked the bot


def to_(h, chat_id):
    return [p for e, p in h.request.calls if e == "sendMessage" and int(p["chat_id"]) == chat_id]


def test_everyone_active_but_the_admin_gets_it_once_in_english(db):
    async def scenario():
        async with Harness() as h:
            with i18n.use("ru"):
                first = await announce.send_all(h.app.bot, rate=1000)
            second = await announce.send_all(h.app.bot, rate=1000)
            assert first["sent"] == 2 and second["sent"] == 0
            assert [len(to_(h, u)) for u in (1, 2, 3, 999)] == [1, 1, 0, 0]
            assert to_(h, 1)[0]["text"] == EN["announce.languages"]
            assert "announce:language" in str(to_(h, 1)[0]["reply_markup"])

    run(scenario())


@pytest.mark.parametrize("error, retried", [(BadRequest("chat not found"), True), (TimedOut(), False),
                                            (Forbidden("blocked"), False)])
def test_only_a_clear_refusal_is_tried_again(db, error, retried):
    class Bot:
        calls = []

        async def send_message(self, chat_id, **kwargs):
            self.calls.append(chat_id)
            if chat_id == 1:
                raise error

    async def scenario():
        bot = Bot()
        await announce.send_all(bot, rate=1000)
        users.register_user(1)        # even if they come back
        bot.calls.clear()
        await announce.send_all(bot, rate=1000)
        assert bot.calls == ([1] if retried or isinstance(error, Forbidden) else [])

    run(scenario())


def test_it_keeps_under_the_rate(db):
    class Bot:
        async def send_message(self, **kwargs):
            pass

    async def scenario():
        loop = asyncio.get_running_loop()
        start = loop.time()
        await announce.send_all(Bot(), rate=10)   # two people, 0.1 s apart
        assert loop.time() - start >= 0.09

    run(scenario())


def test_only_the_admin_can_start_it(db):
    async def scenario():
        async with Harness() as h:           # UID is not the admin
            assert not (await h.text("/announce_languages")).texts
            assert not (await h.tap("announce:send")).texts
            assert users.to_announce(999) == [1, 2, UID]

    run(scenario())


def test_the_admin_previews_then_sends_with_the_button(db, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_CHAT_ID", UID)

    async def scenario():
        async with Harness() as h:
            out = await h.text("/announce_languages")
            assert out.texts[0] == EN["announce.languages"] and "3 people" in out.texts[1]   # 1, 2, 999
            assert len(users.to_announce(UID)) == 3                                          # nothing sent yet
            await h.tap("announce:send")
            for _ in range(100):
                if not announce._running:
                    break
                await asyncio.sleep(0.05)
            assert users.to_announce(UID) == []
            assert "Sent: 3" in to_(h, UID)[-1]["text"]
            out = await h.text("/announce_languages")
            assert out.texts == [EN["admin.announce_nobody"]]

    run(scenario())


def test_the_button_opens_the_language_picker(db):
    async def scenario():
        async with Harness() as h:
            out = await h.tap("announce:language")
            assert out.texts == [EN["lang.choose"]]
            assert {f"lang:{c}" for c in i18n.CODES} == {b["callback_data"] for b in out.buttons()}
            await h.tap("lang:es")
            with get_conn() as conn:
                assert conn.execute("SELECT language FROM user_prefs WHERE user_id = ?", (UID,)).fetchone()[0] == "es"

    run(scenario())
