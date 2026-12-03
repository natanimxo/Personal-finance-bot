"""/announce_languages: tell existing users, once, that the bot now has more languages.

The admin sees the message and how many people would get it, and sends it with a
button. It goes to every active user (not one who blocked the bot) except the
admin, in English, with a button that opens the language picker.

Never twice: each user is marked in the database *before* their message is sent.
The mark is taken back only when Telegram clearly refused the message, so running
the command again retries those; after a timeout (it may have arrived) or a
restart in mid-send it stays.
"""
import asyncio
import logging
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import Forbidden, NetworkError, BadRequest
from telegram.ext import ContextTypes

from app import config, i18n
from app.bot.handlers import is_admin
from app.bot.settings_ui import language_keyboard
from app.db import db_call
from app.services import users
from app.strings import t

logger = logging.getLogger(__name__)

RATE = 25  # messages per second, below Telegram's ~30/s broadcast limit
_running = False


def message():
    """(text, keyboard): always English, whatever the reader's language is."""
    button = InlineKeyboardButton(t("announce.button", lang="en"), callback_data="announce:language")
    return t("announce.languages", lang="en"), InlineKeyboardMarkup([[button]])


async def send_all(bot, rate: float = None) -> dict:
    """Send it to everyone who hasn't had it. Returns counts."""
    from app.bot.membership import forget_active

    stats = {"sent": 0, "blocked": 0, "failed": 0, "unsure": 0}
    interval = 1.0 / (rate or RATE)
    next_send = time.monotonic()
    text, keyboard = message()
    for user_id in await db_call(users.to_announce, config.ADMIN_CHAT_ID):
        delay = next_send - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
        next_send = max(next_send, time.monotonic()) + interval
        if not await db_call(users.claim_announcement, user_id):
            continue
        try:
            await bot.send_message(chat_id=user_id, text=text, reply_markup=keyboard)
        except Forbidden:   # they blocked the bot
            await db_call(users.mark_inactive, user_id)
            await db_call(users.release_announcement, user_id)
            forget_active(user_id)
            stats["blocked"] += 1
        except BadRequest as e:   # refused (a subclass of NetworkError, so caught first)
            await db_call(users.release_announcement, user_id)
            logger.warning("Language announcement refused for %s: %s", user_id, e)
            stats["failed"] += 1
        except NetworkError as e:   # timed out: it may have arrived, so never send again
            logger.warning("Language announcement to %s unconfirmed: %s", user_id, e)
            stats["unsure"] += 1
        except Exception as e:
            await db_call(users.release_announcement, user_id)
            logger.warning("Couldn't announce languages to %s: %s", user_id, e)
            stats["failed"] += 1
        else:
            stats["sent"] += 1
    logger.info("Language announcement: %s", stats)
    return stats


async def announce_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin only: a preview, the number of people, and the button that sends it."""
    if not is_admin(update):
        return
    waiting = len(await db_call(users.to_announce, config.ADMIN_CHAT_ID))
    reply = update.effective_message.reply_text
    if not waiting:
        await reply(t("admin.announce_nobody"))
        return
    text, keyboard = message()
    await reply(text, reply_markup=keyboard)
    confirm = InlineKeyboardButton(t("admin.announce_send", count=waiting), callback_data="announce:send")
    await reply(t("admin.announce_preview", count=waiting), reply_markup=InlineKeyboardMarkup([[confirm]]))


async def _run(bot, chat_id: int):
    global _running
    try:
        stats = await send_all(bot)
        await bot.send_message(chat_id=chat_id, text=t("admin.announce_done", **stats))
    finally:
        _running = False


async def announce_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """The confirm button. Sends in the background, so the bot keeps answering."""
    global _running
    query = update.callback_query
    if not is_admin(update):
        await query.answer()
        return
    if _running:
        await query.answer(t("admin.announce_running"), show_alert=True)
        return
    _running = True
    await query.answer()
    await query.edit_message_text(t("admin.announce_started"))
    context.application.create_task(_run(context.bot, update.effective_chat.id))


async def announce_language(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """The announcement's button: the language picker, as a new message."""
    query = update.callback_query
    await query.answer()
    await context.bot.send_message(chat_id=update.effective_chat.id, text=t("lang.choose"),
                                   reply_markup=language_keyboard("lang", i18n.current()))
