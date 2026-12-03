"""Quick entry: one plain message logs an entry.

    500 food lunch              -> expense 500, Food, note "lunch"
    +20000 salary               -> income 20,000, Salary
    350 transport mpesa matatu  -> expense 350, Transport, M-Pesa / mobile wallet, note "matatu"
    500 food yesterday          -> dated yesterday ("today" works too)

The number comes first; a leading + means income. Words are matched to a
category and an account case-insensitively, including aliases; the first word
that matches each one is used, and every other word becomes the note.
"""
import re
from dataclasses import dataclass, field
from typing import Optional

from app import i18n
from app.services import validation

# Aliases for the built-in categories and accounts. Names a user gives their own
# categories and accounts (Phase 4) are matched as well.
CATEGORY_ALIASES = {
    "expense": {
        "food": ["food", "lunch", "dinner", "breakfast", "groceries", "grocery", "snack", "snacks", "coffee",
                 "tea", "restaurant", "meal"],
        "transport": ["transport", "matatu", "taxi", "uber", "bolt", "bus", "fuel", "petrol", "boda", "fare", "train"],
        "bills": ["bills", "bill", "rent", "electricity", "power", "water", "internet", "wifi", "airtime", "data", "kplc"],
        "shopping": ["shopping", "clothes", "shoes", "shop"],
        "fun": ["fun", "movie", "movies", "drinks", "party", "outing"],
        "other": ["other", "misc"],
    },
    "income": {
        "salary": ["salary", "pay", "paycheck", "payday", "wage", "wages"],
        "freelance": ["freelance", "gig", "client"],
        "business": ["business", "sales", "sale"],
        "gift": ["gift", "gifts"],
        "other": ["other"],
    },
}
ACCOUNT_ALIASES = {
    "cash": ["cash"],
    "bank": ["bank"],
    "card": ["card", "visa", "mastercard"],
    "mobile_money": ["mpesa", "m-pesa", "mobile", "momo", "wallet", "telebirr", "airtel"],
}

AMOUNT = re.compile(r"^\s*(\+)?\s*(\d(?:[\d,.\u066b\u066c]*\d)?|\.\d+)(?=\s|$)")


@dataclass
class Parsed:
    amount_minor: int
    type: str
    category: Optional[str] = None
    account: Optional[str] = None
    note: str = ""
    unmatched: list = field(default_factory=list)
    day: Optional[object] = None  # a date, when "yesterday" was written


def looks_like_quick_entry(text: str) -> bool:
    return bool(AMOUNT.match(text or ""))


def _norm(word: str) -> str:
    return word.lower().strip(".,;:!?\u060c\u061b\u061f\u1362\u1363")


def _variants(name: str):
    plain = re.sub(r"[^\w\s-]", "", name.lower()).strip()
    words = plain.replace("_", " ").split()
    return [v for v in {plain, plain.replace("-", ""), *words, *(w.replace("-", "") for w in words)} if v]


def _names_index(options):
    """{"food": "food", "lunch": "food", ...} from {key: [name, aliases...]}.
    Keys and names (the first entry: what the user called it) win over aliases, so
    a category the user named "Rent" beats the built-in alias rent -> Bills.
    Names may carry emoji ("📱 M-Pesa"); multi-word names also match by each word."""
    index = {}
    for key, names in options.items():          # pass 1: keys and the user's own names
        for name in [key, *names[:1]]:
            for variant in _variants(name):
                index.setdefault(variant, key)
    for key, names in options.items():          # pass 2: aliases
        for name in names[1:]:
            for variant in _variants(name):
                index.setdefault(variant, key)
    return index


def _day_words(english: str) -> list:
    """"today" / "yesterday" as written in English or in the user's language."""
    loc = i18n.locale()
    return [english, *(loc.TODAY_WORDS if english == "today" else loc.YESTERDAY_WORDS)]


def category_words(type_: str, key: str) -> list:
    """The words that mean a built-in category: English ones plus the user's language's."""
    return [*CATEGORY_ALIASES[type_].get(key, []), *i18n.locale().CATEGORY_WORDS[type_].get(key, [])]


def account_words(key: str) -> list:
    return [*ACCOUNT_ALIASES.get(key, []), *i18n.locale().ACCOUNT_WORDS.get(key, [])]


def user_accounts(user_id: int) -> dict:
    """{key: [the user's name for it, plus built-in aliases]} for this user's active accounts."""
    from app.services import accounts

    return {key: [name, *account_words(key)] for key, name in accounts.choices(user_id)}


def parse(text: str, categories: dict = None, accounts: dict = None) -> Optional[Parsed]:
    """Returns None when the text doesn't start with an amount (so it isn't a quick entry).
    Raises ValidationError for an amount that breaks the rules (e.g. 3 decimals).

    `categories` = {"expense": {key: [names]}, "income": {...}}, `accounts` = {key: [names]};
    both default to the built-in lists and aliases."""
    match = AMOUNT.match(text or "")
    if not match:
        return None
    plus, number = match.group(1), match.group(2)
    amount_minor = validation.parse_amount_minor(number)
    words = text[match.end():].split()

    categories = categories or CATEGORY_ALIASES
    accounts = accounts or ACCOUNT_ALIASES
    expense_index = _names_index(categories.get("expense", {}))
    income_index = _names_index(categories.get("income", {}))
    account_index = _names_index(accounts)

    day_words = {word: english for english in ("today", "yesterday") for word in _day_words(english)}
    type_ = "income" if plus else "expense"
    category = account = day = None
    note_words = []
    for word in words:
        w = _norm(word)
        if category is None and type_ == "expense" and w in expense_index:
            category = expense_index[w]
        elif category is None and type_ == "income" and w in income_index:
            category = income_index[w]
        elif category is None and not plus and w in income_index and w not in expense_index and not note_words:
            # "20000 salary": clearly income even without the +
            type_, category = "income", income_index[w]
        elif day is None and w in day_words:
            from app.services import periods
            day = periods.parse_user_date(day_words[w])
        elif account is None and (w in account_index or w.replace("-", "") in account_index):
            account = account_index.get(w) or account_index[w.replace("-", "")]
        else:
            note_words.append(word)
    note = " ".join(note_words)
    validation.check_note(note)
    return Parsed(amount_minor=amount_minor, type=type_, category=category, account=account, note=note,
                  unmatched=note_words, day=day)


def user_categories(user_id: int) -> dict:
    """{"expense": {key: [name, aliases...]}, "income": {...}} for this user's visible categories."""
    from app.services import categories

    return {kind: {key: [name, *category_words(kind, key)] for key, name in categories.choices(user_id, kind)}
            for kind in ("expense", "income")}
