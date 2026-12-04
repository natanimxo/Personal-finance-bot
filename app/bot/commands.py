"""The bot's command list (the "/" menu in Telegram), set at every start with setMyCommands.

Everyone gets the user commands; the admin's own chat also gets the admin ones.
Descriptions live in app/strings.py (cmd.*).
"""
import logging

from telegram import BotCommand, BotCommandScopeChat

from app import config, i18n
from app.strings import t

logger = logging.getLogger(__name__)

USER_COMMANDS = ["start", "help", "settings", "language", "export", "cancel"]
ADMIN_COMMANDS = ["recap_now", "backup_now", "announce_languages", "reset_me", "broadcast", "broadcast_test", "broadcasts",
                  "broadcast_cancel", "gate_status", "gate_list", "gate_schedule", "gate_stats", "gate_add",
                  "gate_remove", "gate_on", "gate_off", "gate_links", "gate_test"]


def _describe(names, lang: str = "en"):
    return [BotCommand(name, t(f"cmd.{name}", lang=lang)) for name in names]


async def set_profile(bot):
    """The bot's description (empty chat) and short description (profile) in each
    language. Telegram shows the one matching the user's app language; English is
    the default for everyone else."""
    for code in i18n.CODES:
        lang = None if code == i18n.DEFAULT else code
        description, short = t("bot.description", lang=code), t("bot.short_description", lang=code)
        try:
            # only on a change: these calls are tightly rate limited
            if (await bot.get_my_description(language_code=lang)).description != description:
                await bot.set_my_description(description, language_code=lang)
            if (await bot.get_my_short_description(language_code=lang)).short_description != short:
                await bot.set_my_short_description(short, language_code=lang)
        except Exception as e:
            logger.warning("Couldn't set the bot description (%s): %s", code, e)


async def set_commands(bot):
    """Default list for everyone, in each language; the admin chat gets the longer one."""
    await bot.set_my_commands(_describe(USER_COMMANDS))
    for code in i18n.CODES:
        if code != i18n.DEFAULT:
            await bot.set_my_commands(_describe(USER_COMMANDS, code), language_code=code)
    if config.ADMIN_CHAT_ID is not None:
        await bot.set_my_commands(_describe(USER_COMMANDS + ADMIN_COMMANDS),
                                  scope=BotCommandScopeChat(chat_id=config.ADMIN_CHAT_ID))
    logger.info("Command list set (%d for everyone%s)", len(USER_COMMANDS),
                f", {len(ADMIN_COMMANDS)} more for the admin" if config.ADMIN_CHAT_ID is not None else "")
