"""JSON API for the Mini App. Every endpoint is scoped to the user proven by initData."""
import html
import re
import logging
from types import SimpleNamespace
from typing import Optional, Union

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import config, i18n
from app.bot.handlers import budget_warning_text
from app.bot.membership import touch_user
from app.db import db_call
from app.services import (
    accounts, budgets, catalog, categories, periods, prefs, quick_entry, recurring, summaries, transactions,
)
from app.services.validation import ValidationError, parse_amount_minor
from app.services import users as users_service
from app.strings import app_strings, t
from app.web.auth import InitDataError, validate_init_data

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
_app_users = set()

Amount = Union[str, float, int]


class CurrentUser(SimpleNamespace):
    id: int


SETUP_PATHS = ("/api/me", "/api/settings")


async def current_user(request: Request, authorization: str = Header(default="")) -> CurrentUser:
    if config.DEMO_MODE:   # local promo demo: always the one demo user, no sign-in, no channel gate
        periods.set_zone(await db_call(periods.user_zone_name, config.DEMO_USER_ID), config.DEMO_USER_ID)
        i18n.set_language(await db_call(prefs.language_for, config.DEMO_USER_ID, None))
        return CurrentUser(id=config.DEMO_USER_ID, first_name="Alex", username="alex_demo")
    scheme, _, init_data = authorization.partition(" ")
    if scheme.lower() != "tma" or not init_data:
        raise HTTPException(401, detail={"error": t("api.open_from_telegram")})
    try:
        tg_user = validate_init_data(init_data, config.BOT_TOKEN)
    except InitDataError as e:
        raise HTTPException(401, detail={"error": t("api.session_expired"), "reason": str(e)})
    user_id = int(tg_user["id"])
    bot = request.app.state.application.bot
    await touch_user(user_id)  # a first visit starts the free month
    if user_id not in _app_users:   # once per process: remember they use the app (no more nudges)
        await db_call(users_service.app_opened, user_id)
        _app_users.add(user_id)
    # The same rule as the bot, checked once per request (an app screen = starting an action).
    from app.bot.membership import check_access, join_details

    i18n.set_language(await db_call(prefs.language_for, user_id, tg_user.get("language_code")))
    # A new user answers language, currency and timezone first: the gate doesn't block those.
    in_setup = request.url.path in SETUP_PATHS and not await db_call(prefs.is_onboarded, user_id)
    allowed, pos = (True, None) if in_setup else await check_access(bot, user_id)
    if not allowed:
        raise HTTPException(403, detail={"error": "not_subscribed", "lang": i18n.current(),
                                         **await join_details(bot, user_id, pos)})
    await touch_user(user_id)
    # Every date in this request (weeks, months, "today") is in the user's own timezone,
    # and every label and message in their language.
    i18n.set_language(await db_call(prefs.language_for, user_id, tg_user.get("language_code")))
    periods.set_zone(await db_call(periods.user_zone_name, user_id), user_id)
    return CurrentUser(id=user_id, first_name=tg_user.get("first_name", ""), username=tg_user.get("username"))


def entry_json(entry: dict) -> dict:
    return {
        "id": entry["id"],
        "amount_minor": entry["amount_minor"],
        "type": entry["type"],
        "category": entry["category"],
        "category_label": entry["category_name"],
        "account": entry["account"],
        "account_label": entry.get("account_name") or catalog.account_label(entry["account"]),
        "to_account": entry.get("to_account"),
        "to_account_label": (entry.get("to_account_name") or catalog.account_label(entry["to_account"]))
        if entry.get("to_account") else None,
        "note": entry["note"] or "",
        "created_at": entry["created_at"] + "Z",  # stored as naive UTC
        "occurred_at": entry["occurred_at"] + "Z",
        "date": periods.local_date_of(entry["occurred_at"]).isoformat(),  # local date it happened
    }


async def notify_warning(request: Request, user_id: int, warning):
    """A budget warning from the Mini App also arrives as a bot message, like in the bot."""
    if not warning:
        return
    try:
        await request.app.state.application.bot.send_message(chat_id=user_id, text=budget_warning_text(warning))
    except Exception as e:
        logger.warning(f"Couldn't send budget warning to {user_id}: {e}")


def validation_response(e: ValidationError):
    return JSONResponse(status_code=422, content={"error": str(e), "field": e.field})


# --- language -----------------------------------------------------------------
def language_json(code: str) -> dict:
    """Everything the app needs to show itself in one language."""
    loc = i18n.locale(code)
    return {"lang": code, "dir": i18n.direction(code), "decimal": loc.DECIMAL, "group": loc.GROUP,
            "strings": app_strings(code),
            "languages": [{"code": c, "name": n} for c, n in i18n.NAMES.items()]}


