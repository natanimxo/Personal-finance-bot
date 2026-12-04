"""Sending broadcasts.

A job looks every few seconds for a broadcast to work on and sends a batch of it,
so a restart simply carries on from the database. Each recipient is marked before
their copy is sent: nobody gets the same broadcast twice. Messages are copied (not
forwarded), so they don't show where they came from.
"""
import asyncio
import logging
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter
from telegram.ext import ContextTypes

from app import config
from app.db import db_call
from app.services import broadcasts, users
from app.strings import t

logger = logging.getLogger(__name__)

RATE = 25            # messages per second, below Telegram's ~30/s broadcast limit
BATCH = 200          # per run of the job, so a shutdown never waits long
EVERY_SECONDS = 10
SOURCE_GONE = ("message to copy not found", "message_id_invalid", "message can't be copied")
_lock = asyncio.Lock()


def keyboard(b: dict, url: str = None):
    """The link button, or None. `url`: this recipient's tracked link."""
    if not b["button_url"]:
        return None
    return InlineKeyboardMarkup([[InlineKeyboardButton(b["button_text"], url=url or b["button_url"])]])


def tracked_url(broadcast_id: int, token: str):
    from app.web.server import mini_app_url

    base = mini_app_url()
    return f"{base}b/{broadcast_id}/{token}" if base else None   # no public address: not tracked


async def send_copy(bot, b: dict, chat_id: int, url: str = None):
    await bot.copy_message(chat_id=chat_id, from_chat_id=b["from_chat_id"], message_id=b["message_id"],
                           reply_markup=keyboard(b, url))


def report(b: dict, title_key: str = "admin.bc_done") -> str:
    n = broadcasts.numbers(b["id"])
    text = t(title_key, id=b["id"]) + "\n" + t("admin.bc_numbers", **n)
    return text + ("\n" + t("admin.bc_clicks", clicked=n["clicked"]) if b["button_url"] else "")


async def _tell_admin(bot, text: str):
    if config.ADMIN_CHAT_ID is None:
        return
    try:
        await bot.send_message(chat_id=config.ADMIN_CHAT_ID, text=text)
    except Exception as e:
        logger.warning("Couldn't send the broadcast report: %s", e)


async def send_batch(bot, rate: float = None, batch: int = None):
    """Work on one broadcast: up to `batch` recipients. Reports when it is finished."""
    from app.bot.membership import forget_active

    async with _lock:
        bid = await db_call(broadcasts.next_to_send)
        if bid is None:
            return
        await db_call(broadcasts.start, bid, config.ADMIN_CHAT_ID)
        await db_call(broadcasts.forget_interrupted, bid)   # we hold the lock: nobody is mid-send
        b = await db_call(broadcasts.get, bid)
        interval = 1.0 / (rate or RATE)
        next_send = time.monotonic()
        for user_id, token in await db_call(broadcasts.pending, bid, batch or BATCH):
            delay = next_send - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            next_send = max(next_send, time.monotonic()) + interval
            action = await db_call(broadcasts.claim, bid, user_id)
            if action == "stop":
                return
            if action == "skip":
                continue
            try:
                await send_copy(bot, b, user_id, tracked_url(bid, token) if b["button_url"] else None)
                status = "sent"
            except Forbidden:
                status = "blocked"
                await db_call(users.mark_inactive, user_id)
                forget_active(user_id)
            except RetryAfter as e:   # not sent: try again after the wait
                await db_call(broadcasts.mark, bid, user_id, "pending")
                wait = e.retry_after
                await asyncio.sleep(getattr(wait, "total_seconds", lambda: wait)())
                return
            except BadRequest as e:   # a subclass of NetworkError, so caught first
                if any(reason in str(e).lower() for reason in SOURCE_GONE):
                    await db_call(broadcasts.mark, bid, user_id, "pending")
                    await db_call(broadcasts.finish, bid, "failed")
                    await _tell_admin(bot, await db_call(report, b, "admin.bc_source_gone"))
                    return
                logger.warning("Broadcast %s refused for %s: %s", bid, user_id, e)
                status = "failed"
            except NetworkError as e:   # timed out: it may have arrived
                logger.warning("Broadcast %s to %s unconfirmed: %s", bid, user_id, e)
                status = "unconfirmed"
            except Exception as e:
                logger.warning("Broadcast %s to %s failed: %s", bid, user_id, e)
                status = "failed"
            await db_call(broadcasts.mark, bid, user_id, status)
        if not await db_call(broadcasts.pending, bid, 1) and await db_call(broadcasts.finish, bid):
            logger.info("Broadcast %s finished: %s", bid, await db_call(broadcasts.numbers, bid))
            await _tell_admin(bot, await db_call(report, b))


async def broadcast_job(context: ContextTypes.DEFAULT_TYPE):
    if not _lock.locked():
        await send_batch(context.bot)
