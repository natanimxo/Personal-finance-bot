"""The bot's ⚙️ Settings: currency, timezone, recaps, categories, recurring entries, export."""
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes, ConversationHandler

from app.bot.keyboards import btn, cancel_keyboard, esc, main_menu_keyboard
from app.bot.membership import require_subscription
from app import i18n
from app.db import db_call
from app.services import catalog, prefs, timezones
from app.services.money import fmt
from app.services.validation import ValidationError
from app.strings import t

logger = logging.getLogger(__name__)

SETTINGS_CURRENCY = 60
CURRENCIES = catalog.COMMON_CURRENCIES


def _capital(word: str) -> str:
    return word[:1].upper() + word[1:]


async def settings_screen(user_id: int):
    p = await db_call(prefs.get_prefs, user_id)
    zone = p["timezone"]
    on_off = lambda on: t("common.on") if on else t("common.off")  # noqa: E731
    text = t(
        "settings.screen",
        language=i18n.NAMES[i18n.current()],
        currency=esc(p["currency"] or t("settings.not_set")), example=esc(fmt(150000, p["currency"])),
        zone=esc(zone or t("settings.not_set")), offset=timezones.offset_label(zone or "UTC"),
        time=timezones.local_time(zone or "UTC"),
        weekly=on_off(p["recap_enabled"]), monthly=on_off(p["monthly_recap_enabled"]),
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(t("settings.language_button"), callback_data="set:language")],
        [InlineKeyboardButton(t("settings.currency_button"), callback_data="set:currency"),
         InlineKeyboardButton(t("settings.timezone_button"), callback_data="tz:settings")],
        [InlineKeyboardButton(t("settings.weekly_button", state=on_off(not p["recap_enabled"])), callback_data="set:recap"),
         InlineKeyboardButton(t("settings.monthly_button", state=on_off(not p["monthly_recap_enabled"])),
                              callback_data="set:mrecap")],
        [InlineKeyboardButton(t("settings.news_button", state=_capital(on_off(await db_call(prefs.news_enabled, user_id)))),
                              callback_data="set:news")],
        [InlineKeyboardButton(t("settings.categories_button"), callback_data="cat:list:expense"),
         InlineKeyboardButton(t("settings.recurring_button"), callback_data="set:recurring")],
        [InlineKeyboardButton(t("settings.export_button"), callback_data="set:export")],
    ])
    return text, kb


@require_subscription
async def settings_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text, kb = await settings_screen(update.effective_user.id)
    await update.effective_message.reply_text(text, reply_markup=kb)


async def _refresh(query, user_id: int, note: str = ""):
    text, kb = await settings_screen(user_id)
    await query.edit_message_text((note + "\n\n" if note else "") + text, reply_markup=kb)


def language_keyboard(prefix: str, current: str, back: bool = False):
    """One button per language, in its own name; the current (or detected) one is marked."""
    buttons = [InlineKeyboardButton(("✅ " if code == current else f"{i18n.FLAGS[code]} ") + name,
                                    callback_data=f"{prefix}:{code}") for code, name in i18n.NAMES.items()]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    if back:
        rows.append([InlineKeyboardButton(t("common.back"), callback_data="set:back")])
    return InlineKeyboardMarkup(rows)


@require_subscription
async def language_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(t("lang.choose"),
                                              reply_markup=language_keyboard("lang", i18n.current()))


async def language_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(t("lang.choose"), reply_markup=language_keyboard("lang", i18n.current(), back=True))


async def apply_menu_button(bot, chat_id: int):
    """Telegram's menu button next to the message box, in this user's language."""
    from telegram import MenuButtonWebApp, WebAppInfo

    from app.web.server import mini_app_url

    url = mini_app_url()
    if not url:
        return
    try:
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=MenuButtonWebApp(
            text=t("menu.button"), web_app=WebAppInfo(url=url)))
    except Exception as e:  # never worth failing a language change
        logger.warning("Couldn't set the menu button for %s: %s", chat_id, e)


