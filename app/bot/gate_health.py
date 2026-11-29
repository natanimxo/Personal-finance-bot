"""The channel gate checks itself, so a broken join link can never lock users out.

* Fail open: when the current channel can't be joined (the bot isn't an admin, lacks the
  "Invite users via link" right, or no working invite link can be made) nobody is blocked:
  users go through, the admin is alerted, and the gate comes back by itself once it is fixed.
* An hourly health check (and one at startup and on /gate_on) of the current channel and the
  next one: admin rights, and the stored link (not revoked, no expiry, no member limit, no join
  request; a bad one is revoked and re-made). The admin is alerted only when something changes.
* my_chat_member: the bot being removed or demoted in a gate channel is reported at once.
* If 10 or more users saw the join screen in 2 hours and nobody got through, the admin is told.
* Before a channel switch: the next channel is checked from 3 days ahead (a daily alert while
  it isn't ready); on switch day a channel that still isn't ready is not switched to.
"""
import logging
import time
from datetime import timedelta

from telegram import Update
from telegram.ext import ContextTypes

from app import config
from app.bot import membership
from app.bot.keyboards import esc
from app.db import db_call
from app.services import gate
from app.strings import t

logger = logging.getLogger(__name__)

RETRY_SECONDS = 5 * 60              # while a channel is paused, look again at most this often
NOBODY_MIN_SHOWN = 10
NOBODY_HOURS = 2
NOBODY_REPEAT_HOURS = 6
WARN_DAYS = 3
UNKNOWN = object()                  # Telegram didn't answer: the state is left as it was
_last_try = {}                      # chat_id -> monotonic time of the last re-check of a paused channel


async def tell_admin(bot, text: str):
    logger.warning("Gate alert: %s", text.replace("\n", " "))
    if config.ADMIN_CHAT_ID is None:
        return
    try:
        await bot.send_message(chat_id=config.ADMIN_CHAT_ID, text=text)
    except Exception as e:
        logger.warning("Couldn't alert the admin: %s", e)


async def channel_reason(bot, channel):
    """None when the channel is ready (admin, invite right, a good permanent link), else why
    not (as text). UNKNOWN when Telegram itself didn't answer."""
    admin, can_invite = await membership.bot_rights(bot, channel.chat_id)
    if admin is None:
        return UNKNOWN
    if admin is False:
        return t("gate.reason_not_admin")
    if not can_invite:
        return t("gate.reason_no_invite")
    if not await membership.ensure_invite_link(bot, channel, force=True):
        return t("gate.reason_link")
    return None


async def record(bot, channel, reason, current_id=None):
    """Store a channel's health and alert only when it changed (broken, or fixed)."""
    if reason is UNKNOWN:
        return
    if reason:
        _last_try[channel.chat_id] = time.monotonic()      # look again in a few minutes, not at once
    before = await db_call(gate.set_health, channel.chat_id, reason or "ok")
    title = esc(await membership.channel_title(bot, channel))
    if reason and before != reason:
        if current_id is None:
            current = await db_call(gate.current)
            current_id = current.channel.chat_id if current else None
        key = "gate.health_broken_current" if channel.chat_id == current_id else "gate.health_broken_next"
        await tell_admin(bot, t(key, channel=title, reason=reason))
    elif not reason and before not in (None, "ok"):
        await tell_admin(bot, t("gate.health_fixed", channel=title))
    if not reason:
        _last_try.pop(channel.chat_id, None)


async def check_channel(bot, channel, current_id=None):
    reason = await channel_reason(bot, channel)
    await record(bot, channel, reason, current_id)
    return None if reason is UNKNOWN else reason


async def mark_broken(bot, channel, reason: str):
    """Something seen while serving a user: pause this channel (users go through) and alert."""
    await record(bot, channel, reason)


async def retry_if_due(bot, channel) -> bool:
    """For a paused channel: look again (at most every few minutes). True when it is fixed."""
    now = time.monotonic()
    last = _last_try.get(channel.chat_id)
    if last is not None and now - last < RETRY_SECONDS:      # (monotonic time can be tiny on a freshly booted host)
        return False
    _last_try[channel.chat_id] = now
    return await check_channel(bot, channel) is None