@router.get("/strings")
async def strings(lang: str = ""):
    """The app's texts before it knows who is asking (the first screen and its errors).
    No user data, so no sign-in."""
    return language_json(i18n.detect(lang))


# --- me / summary -------------------------------------------------------------
async def setup_json(user_id: int) -> dict:
    """"setup": the question a new user is on, or None. "welcome": their welcome, until seen."""
    step = await db_call(prefs.setup_step, user_id)
    out = {"setup": None, "welcome": None}
    if step:
        detected = i18n.current()
        out["setup"] = {"step": step, "prompt": t("onboard.language", lang="en"),
                        "languages": [{"code": c, "label": f"{i18n.FLAGS[c]} {i18n.NAMES[c]}"}
                                      for c in sorted(i18n.CODES, key=lambda c: c != detected)]}
    elif await db_call(prefs.welcome_pending, user_id):
        out["welcome"] = {"text": html.unescape(re.sub(r"<[^>]+>", "", t("start.welcome"))),
                          "button": t("start.open_app")}
    return out


@router.post("/welcomed")
async def welcomed(user: CurrentUser = Depends(current_user)):
    await db_call(prefs.set_welcome_pending, user.id, False)
    return {"ok": True}


@router.get("/me")
async def me(user: CurrentUser = Depends(current_user)):
    settings = await db_call(prefs.get_prefs, user.id)
    settings["news_enabled"] = await db_call(prefs.news_enabled, user.id)
    catalog_json = catalog.as_json()
    return {
        "user": {"id": user.id, "first_name": user.first_name, "username": user.username},
        "settings": settings,
        **language_json(i18n.current()),
        **await setup_json(user.id),
        "currencies": catalog_json["currencies"],
        "types": catalog_json["types"],
        "categories": await db_call(categories.as_json, user.id),
        # Every account with its label, balance and default flag.
        "accounts": await db_call(accounts.overview, user.id),
        "default_account": await db_call(accounts.get_default_account, user.id),
    }


@router.get("/summary")
async def summary(period: str = Query("week", pattern="^(week|month)$"),
                  date_from: Optional[str] = Query(None, alias="from"),
                  date_to: Optional[str] = Query(None, alias="to"),
                  user: CurrentUser = Depends(current_user)):
    try:
        return await db_call(summaries.summary, user.id, period, date_from, date_to)
    except ValueError:
        raise HTTPException(422, detail={"error": t("api.bad_dates")})


@router.get("/income")
async def income(period: str = Query("week", pattern="^(week|month)$"), user: CurrentUser = Depends(current_user)):
    """The Income screen: total, change vs the period before, and income by source."""
    return await db_call(summaries.income_overview, user.id, period)


# --- transactions ----------------------------------------------------------------
class NewEntry(BaseModel):
    amount: Amount
    type: str = "expense"
    category: str
    account: Optional[str] = None
    note: Optional[str] = ""
    date: Optional[str] = None  # local YYYY-MM-DD it happened; default today
    repeat: Optional[str] = None  # "weekly" / "monthly": also create a recurring entry from it


class EntryChanges(BaseModel):
    amount: Optional[Amount] = None
    type: Optional[str] = None
    category: Optional[str] = None
    account: Optional[str] = None
    to_account: Optional[str] = None  # transfers only
    note: Optional[str] = None
    date: Optional[str] = None


class NewTransfer(BaseModel):
    amount: Amount
    from_account: str
    to_account: str
    note: Optional[str] = ""
    date: Optional[str] = None


@router.get("/transactions")
async def list_transactions(cursor: Optional[str] = None, type: Optional[str] = None,
                            category: Optional[str] = None, account: Optional[str] = None,
                            date_from: Optional[str] = Query(None, alias="from"),
                            date_to: Optional[str] = Query(None, alias="to"),
                            q: Optional[str] = None, user: CurrentUser = Depends(current_user)):
    try:
        items, next_cursor = await db_call(
            transactions.list_entries, user.id, cursor, type or None, category or None, account or None,
            date_from or None, date_to or None, (q or "").strip() or None,
        )
    except ValidationError as e:
        return validation_response(e)
    except ValueError:
        raise HTTPException(422, detail={"error": t("api.bad_dates")})
    return {"items": [entry_json(e) for e in items], "next_cursor": next_cursor}


@router.post("/transactions", status_code=201)
async def create_transaction(body: NewEntry, request: Request, user: CurrentUser = Depends(current_user)):
    try:
        if body.repeat and body.repeat not in recurring.FREQUENCIES:
            raise ValidationError(t("error.repeat"), "repeat")
        amount_minor = parse_amount_minor(body.amount)
        account = body.account or await db_call(accounts.fallback_account, user.id)
        entry, warning = await db_call(
            transactions.add_entry, user.id, amount_minor, body.type, body.category, account, body.note or "",
            body.date or None,
        )
        rule = None
        if body.repeat:
            rule = await db_call(recurring.create_from_entry, user.id, entry["id"], body.repeat)
    except ValidationError as e:
        return validation_response(e)
    await notify_warning(request, user.id, warning)
    return {"entry": entry_json(entry), "warning": warning, "recurring": rule}