async def language_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    code = query.data.split(":", 1)[1]
    if not i18n.supported(code):
        await query.answer()
        return
    await db_call(prefs.set_language, update.effective_user.id, code)
    i18n.set_language(code)   # db_call ran in a worker thread: set it here too
    await query.answer()
    await query.edit_message_text(t("lang.set", name=i18n.NAMES[code]))
    # the reply keyboard in the new language, then Settings again
    await context.bot.send_message(chat_id=update.effective_chat.id, text=t("menu.hint"),
                                   reply_markup=main_menu_keyboard())
    await apply_menu_button(context.bot, update.effective_chat.id)
    text, kb = await settings_screen(update.effective_user.id)
    await context.bot.send_message(chat_id=update.effective_chat.id, text=text, reply_markup=kb)


async def currency_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    current = (await db_call(prefs.get_prefs, update.effective_user.id))["currency"]
    buttons = [InlineKeyboardButton(("• " if c == current else "") + c, callback_data=f"cur:{c}") for c in CURRENCIES]
    rows = [buttons[i:i + 4] for i in range(0, len(buttons), 4)]
    rows.append([InlineKeyboardButton(t("settings.another_code"), callback_data="cur:other"),
                 InlineKeyboardButton(t("common.back"), callback_data="set:back")])
    await query.answer()
    await query.edit_message_text(t("settings.pick_currency"), reply_markup=InlineKeyboardMarkup(rows))


async def currency_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    code = query.data.split(":", 1)[1]
    await db_call(prefs.set_prefs, update.effective_user.id, code)
    await query.answer(t("settings.currency_toast", code=code))
    await _refresh(query, update.effective_user.id, t("settings.currency_set", code=esc(code)))


async def toggle_recap(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """set:recap (weekly) or set:mrecap (monthly)."""
    query = update.callback_query
    monthly = query.data == "set:mrecap"
    field = "monthly_recap_enabled" if monthly else "recap_enabled"
    current = (await db_call(prefs.get_prefs, update.effective_user.id))[field]
    await db_call(prefs.set_prefs, update.effective_user.id, **{field: not current})
    await query.answer(t(f"settings.{'monthly' if monthly else 'weekly'}_{'off' if current else 'on'}"))
    await _refresh(query, update.effective_user.id)


async def toggle_news(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    on = not await db_call(prefs.news_enabled, update.effective_user.id)
    await db_call(prefs.set_news, update.effective_user.id, on)
    await query.answer(t("settings.news_on" if on else "settings.news_off"))
    await _refresh(query, update.effective_user.id)


async def back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    await _refresh(update.callback_query, update.effective_user.id)


async def other_currency_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(t("settings.type_currency"))
    await context.bot.send_message(chat_id=update.effective_chat.id, text=t("common.tap_cancel", cancel=btn("menu.cancel")),
                                   reply_markup=cancel_keyboard())
    return SETTINGS_CURRENCY


async def other_currency_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        p = await db_call(prefs.set_prefs, update.effective_user.id, update.message.text)
    except ValidationError as e:
        await update.message.reply_text(t("common.try_again", error=esc(e), cancel=btn("menu.cancel")))
        return SETTINGS_CURRENCY
    await update.message.reply_text(t("settings.currency_set", code=esc(p["currency"])), reply_markup=main_menu_keyboard())
    text, kb = await settings_screen(update.effective_user.id)
    await update.message.reply_text(text, reply_markup=kb)
    return ConversationHandler.END


async def send_export(bot, user_id: int):
    """Send the user's CSV into their chat (also used by the Mini App)."""
    import io

    from app.services import export

    data = await db_call(export.csv_bytes, user_id)
    await bot.send_document(
        chat_id=user_id, document=io.BytesIO(data), filename=await db_call(export.filename, user_id),
        caption=t("settings.export_caption"),
    )


async def export_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer(t("settings.export_preparing"))
    await send_export(context.bot, update.effective_user.id)


@require_subscription
async def export_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_export(context.bot, update.effective_user.id)
