"""Button labels, categories, accounts and keyboards. All bot text is sent as HTML and lives in app/strings.py."""
import html

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, WebAppInfo
from telegram.ext import filters

from app.strings import t, variants

# ---------------------------------------------------------------------------
# Main menu (the labels are also what the handlers match on)
# ---------------------------------------------------------------------------
BTN_ADD = t("menu.add")
BTN_ADD_INCOME = t("menu.add_income")
BTN_HISTORY = t("menu.history")
BTN_SUMMARY = t("menu.summary")
BTN_BUDGETS = t("menu.budgets")
BTN_ACCOUNTS = t("menu.accounts")
BTN_HELP = t("menu.help")
BTN_SETTINGS = t("menu.settings")
BTN_CANCEL = t("menu.cancel")

MENU_BUTTONS = [BTN_ADD, BTN_ADD_INCOME, BTN_HISTORY, BTN_SUMMARY, BTN_BUDGETS, BTN_ACCOUNTS, BTN_SETTINGS, BTN_HELP]


# The BTN_* constants are the English labels. A user's keyboard is in their own
# language (btn), and a tap is recognised in any language (any_label): the keyboard
# on screen may be older than their last language change.
MENU_KEYS = ["menu.add", "menu.add_income", "menu.history", "menu.summary", "menu.budgets", "menu.accounts",
             "menu.settings", "menu.help"]


def btn(key: str) -> str:
    return t(key)


def any_label(*keys) -> list:
    return [label for key in keys for label in variants(key)]


ALL_MENU_LABELS = frozenset(any_label(*MENU_KEYS))
CANCEL_LABELS = frozenset(any_label("menu.cancel"))
MENU_OR_CANCEL = filters.Text(sorted(ALL_MENU_LABELS | CANCEL_LABELS))
# Free text typed during a guided flow (amount / note), excluding commands and buttons.
FLOW_TEXT = filters.TEXT & ~filters.COMMAND & ~MENU_OR_CANCEL

CB_FLOW_CANCEL = "flow_cancel"

from app.services.catalog import (  # noqa: E402  (one list for the bot and the Mini App)
    ACCOUNT_LABELS, ACCOUNTS, CATEGORIES, CATEGORY_LABELS, INCOME_CATEGORIES, INCOME_CATEGORY_LABELS,
    account_label, label_for,
)
from app.services.validation import (  # noqa: E402,F401
    MAX_AMOUNT, MAX_NOTE_LENGTH, AmountError, parse_amount,
)

MINUS = "−"  # a real minus sign, not a hyphen


def esc(value) -> str:
    """Escape any dynamic value before it goes into an HTML message."""
    return html.escape(str(value), quote=False)


# ---------------------------------------------------------------------------
# Keyboards
# ---------------------------------------------------------------------------
BTN_OPEN_APP = t("menu.open_app")


def main_menu_keyboard():
    labels = [btn(key) for key in MENU_KEYS]
    rows = [labels[i:i + 2] for i in range(0, len(labels), 2)]
    from app.web.server import mini_app_url

    url = mini_app_url()
    if url:  # Telegram only opens Mini Apps over https
        rows[-1].append(KeyboardButton(btn("menu.open_app"), web_app=WebAppInfo(url=url)))
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def cancel_keyboard():
    return ReplyKeyboardMarkup([[btn("menu.cancel")]], resize_keyboard=True)


def _grid(buttons, with_cancel: bool):
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    if with_cancel:
        rows.append([InlineKeyboardButton(btn("menu.cancel"), callback_data=CB_FLOW_CANCEL)])
    return InlineKeyboardMarkup(rows)


def account_keyboard(prefix: str, options, default: str = None, with_cancel: bool = True, sep: str = "_"):
    """Picker over the user's accounts, `options` = [(key, name)]; the default is marked with ⭐."""
    buttons = [
        InlineKeyboardButton(f"⭐ {label}" if key == default else label, callback_data=f"{prefix}{sep}{key}")
        for key, label in options
    ]
    return _grid(buttons, with_cancel)


def category_keyboard(prefix: str, options):
    """Picker over the user's categories, `options` = [(key, name)]."""
    buttons = [InlineKeyboardButton(label, callback_data=f"{prefix}_{key}") for key, label in options]
    return _grid(buttons, with_cancel=True)


DATE_CHOICES = ("today", "yesterday", "other")


def note_keyboard(skip_data: str, day_choice: str = "today"):
    """Skip / Cancel, plus the date: Today (default), Yesterday or Other date."""
    dates = [InlineKeyboardButton(("✓ " if key == day_choice else "") + t(f"date.{key}"), callback_data=f"fdate:{key}")
             for key in DATE_CHOICES]
    return InlineKeyboardMarkup(
        [dates,
         [InlineKeyboardButton(t("flow.skip"), callback_data=skip_data),
          InlineKeyboardButton(btn("menu.cancel"), callback_data=CB_FLOW_CANCEL)]]
    )