@router.post("/transfers", status_code=201)
async def create_transfer(body: NewTransfer, user: CurrentUser = Depends(current_user)):
    """Move money between two of the user's accounts (not income, not an expense)."""
    try:
        entry = await db_call(transactions.add_transfer, user.id, parse_amount_minor(body.amount),
                              body.from_account, body.to_account, body.note or "", body.date or None)
    except ValidationError as e:
        return validation_response(e)
    return {"entry": entry_json(entry), "warning": None}


@router.patch("/transactions/{entry_id}")
async def edit_transaction(entry_id: int, body: EntryChanges, request: Request,
                           user: CurrentUser = Depends(current_user)):
    try:
        changes = body.model_dump(exclude_unset=True, exclude_none=True)
        if "amount" in changes:
            changes["amount_minor"] = parse_amount_minor(changes.pop("amount"))
        if "type" in changes:
            changes["type_"] = changes.pop("type")
        if "date" in changes:
            changes["day"] = changes.pop("date")
        entry, warning = await db_call(_update, user.id, entry_id, changes)
    except ValidationError as e:
        return validation_response(e)
    if entry is None:
        raise HTTPException(404, detail={"error": t("error.no_entry")})
    await notify_warning(request, user.id, warning)
    return {"entry": entry_json(entry), "warning": warning}


def _update(user_id, entry_id, changes):
    type_ = changes.pop("type_", None)
    if type_ is not None:
        changes["type"] = type_
    return transactions.update_entry(user_id, entry_id, **changes)


@router.delete("/transactions/{entry_id}")
async def delete_transaction(entry_id: int, user: CurrentUser = Depends(current_user)):
    if not await db_call(transactions.delete_entry, user.id, entry_id):
        raise HTTPException(404, detail={"error": t("error.no_entry")})
    return {"deleted": entry_id}


class QuickText(BaseModel):
    text: str


@router.post("/quick")
async def quick(body: QuickText, request: Request, user: CurrentUser = Depends(current_user)):
    """Quick entry, same rules as the bot. Without a category word, returns what was
    understood so the app can open the Add screen with it filled in."""
    try:
        parsed = quick_entry.parse(body.text, categories=await db_call(quick_entry.user_categories, user.id),
                                   accounts=await db_call(quick_entry.user_accounts, user.id))
    except ValidationError as e:
        return validation_response(e)
    if parsed is None:
        return JSONResponse(status_code=422, content={"error": t("api.quick_needs_amount"), "field": "text"})
    draft = {"amount_minor": parsed.amount_minor, "type": parsed.type, "category": parsed.category,
             "account": parsed.account, "note": parsed.note, "date": parsed.day.isoformat() if parsed.day else None}
    if not parsed.category:
        return {"entry": None, "draft": draft, "warning": None}
    account = parsed.account or await db_call(accounts.fallback_account, user.id)
    try:
        entry, warning = await db_call(transactions.add_entry, user.id, parsed.amount_minor, parsed.type,
                                       parsed.category, account, parsed.note, parsed.day)
    except ValidationError as e:
        return validation_response(e)
    await notify_warning(request, user.id, warning)
    return {"entry": entry_json(entry), "draft": None, "warning": warning}


class NewCategory(BaseModel):
    type: str
    name: str


class CategoryEdit(BaseModel):
    name: Optional[str] = None
    hidden: Optional[bool] = None


@router.get("/categories")
async def get_categories(user: CurrentUser = Depends(current_user)):
    return {"categories": await db_call(categories.as_json, user.id)}


@router.post("/categories", status_code=201)
async def add_category(body: NewCategory, user: CurrentUser = Depends(current_user)):
    try:
        await db_call(categories.add_category, user.id, body.type, body.name)
    except ValidationError as e:
        return validation_response(e)
    return {"categories": await db_call(categories.as_json, user.id)}


@router.patch("/categories/{type_}/{key}")
async def edit_category(type_: str, key: str, body: CategoryEdit, user: CurrentUser = Depends(current_user)):
    """Rename, hide (hidden: true) or show again (hidden: false)."""
    try:
        if body.name is not None:
            await db_call(categories.rename_category, user.id, type_, key, body.name)
        if body.hidden is not None:
            await db_call(categories.set_hidden, user.id, type_, key, body.hidden)
    except ValidationError as e:
        return validation_response(e)
    return {"categories": await db_call(categories.as_json, user.id)}


