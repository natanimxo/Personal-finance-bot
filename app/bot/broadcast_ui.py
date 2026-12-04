"""The admin's broadcast commands.

/broadcast (as a reply to a message): preview, who, optional link button, count,
Confirm, then send now or schedule. Nothing leaves before that last tap.
/broadcast_test sends it to the admin only. /broadcasts lists them and
/broadcast_cancel stops one.

What is being asked for in the chat (a message, a button, a time) is kept in
user_data["broadcast"]; it is read before every other handler (see onboarding.gate)
so a typed answer is never logged as an expense.
"""
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from app import config, i18n
from app.bot import broadcast
from app.bot.handlers import is_admin
from app.bot.keyboards import ALL_MENU_LABELS, CANCEL_LABELS, esc
from app.db import db_call
from app.services import broadcasts, periods
from app.strings import t


# --- helpers -----------------------------------------------------------------------
def _button(key: str, data: str, **values):
    return InlineKeyboardButton(t(key, **values), callback_data=data)


def _cancel(bid: int):
    return _button("admin.bc_cancel_button", f"bc:{bid}:cancel")


def parse_button(text: str):
    """"Button text | https://link" -> (text, url), or None."""
    label, sep, url = (text or "").partition("|")
    label, url = label.strip(), url.strip()
    if url.lower().startswith("t.me/"):
        url = "https://" + url
    parts = urlsplit(url)
    if not sep or not label or len(label) > 64 or parts.scheme not in ("http", "https") \
            or "." not in parts.netloc or any(c.isspace() for c in url):
        return None
    return label, url


def parse_when(text: str, zone: str, now: datetime = None):
    """A date and time in `zone` -> an aware datetime in the future, or None.
    "2026-12-24 09:00", "today 18:00", "tomorrow 09:00" or just "18:00"."""
    now = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(zone))
    m = re.fullmatch(r"\s*(?:(\d{4}-\d\d-\d\d)|(today|tomorrow))?\s*(\d{1,2}):(\d\d)\s*", (text or "").lower())
    if not m:
        return None
    date_text, word, hour, minute = m.groups()
    try:
        day = datetime.strptime(date_text, "%Y-%m-%d").date() if date_text else \
            now.date() + timedelta(days=1 if word == "tomorrow" else 0)
        when = datetime(day.year, day.month, day.day, int(hour), int(minute), tzinfo=ZoneInfo(zone))
    except ValueError:
        return None
    if when <= now and not date_text and not word:
        when += timedelta(days=1)
    return when if when > now else None


def audience_name(b: dict) -> str:
    if b["audience"] == "lang":
        return ", ".join(i18n.NAMES[c] for c in b["languages"].split(",") if c)
    return t(f"admin.bc_audience_{b['audience']}")


async def _zone() -> str:
    return await db_call(periods.user_zone_name, config.ADMIN_CHAT_ID) or "UTC"


def _local(utc_text: str, zone: str) -> str:
    when = datetime.fromisoformat(utc_text).replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zone))
    return when.strftime("%Y-%m-%d %H:%M")


async def _say(context, chat_id: int, key: str, rows=None, **values):
    await context.bot.send_message(chat_id=chat_id, text=t(key, **values),
                                   reply_markup=InlineKeyboardMarkup(rows) if rows else None)


def _kick(context):
    context.job_queue.run_once(broadcast.broadcast_job, 0, name="broadcast_now")


# --- steps ------------------------------------------------------------------------
async def _preview(context, chat_id: int, bid: int):
    await broadcast.send_copy(context.bot, await db_call(broadcasts.get, bid), chat_id)


async def _begin(context, chat_id: int, source, test_button=None, test: bool = False):
    """A new broadcast of `source`, a message in the admin's chat."""
    if source.media_group_id:
        await _say(context, chat_id, "admin.bc_album")
        return
    snippet = " ".join((source.text or source.caption or "").split())[:40]
    bid = await db_call(broadcasts.create, chat_id, source.message_id, snippet, "test" if test else None)
    if test:
        if test_button:
            await db_call(broadcasts.update_draft, bid, button_text=test_button[0], button_url=test_button[1])
        await db_call(broadcasts.schedule, bid)
        _kick(context)
        return
    await _say(context, chat_id, "admin.bc_preview")
    await _preview(context, chat_id, bid)
    await _say(context, chat_id, "admin.bc_who", [
        [_button("admin.bc_audience_all", f"bc:{bid}:aud:all")],
        [_button("admin.bc_by_language", f"bc:{bid}:aud:lang")],
        [_button("admin.bc_audience_active", f"bc:{bid}:aud:active")],
        [_cancel(bid)]])