def _channels_to_check():
    """The channel everyone is on, the raw current and next ones (so a hold can lift) as Channel objects."""
    raw = gate.period_at(gate.period_number())
    if raw is None:
        return None, []
    seen, found = set(), []
    effective = gate.current()
    for channel in (raw.channel, raw.next_channel, effective.channel if effective else None):
        if channel and channel.chat_id not in seen:
            seen.add(channel.chat_id)
            found.append(channel)
    return raw, found


async def check_all(bot, now=None):
    """The health check: current and next channel, the switch rules, the numbers.
    Returns {chat_id: reason or None}."""
    results = {}
    if not await db_call(gate.enabled):
        return results
    raw, channels = await db_call(_channels_to_check)
    if raw is None:
        return results
    for channel in channels:
        results[channel.chat_id] = await check_channel(bot, channel, raw.channel.chat_id)
    await rotation_checks(bot, raw, now)
    await nobody_through(bot, now)
    return results


async def rotation_checks(bot, raw, now=None):
    now = now or gate._now()
    nxt = raw.next_channel
    if nxt is None or nxt.chat_id == raw.channel.chat_id:
        return
    # A held switch: this period's channel isn't ready, everyone stays on the one before.
    effective = await db_call(gate.current, now)
    if effective is not None and effective.period != raw.period:
        key = f"held:{raw.period}"
        if await db_call(gate.last_alert, key) is None:
            await db_call(gate.note_alert, key, now)
            reason = await db_call(gate.health, raw.channel.chat_id)
            await tell_admin(bot, t("gate.rotation_held", channel=esc(await membership.channel_title(bot, raw.channel)),
                                    reason=reason, previous=esc(await membership.channel_title(bot, effective.channel))))
        return
    # The next channel, in the last days before the switch: a daily warning while it isn't ready.
    left = raw.ends_at - now
    if left <= timedelta(days=WARN_DAYS) and not await db_call(gate.channel_ready, nxt.chat_id):
        today = now.date().isoformat()
        last = await db_call(gate.last_alert, f"rotation:{raw.period}")
        if last is None or last.date().isoformat() != today:
            await db_call(gate.note_alert, f"rotation:{raw.period}", now)
            days = max(1, -(-left // timedelta(days=1)))
            await tell_admin(bot, t("gate.rotation_warning", channel=esc(await membership.channel_title(bot, nxt)),
                                    days=days, reason=await db_call(gate.health, nxt.chat_id),
                                    current=esc(await membership.channel_title(bot, raw.channel))))


async def nobody_through(bot, now=None):
    now = now or gate._now()
    shown, passed = await db_call(gate.recent_flow, NOBODY_HOURS, now)
    if shown < NOBODY_MIN_SHOWN or passed:
        return
    last = await db_call(gate.last_alert, "nobody")
    if last is not None and now - last < timedelta(hours=NOBODY_REPEAT_HOURS):
        return
    await db_call(gate.note_alert, "nobody", now)
    await tell_admin(bot, t("gate.nobody_through", shown=shown, hours=NOBODY_HOURS))


async def health_job(context: ContextTypes.DEFAULT_TYPE):
    """Hourly."""
    try:
        await check_all(context.bot)
    except Exception:
        logger.exception("Gate health check failed")


async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """The bot's own status changed in some chat: if it is a gate channel, check at once."""
    change = update.my_chat_member
    if change is None:
        return
    channel = next((c for c in await db_call(gate.channels) if c.chat_id == change.chat.id), None)
    if channel is None:
        return
    new = change.new_chat_member
    if new.status in ("left", "kicked"):
        reason = t("gate.reason_removed")
    elif new.status == "creator":
        reason = None
    elif new.status != "administrator":
        reason = t("gate.reason_demoted")
    elif not getattr(new, "can_invite_users", False):
        reason = t("gate.reason_no_invite")
    else:
        reason = None
    if reason is None:                                  # looks fine: confirm, including the link
        reason = await channel_reason(context.bot, channel)
    await record(context.bot, channel, reason)
