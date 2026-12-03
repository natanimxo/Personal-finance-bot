"""How amounts are shown: the user's currency, thousands separators, and
decimals only when there are cents. "KES 1,500", "KES 1,500.50", "−KES 200". The separators are the language's own (app/i18n.py)."""

from app import i18n

MINUS = "\u2212"


def fmt(minor: int, currency: str = None, sign: bool = False) -> str:
    """`sign=True` puts + on positive amounts too (− is always shown). With no
    currency (a user who hasn't picked one yet) it's just the number: "1,500"."""
    minor = int(minor or 0)
    number = i18n.number(minor)
    prefix = MINUS if minor < 0 else ("+" if sign and minor > 0 else "")
    return f"{prefix}{currency} {number}" if currency else f"{prefix}{number}"