def _language_rows(bid: int, chosen):
    buttons = [InlineKeyboardButton(("✅ " if code in chosen else f"{i18n.FLAGS[code]} ") + name,
                                    callback_data=f"bc:{bid}:lg:{code}") for code, name in i18n.NAMES.items()]
    return [buttons[i:i + 2] for i in range(0, len(buttons), 2)] + [
        [_button("admin.bc_next", f"bc:{bid}:lgdone")], [_cancel(bid)]]


async def _ask_button(context, chat_id: int, bid: int):
    context.user_data["broadcast"] = {"id": bid, "expect": "button"}
    await _say(context, chat_id, "admin.bc_ask_button",
               [[_button("admin.bc_no_button", f"bc:{bid}:nobtn")], [_cancel(bid)]])


async def _ask_confirm(context, chat_id: int, bid: int):
    context.user_data.pop("broadcast", None)
    b = await db_call(broadcasts.get, bid)
    count, skipped = await db_call(broadcasts.count, bid, config.ADMIN_CHAT_ID)
    if not count:
        await _say(context, chat_id, "admin.bc_nobody", skipped=skipped)
        await db_call(broadcasts.update_draft, bid, status="cancelled")
        return
    await _say(context, chat_id, "admin.bc_confirm",
               [[_button("admin.bc_confirm_button", f"bc:{bid}:ok"), _cancel(bid)]],
               audience=audience_name(b), count=count, skipped=skipped)


# --- commands ----------------------------------------------------------------------
async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return
    message = update.effective_message
    context.user_data.pop("broadcast", None)
    test = message.text.split()[0].lower().startswith("/broadcast_test")
    rest = message.text.partition(" ")[2].strip()
    button = parse_button(rest) if test and rest else None
    if test and rest and not button:
        await _say(context, update.effective_chat.id, "admin.bc_bad_button")
        return
    if message.reply_to_message:
        await _begin(context, update.effective_chat.id, message.reply_to_message, button, test)
        return
    context.user_data["broadcast"] = {"expect": "message", "test": test, "button": button}
    await _say(context, update.effective_chat.id, "admin.bc_send_me")


async def broadcasts_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return
    rows = await db_call(broadcasts.recent)
    if not rows:
        await _say(context, update.effective_chat.id, "admin.bc_none")
        return
    zone = await _zone()
    parts = []
    for b in rows:
        n = await db_call(broadcasts.numbers, b["id"])
        text = t("admin.bc_row", id=b["id"], when=_local(b["send_at"] or b["created_at"], zone),
                 status=b["status"], audience=audience_name(b), snippet=esc(b["snippet"] or "…"))
        text += "\n" + t("admin.bc_numbers", **n)
        if b["button_url"]:
            text += " · " + t("admin.bc_clicks", clicked=n["clicked"])
        parts.append(text)
    await context.bot.send_message(chat_id=update.effective_chat.id, text="\n\n".join(parts))


