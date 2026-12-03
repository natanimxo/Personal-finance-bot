"""Which language is in force, and how numbers and dates look in it.

The language is a context variable, like the user's timezone (services/periods.py):
the bot sets it for the user behind each update, the API for the user behind each
request, and jobs for each user they handle. With nobody (admin alerts, startup)
it is English. The texts themselves are in app/strings.py (English) and
app/locales/ (everything else).
"""
import importlib
import re
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date

DEFAULT = "en"
# Code -> the language's own name, in the order the picker shows them.
NAMES = {"en": "English", "am": "አማርኛ", "sw": "Kiswahili", "ar": "العربية", "es": "Español", "pt": "Português",
         "fr": "Français", "ru": "Русский"}
FLAGS = {"en": "🇬🇧", "am": "🇪🇹", "sw": "🇰🇪", "ar": "🇸🇦", "es": "🇪🇸", "pt": "🇧🇷", "fr": "🇫🇷", "ru": "🇷🇺"}
CODES = tuple(NAMES)
RTL = {"ar"}

_current: ContextVar = ContextVar("language", default=DEFAULT)


def supported(code) -> bool:
    return code in NAMES


def detect(language_code) -> str:
    """Telegram's language_code ("pt-br", "en-GB", None) -> one of ours, else English."""
    code = (language_code or "").lower().split("-")[0].split("_")[0]
    return code if supported(code) else DEFAULT


def current() -> str:
    return _current.get()


def set_language(code):
    """Use `code` for the rest of this task (or thread). Returns a reset token."""
    return _current.set(code if supported(code) else DEFAULT)


@contextmanager
def use(code):
    token = set_language(code)
    try:
        yield
    finally:
        _current.reset(token)


def locale(code: str = None):
    """The language's module in app/locales (English has one too, without STRINGS)."""
    code = code or current()
    return importlib.import_module(f"app.locales.{code if supported(code) else DEFAULT}")


def direction(code: str = None) -> str:
    return "rtl" if (code or current()) in RTL else "ltr"


def number(minor: int, code: str = None) -> str:
    """An amount in cents, unsigned, with this language's separators and decimals only
    when there are cents: 1,500.50 / 1.500,50 / 1 500,50."""
    loc = locale(code)
    whole, cents = divmod(abs(int(minor)), 100)
    text = f"{whole:,}".replace(",", loc.GROUP)
    return text + (f"{loc.DECIMAL}{cents:02d}" if cents else "")


class LocalDate:
    """Wraps a date so "{day:%a %d %b}" in a string uses the language's own month and day names."""

    def __init__(self, value: date, code: str):
        self.value, self.code = value, code

    def __format__(self, spec: str) -> str:
        if not spec:
            return str(self.value)
        loc = locale(self.code)
        day, month = self.value.weekday(), self.value.month - 1
        names = {"%A": loc.DAYS[day], "%a": loc.DAYS_SHORT[day], "%B": loc.MONTHS[month], "%b": loc.MONTHS_SHORT[month]}
        # one directive at a time: strftime never sees the non-Latin text (it can fail on Windows)
        return "".join(names.get(part) or (self.value.strftime(part) if part.startswith("%") else part)
                       for part in re.split(r"(%.)", spec))
