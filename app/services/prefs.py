"""Per-user settings: currency, timezone and the weekly / monthly recap switches.

There is no app-wide currency or timezone. Both are None until the user picks
them (the bot asks on /start); until then amounts show without a currency code
and dates use UTC.
"""
from app import i18n
from app.db import get_conn
from app.services.validation import ValidationError, check_currency, check_timezone
from app.strings import t

_UNSET = object()


def get_prefs(user_id: int) -> dict:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT currency, timezone, recap_enabled, monthly_recap_enabled FROM user_prefs WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    currency = row["currency"] if row and row["currency"] else None
    zone = row["timezone"] if row and row["timezone"] else None
    return {
        "currency": currency,
        "timezone": zone,
        "recap_enabled": bool(row["recap_enabled"]) if row else True,
        "monthly_recap_enabled": bool(row["monthly_recap_enabled"]) if row else True,
        "onboarded": bool(currency and zone),
    }


def language_for(user_id: int, telegram_code: str = None) -> str:
    """The user's language: the one they chose; else, for someone still setting up,
    Telegram's language_code if we have it; else English."""
    with get_conn() as conn:
        row = conn.execute("SELECT language, currency, timezone FROM user_prefs WHERE user_id = ?",
                           (user_id,)).fetchone()
    if row and row["language"]:
        return i18n.detect(row["language"])
    if row and row["currency"] and row["timezone"]:
        return i18n.DEFAULT
    return i18n.detect(telegram_code)


def chosen_language(user_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT language FROM user_prefs WHERE user_id = ?", (user_id,)).fetchone()
    return row["language"] if row else None


def set_language(user_id: int, code: str) -> str:
    """Save the user's language and use it for the rest of this task."""
    if not i18n.supported(code):
        raise ValidationError(t("error.language"), "language")
    with get_conn() as conn:
        conn.execute("INSERT INTO user_prefs (user_id, language) VALUES (?, ?) "
                     "ON CONFLICT(user_id) DO UPDATE SET language = excluded.language", (user_id, code))
    i18n.set_language(code)
    return code


def activate_language(user_id: int, telegram_code: str = None) -> str:
    code = language_for(user_id, telegram_code)
    i18n.set_language(code)
    return code


def is_onboarded(user_id: int) -> bool:
    return get_prefs(user_id)["onboarded"]


def currency_of(user_id: int):
    return get_prefs(user_id)["currency"]


def set_prefs(user_id: int, currency: str = None, recap_enabled: bool = None,
              monthly_recap_enabled: bool = None, timezone: str = None) -> dict:
    current = get_prefs(user_id)
    if currency is not None:
        current["currency"] = check_currency(currency)
    if timezone is not None:
        current["timezone"] = check_timezone(timezone)
    if recap_enabled is not None:
        current["recap_enabled"] = bool(recap_enabled)
    if monthly_recap_enabled is not None:
        current["monthly_recap_enabled"] = bool(monthly_recap_enabled)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO user_prefs (user_id, currency, timezone, recap_enabled, monthly_recap_enabled) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET currency = excluded.currency, timezone = excluded.timezone, "
            "recap_enabled = excluded.recap_enabled, monthly_recap_enabled = excluded.monthly_recap_enabled",
            (user_id, current["currency"], current["timezone"], int(current["recap_enabled"]),
             int(current["monthly_recap_enabled"])),
        )
    if timezone is not None:
        from app.services import periods
        if periods._zone.get()[0] == user_id:  # the rest of this update uses the new zone
            periods.set_zone(current["timezone"], user_id)
    current["onboarded"] = bool(current["currency"] and current["timezone"])
    return current


def setup_step(user_id: int):
    """The next setup question for a new user: "language", "currency", "timezone",
    or None once currency and timezone are set (existing users are never asked)."""
    p = get_prefs(user_id)
    if p["onboarded"]:
        return None
    if not chosen_language(user_id):
        return "language"
    return "currency" if not p["currency"] else "timezone"


def welcome_pending(user_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT welcome_pending FROM user_prefs WHERE user_id = ?", (user_id,)).fetchone()
    return bool(row and row["welcome_pending"])


def set_welcome_pending(user_id: int, pending: bool):
    with get_conn() as conn:
        conn.execute("UPDATE user_prefs SET welcome_pending = ? WHERE user_id = ?", (int(pending), user_id))


def reset_setup(user_id: int):
    """Back to a brand-new user's setup. Only the setup answers: no entries, budgets or accounts."""
    with get_conn() as conn:
        conn.execute("UPDATE user_prefs SET language = NULL, currency = NULL, timezone = NULL, welcome_pending = 0 "
                     "WHERE user_id = ?", (user_id,))


def news_enabled(user_id: int) -> bool:
    """"News & offers": whether the admin's broadcasts reach this user (on by default)."""
    with get_conn() as conn:
        row = conn.execute("SELECT news FROM user_prefs WHERE user_id = ?", (user_id,)).fetchone()
    return bool(row["news"]) if row else True


def set_news(user_id: int, on: bool):
    with get_conn() as conn:
        conn.execute("INSERT INTO user_prefs (user_id, news) VALUES (?, ?) "
                     "ON CONFLICT(user_id) DO UPDATE SET news = excluded.news", (user_id, int(on)))
