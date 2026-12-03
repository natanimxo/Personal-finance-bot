"""Default category and account names in the user's language.

The database keeps the English default ("🍔 Food"); it is translated only when
shown. A name the user typed is stored as typed and never translated.
"""
from app import i18n
from app.strings import t

# Every English default name an account may be stored with.
ACCOUNT_DEFAULTS = {"cash": ("💵 Cash",), "bank": ("🏦 Bank",), "card": ("💳 Card",),
                    "mobile_money": ("📱 Mobile Wallet", "📱 Mobile Wallets")}


def _category_defaults(type_: str) -> dict:
    from app.services import catalog

    return dict(catalog.categories_for(type_))


def account(key: str, name: str) -> str:
    if i18n.current() != i18n.DEFAULT and name in ACCOUNT_DEFAULTS.get(key, ()):
        return t(f"account.{key}")   # in English the stored name stays, whichever default it is
    return name


def category(type_: str, key: str, name: str) -> str:
    if name is not None and _category_defaults(type_).get(key) == name:
        return t(f"category.{type_}.{key}")
    return name


def stored_account(key: str, name: str) -> str:
    """What to save when an account is renamed: its translated default means the default."""
    for default in ACCOUNT_DEFAULTS.get(key, ()):
        if name in {t(f"account.{key}", lang=code) for code in i18n.CODES}:
            return default
    return name


def stored_category(type_: str, key: str, name: str) -> str:
    default = _category_defaults(type_).get(key)
    if default and name in {t(f"category.{type_}.{key}", lang=code) for code in i18n.CODES}:
        return default
    return name