async def broadcast_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/broadcast_cancel [number]: the one being sent, or the only one waiting."""
    if not is_admin(update):
        return
    context.user_data.pop("broadcast", None)
    chat_id = update.effective_chat.id
    rows = await db_call(broadcasts.cancellable)
    number = update.effective_message.text.partition(" ")[2].strip().lstrip("#")
    if number:
        chosen = [b for b in rows if str(b["id"]) == number]
    else:
        chosen = [b for b in rows if b["status"] == "sending"] or rows
    if len(chosen) != 1:
        key = "admin.bc_which" if chosen else "admin.bc_nothing_to_cancel"
        await _say(context, chat_id, key, **({"ids": ", ".join(f"#{b['id']}" for b in chosen)} if chosen else {}))
        return
    b = chosen[0]
    await db_call(broadcasts.finish, b["id"], "cancelled", ("sending", "scheduled"))
    await context.bot.send_message(chat_id=chat_id, text=await db_call(broadcast.report, b, "admin.bc_cancelled_one"))


# --- buttons and typed answers -------------------------------------------------------
async def broadcast_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not is_admin(update):
        await query.answer()
        return
    _, bid_text, action, *rest = query.data.split(":")
    bid, chat_id = int(bid_text), update.effective_chat.id
    b = await db_call(broadcasts.get, bid)
    if not b or b["status"] != "draft":   # an old button
        await query.answer(t("admin.bc_old"), show_alert=True)
        return
    await query.answer()
    if action == "lg":
        chosen = [c for c in b["languages"].split(",") if c]
        chosen = [c for c in chosen if c != rest[0]] if rest[0] in chosen else chosen + [rest[0]]
        await db_call(broadcasts.update_draft, bid, languages=",".join(chosen))
        await query.edit_message_reply_markup(InlineKeyboardMarkup(_language_rows(bid, chosen)))
        return
    if action == "lgdone" and not b["languages"]:
        await _say(context, chat_id, "admin.bc_pick_one")
        return
    await query.edit_message_reply_markup(None)
    if action == "cancel":
        context.user_data.pop("broadcast", None)
        await db_call(broadcasts.update_draft, bid, status="cancelled")
        await _say(context, chat_id, "admin.bc_cancelled")
    elif action == "aud":
        await db_call(broadcasts.update_draft, bid, audience=rest[0], languages="")
        if rest[0] == "lang":
            await _say(context, chat_id, "admin.bc_which_languages", _language_rows(bid, []))
        else:
            await _ask_button(context, chat_id, bid)
    elif action == "lgdone":
        await _ask_button(context, chat_id, bid)
    elif action == "nobtn":
        await db_call(broadcasts.update_draft, bid, button_text=None, button_url=None)
        await _ask_confirm(context, chat_id, bid)
    elif action == "ok" and b["audience"]:
        await _say(context, chat_id, "admin.bc_when", [
            [_button("admin.bc_now_button", f"bc:{bid}:now"), _button("admin.bc_schedule_button", f"bc:{bid}:sched")],
            [_cancel(bid)]])
    elif action == "now" and b["audience"]:
        context.user_data.pop("broadcast", None)
        if await db_call(broadcasts.schedule, bid):
            await _say(context, chat_id, "admin.bc_started", id=bid)
            _kick(context)
    elif action == "sched" and b["audience"]:
        context.user_data["broadcast"] = {"id": bid, "expect": "time"}
        await _say(context, chat_id, "admin.bc_ask_time", [[_cancel(bid)]], zone=esc(await _zone()))


async def take_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """The admin's answer to an open broadcast question. False: not one, handle normally."""
    state = context.user_data.get("broadcast")
    message = update.message
    if not state or not message or not is_admin(update):
        return False
    text = (message.text or "").strip()
    if text.startswith("/") or text in ALL_MENU_LABELS or text in CANCEL_LABELS:
        context.user_data.pop("broadcast", None)   # they moved on
        return False
    chat_id = update.effective_chat.id
    if state["expect"] == "message":
        context.user_data.pop("broadcast", None)
        await _begin(context, chat_id, message, state["button"], state["test"])
        return True
    bid = state["id"]
    if state["expect"] == "button":
        parsed = parse_button(text)
        if not parsed:
            await _say(context, chat_id, "admin.bc_bad_button")
            return True
        await db_call(broadcasts.update_draft, bid, button_text=parsed[0], button_url=parsed[1])
        await _say(context, chat_id, "admin.bc_preview")
        await _preview(context, chat_id, bid)
        await _ask_confirm(context, chat_id, bid)
        return True
    zone = await _zone()
    when = parse_when(text, zone)
    if not when:
        await _say(context, chat_id, "admin.bc_bad_time", zone=esc(zone))
        return True
    context.user_data.pop("broadcast", None)
    utc = when.astimezone(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")
    if await db_call(broadcasts.schedule, bid, utc):
        await _say(context, chat_id, "admin.bc_scheduled", id=bid, when=_local(utc, zone), zone=esc(zone))
    return True