@router.post("/export")
async def export_csv(request: Request, user: CurrentUser = Depends(current_user)):
    """The bot sends the CSV into the user's chat (Mini Apps can't reliably download files)."""
    from app.bot.settings_ui import send_export

    await send_export(request.app.state.application.bot, user.id)
    return {"sent": True}


@router.get("/recurring")
async def list_recurring(user: CurrentUser = Depends(current_user)):
    return {"recurring": await db_call(recurring.list_rules, user.id)}


@router.delete("/recurring/{rule_id}")
async def delete_recurring(rule_id: int, user: CurrentUser = Depends(current_user)):
    if not await db_call(recurring.delete_rule, user.id, rule_id):
        raise HTTPException(404, detail={"error": t("error.no_rule")})
    return {"deleted": rule_id}


# --- budgets / accounts / settings -----------------------------------------------------
class BudgetChange(BaseModel):
    category: str
    limit: Optional[Amount] = None  # None or 0 removes the limit


@router.get("/budgets")
async def get_budgets(user: CurrentUser = Depends(current_user)):
    return {"budgets": await db_call(budgets.overview, user.id)}


@router.put("/budgets")
async def put_budget(body: BudgetChange, user: CurrentUser = Depends(current_user)):
    try:
        await db_call(categories.check_active, user.id, "expense", body.category)
        limit = None if body.limit in (None, "", 0, "0") else parse_amount_minor(body.limit)
        await db_call(budgets.set_limit, user.id, body.category, limit)
    except ValidationError as e:
        return validation_response(e)
    return {"budgets": await db_call(budgets.overview, user.id)}


class AccountChange(BaseModel):
    default_account: str


class NewAccount(BaseModel):
    name: str


class AccountEdit(BaseModel):
    name: Optional[str] = None
    archived: Optional[bool] = None


async def _accounts_response(user_id: int):
    return {"accounts": await db_call(accounts.overview, user_id),
            "default_account": await db_call(accounts.get_default_account, user_id)}


@router.get("/accounts")
async def get_accounts(user: CurrentUser = Depends(current_user)):
    return await _accounts_response(user.id)


@router.put("/accounts")
async def put_accounts(body: AccountChange, user: CurrentUser = Depends(current_user)):
    """Set the default account."""
    try:
        await db_call(accounts.set_default_account, user.id, body.default_account)
    except ValidationError as e:
        return validation_response(e)
    return await _accounts_response(user.id)


@router.post("/accounts", status_code=201)
async def add_account(body: NewAccount, user: CurrentUser = Depends(current_user)):
    try:
        await db_call(accounts.add_account, user.id, body.name)
    except ValidationError as e:
        return validation_response(e)
    return await _accounts_response(user.id)


@router.patch("/accounts/{key}")
async def edit_account(key: str, body: AccountEdit, user: CurrentUser = Depends(current_user)):
    """Rename, archive (archived: true) or restore (archived: false) an account."""
    try:
        if body.name is not None:
            await db_call(accounts.rename_account, user.id, key, body.name)
        if body.archived is not None:
            await db_call(accounts.set_archived, user.id, key, body.archived)
    except ValidationError as e:
        return validation_response(e)
    return await _accounts_response(user.id)


class SettingsChange(BaseModel):
    currency: Optional[str] = None
    recap_enabled: Optional[bool] = None
    monthly_recap_enabled: Optional[bool] = None
    timezone: Optional[str] = None  # IANA name, e.g. Europe/Berlin (the app sends the phone's own)
    language: Optional[str] = None  # one of app.i18n.CODES
    news_enabled: Optional[bool] = None


@router.put("/settings")
async def put_settings(body: SettingsChange, request: Request, user: CurrentUser = Depends(current_user)):
    was_onboarded = await db_call(prefs.is_onboarded, user.id)
    try:
        if body.language is not None:
            await db_call(prefs.set_language, user.id, body.language)
            i18n.set_language(body.language)
            from app.bot.settings_ui import apply_menu_button

            await apply_menu_button(request.app.state.application.bot, user.id)
        settings = await db_call(prefs.set_prefs, user.id, body.currency, body.recap_enabled,
                                 body.monthly_recap_enabled, body.timezone)
    except ValidationError as e:
        return validation_response(e)
    if body.news_enabled is not None:
        await db_call(prefs.set_news, user.id, body.news_enabled)
    settings["news_enabled"] = await db_call(prefs.news_enabled, user.id)
    periods.set_zone(settings["timezone"], user.id)
    if settings["onboarded"]:
        await db_call(accounts.ensure_accounts, user.id)
        if not was_onboarded:   # setup finished in the app: the welcome follows
            await db_call(prefs.set_welcome_pending, user.id, True)
    return {"settings": settings}
