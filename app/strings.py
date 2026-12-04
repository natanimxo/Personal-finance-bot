"""Every piece of text the bot (and the API) shows to users, in one place.

Code never writes user-facing text inline: it calls t("key", name=value), in the
language in force (app/i18n.py). English is here; every other language is a
module in app/locales/ with the same keys and {placeholders}. The keys are
grouped by screen. Values are Telegram HTML: keep the tags, and pass dynamic values in
already escaped (the callers do).

Placeholders use str.format, so dates can carry their own format:
"{day:%a %d %b}". tests/test_strings.py checks every key the code uses exists,
and that every translation has the same keys and placeholders as EN. After
changing a text, run scripts/translations_doc.py to refresh docs/TRANSLATIONS.md.
"""
import logging
import string
from datetime import date

from app import i18n

logger = logging.getLogger(__name__)

EN = {}

# --- the main menu -------------------------------------------------------------------
EN.update({
    "menu.add": "➕ Add Expense",
    "menu.add_income": "💵 Add Income",
    "menu.history": "📋 History",
    "menu.summary": "📊 Summary",
    "menu.budgets": "💰 Budgets",
    "menu.accounts": "🏦 Accounts",
    "menu.help": "❓ Help",
    "menu.settings": "⚙️ Settings",
    "menu.cancel": "❌ Cancel",
    "menu.open_app": "📱 Open app",
    "menu.button": "Open app",  # Telegram's menu button next to the message box
    "menu.hint": "👇 Menu",
})

# --- words and replies used on many screens ------------------------------------------
EN.update({
    "common.back": "↩️ Back",
    "common.try_again": "{error} Try again, or tap {cancel}.",
    "common.try_another_name": "{error} Try another name, or tap {cancel}.",
    "common.tap_cancel": "(Tap {cancel} to stop.)",
    "common.entry_deleted": "That entry was deleted.",
    "common.saved": "Saved",
    "common.saved_line": "✅ Saved.",
    "common.ok": "👍",
    "common.on": "on",
    "common.off": "off",
})

# --- first start: currency and timezone ----------------------------------------------
EN.update({
    "onboard.currency": (
        "<b>2/3 · 💱 Which currency do you use?</b>\n"
        "Pick one below, or tap ✏️ Other to type any 3-letter code."
    ),
    "onboard.language": "🌐 Choose your language",
    "lang.choose": "🌐 <b>Choose your language</b>",
    "lang.set": "✅ Language: <b>{name}</b>",
    "onboard.other_currency": "✏️ Other",
    "onboard.type_currency": "✏️ Type your 3-letter currency code, e.g. <code>USD</code>, <code>EUR</code> or <code>INR</code>.",
    "onboard.currency_set": "✅ Currency: <b>{code}</b> (amounts look like {example})",
    "onboard.timezone": (
        "<b>3/3 · 🕐 What's your timezone?</b>\n"
        "It decides when your week and month start and when recaps arrive.\n\n"
        "Tap <b>📍 Share my location</b> below, pick from the list, or type a city "
        "(<code>London</code>, <code>Lagos</code>) or an offset (<code>UTC+3</code>)."
    ),
    "onboard.share_location": "📍 Share my location",
    "onboard.pick_region": "Or pick a region:",
    "onboard.pick_zone": "🕐 Pick your city (or one with the same time):",
    "onboard.regions": "↩️ Regions",
    "onboard.unknown_timezone": (
        "I couldn't find that timezone. Type a city like <code>Berlin</code> or <code>New York</code>, "
        "an offset like <code>UTC-5</code>, or tap 📍 Share my location."
    ),
    "onboard.timezone_set": "✅ Timezone: <b>{zone}</b> ({offset}, it's {time} there now)",
    "onboard.fixed_offset": " · a fixed offset, so no daylight saving",
    "onboard.done": "🎉 All set! Your week starts on Monday and recaps arrive at 08:00 your time.",
    "region.africa": "🌍 Africa",
    "region.americas": "🌎 Americas",
    "region.asia": "🌏 Asia",
    "region.europe": "🇪🇺 Europe",
    "region.oceania": "🌊 Oceania",
    "region.utc": "UTC",
})

# --- /start and Help -----------------------------------------------------------------
EN.update({
    "start.welcome": (
        "👋 <b>Welcome to Wallet Buddy!</b>\n"
        "Track your spending and income for free.\n\n"
        "📱 Tap <b>Open App</b> for the full experience: charts, budgets and easy editing.\n"
        "Or use the buttons below for quick entries right here in the chat."
    ),
    "start.open_app": "📱 Open App",
    "help.text": (
        "<b>How Wallet Buddy works</b>\n\n"
        "<b>Add an entry</b>\n"
        "1️⃣ Tap {add} or {add_income}\n"
        "2️⃣ Type the amount\n"
        "3️⃣ Tap a category\n"
        "4️⃣ Tap an account (skipped when you've set a ⭐ default account)\n"
        "5️⃣ Add a note, or skip it\n\n"
        "Faster: just send <code>500 food lunch</code> or <code>+2000 salary</code>.\n\n"
        "<b>The buttons</b>\n"
        "{add} — log a spend in 3 taps\n"
        "{add_income} — log income in 3 taps\n"
        "{history} — see, edit or delete your entries\n"
        "{summary} — income, expenses, net and savings rate\n"
        "{budgets} — set spending limits &amp; get warned\n"
        "{accounts} — balances per account; add, rename or archive accounts\n"
        "{settings} — currency, timezone, categories, recurring entries, export\n\n"
        "You'll get a weekly and monthly summary.\n\n"
        "Changed your mind? Tap {cancel} at any step, or any menu button.\n\n"
        "📱 For charts and easy editing, tap Open App."
    ),
})

# --- the add-expense / add-income flow -----------------------------------------------
EN.update({
    "flow.ask_expense": "💵 How much did you spend? (just type the number, e.g. 12.50)",
    "flow.ask_income": "💵 How much did you receive? (just type the number, e.g. 500)",
    "flow.example_expense": "12.50",
    "flow.example_income": "500",
    "flow.bad_amount": "{error} Try again, e.g. {example}",
    "flow.pick_category": "Pick a category:",
    "flow.note_prompt": "📅 Date: <b>{when}</b>\nWant to add a quick note? Type it, or tap Skip.",
    "flow.today": "today",
    "flow.day": "{day:%a %d %b %Y}",
    "flow.type_date": "📅 Type the date, e.g. <code>22/11</code> or <code>2026-11-22</code>.",
    "flow.category_chosen": "Category: {label}",
    "flow.which_account": "Which account?",
    "flow.account_chosen": "Account: {name}",
    "flow.note_too_long": "Notes can be up to {max} characters; yours has {length}. Send a shorter one, or tap Skip.",
    "flow.no_note": "⏭️ No note added.",
    "flow.cancelled_inline": "❌ Cancelled.",
    "flow.cancelled": "Cancelled. Nothing was saved.",
    "flow.nothing_to_cancel": "Nothing to cancel.",
    "flow.timed_out": "⌛ That entry timed out and wasn't saved.",
    "flow.dropped": "↩️ Unfinished entry dropped.",
    "date.today": "Today",
    "date.yesterday": "Yesterday",
    "date.other": "📅 Other date",
    "flow.skip": "⏭️ Skip",
})

# --- one saved entry -----------------------------------------------------------------
EN.update({
    "entry.moved": "🔁 Moved {amount} — {from_account} → {to_account}",
    "entry.logged": "{icon} Logged {amount} — {category} ({account})",
    "entry.date_line": "\n📅 {day:%a %d %b %Y}",
    "entry.note_line": "\n📝 {note}",
    "entry.word_logged": "Logged",
    "entry.word_saved": "Saved",
    "entry.word_entry": "Entry",
    "entry.transfer_category": "🔁 Transfer",
    "entry.change_account": "🔁 Change account",
    "entry.moved_to": "Moved to {name}",
    "budget.over": "🚨 You're over budget on {label}: {used}",
    "budget.near": "⚠️ {percent}% of your {label} budget used ({used})",
})

# --- 📊 Summary -----------------------------------------------------------------------
EN.update({
    "summary.pick_period": "Pick a period:",
    "summary.this_week_button": "This Week",
    "summary.this_month_button": "This Month",
    "summary.this_week": "This week",
    "summary.this_month": "This month",
    "summary.header": "📊 <b>{title}</b> (since {since:%a %d %b})",
    "summary.income": "💵 Income: {amount}",
    "summary.expenses": "💸 Expenses: {amount}",
    "summary.net": "⚖️ Net: {amount}",
    "summary.savings_rate": "💹 Savings rate: {rate:.0f}%",
    "summary.by_category": "<b>Expenses by category:</b>",
    "summary.category_line": "• {label}: {amount} ({count}x)",
    "summary.no_expenses": "No expenses in this period.",
})

# --- 🏦 Accounts and transfers ---------------------------------------------------------
EN.update({
    "accounts.title": "🏦 <b>Account balances:</b>",
    "accounts.line": "• {label}: {amount}",
    "accounts.default_mark": " ⭐",
    "accounts.archived": "\n<b>Archived:</b>",
    "accounts.default_note": "\n⭐ = your default account. New entries go there without asking.",
    "accounts.no_default": "\nSet a default account and new entries skip the account step.",
    "accounts.transfer_button": "🔁 Transfer",
    "accounts.default_button": "⭐ Set default",
    "accounts.add_button": "➕ Add",
    "accounts.rename_button": "✏️ Rename",
    "accounts.archive_button": "🗄️ Archive",
    "accounts.restore_button": "♻️ Restore an archived account",
    "accounts.pick_default": "Pick your default account:",
    "accounts.choose_one": "Choose one:",
    "accounts.default_set": "⭐ Default account set to {name}",
    "accounts.which_restore": "♻️ Which account do you want back?",
    "accounts.which_rename": "✏️ Which account do you want to rename?",
    "accounts.which_archive": "🗄️ Which account do you want to archive? Its history and balance stay.",
    "accounts.archived_toast": "Archived",
    "accounts.restored_toast": "Restored",
    "accounts.archived_done": "🗄️ Archived {name}.",
    "accounts.restored_done": "♻️ {name} is back.",
    "accounts.new_prompt": "➕ What's the new account called? (e.g. <i>Savings</i> or <i>PayPal</i>)",
    "accounts.rename_prompt": "✏️ New name for {name}? Its history and balance stay.",
    "accounts.added": "✅ Added {name}.",
    "accounts.renamed": "✅ Renamed to {name}.",
    "transfer.need_two": "You need two accounts to move money between. Add one first.",
    "transfer.from": "🔁 <b>Transfer</b>\nMove money <b>from</b> which account?",
    "transfer.to": "🔁 From <b>{name}</b> <b>to</b> which account?",
    "transfer.pair": "🔁 {from_account} → {to_account}",
    "transfer.how_much": "How much? (e.g. 500)",
})

# --- 💰 Budgets -------------------------------------------------------------------------
EN.update({
    "budgets.title": "💰 <b>Your monthly budgets:</b>",
    "budgets.line": "• {label}: {amount}",
    "budgets.none": "None set yet.",
    "budgets.set_button": "➕ Set a budget",
    "budgets.pick_category": "Pick a category to set a budget for:",
    "budgets.type_limit": "Type the monthly limit, e.g. 200",
    "budgets.bad_amount": "{error} Try again, e.g. 200",
    "budgets.saved": "✅ Budget for {label} set to {amount} a month",
})

# --- 📋 History ----------------------------------------------------------------------
EN.update({
    "history.all": "All",
    "history.expense": "Expenses",
    "history.income": "Income",
    "history.transfer": "Transfers",
    "history.empty": "📋 No transactions yet. Tap {add} or {add_income}, or just send <code>500 food lunch</code>.",
    "history.empty_expense": "📋 No expenses yet.",
    "history.empty_income": "📋 No income yet.",
    "history.empty_transfer": "📋 No transfers yet.",
    "history.header": "📋 <b>{label}</b> · {first}–{last}, newest first",
    "history.tap_number": "Tap a number to edit or delete it.",
    "history.line": "<b>{n}.</b> {day:%d %b}  {what}{note}",
    "history.transfer_what": "🔁 {amount} {from_account} → {to_account}",
    "history.entry_what": "{amount} {category}",
    "history.note": " — {note}",
    "history.newer": "⬅️ Newer",
    "history.older": "Older ➡️",
    "history.edit": "✏️ Edit",
    "history.delete": "🗑️ Delete",
    "history.back_to_list": "↩️ Back to the list",
    "history.deleted": "🗑️ Deleted.",
    "history.deleted_toast": "Deleted",
    "history.gone_toast": "Already gone",
})

# --- ✏️ Editing an entry -----------------------------------------------------------------
EN.update({
    "edit.to": "➡️ To",
    "edit.category": "🏷️ Category",
    "edit.amount": "💵 Amount",
    "edit.from": "⬅️ From",
    "edit.account": "🏦 Account",
    "edit.date": "📅 Date",
    "edit.note": "📝 Note",
    "edit.repeat": "🔁 Repeat",
    "edit.done": "✅ Done",
    "edit.editing": "✏️ <b>Editing</b>\n{line}{extra}\n\nWhat do you want to change?",
    "edit.prompt_amount": "Type the new amount (now {amount}).",
    "edit.prompt_note": "Type the new note (up to {max} characters), or send <code>-</code> to clear it.",
    "edit.prompt_date": "Type the date it happened, e.g. <code>22/11</code> or <code>2026-11-22</code>.",
})

# --- quick entry ("500 food lunch") -------------------------------------------------------
EN.update({
    "quick.undo": "↩️ Undo",
    "quick.bad": "{error} For example: <code>500 food lunch</code>",
    "quick.which_category": "{amount}: which category?",
    "quick.not_waiting": "That entry is no longer waiting. Send it again.",
    "quick.already_removed": "Already removed.",
    "quick.undone_toast": "Undone",
    "quick.undone": "↩️ Undone: {line}",
})

# --- 🔁 Recurring entries ------------------------------------------------------------------
EN.update({
    "recurring.weekly": "Weekly",
    "recurring.monthly": "Monthly",
    "recurring.every_weekly": "every week",
    "recurring.every_monthly": "every month",
    "recurring.repeating_toast": "Repeating",
    "recurring.now_repeats": (
        "🔁 This now repeats {every}. The next one is logged on {day:%a %d %b %Y}.\n"
        "Manage repeats in ⚙️ Settings → 🔁 Recurring."
    ),
    "recurring.rule_line": "{amount} {label}{note}, {every} (next {day:%d %b})",
    "recurring.title": "🔁 <b>Recurring entries</b>",
    "recurring.empty": (
        "🔁 <b>Recurring entries</b>\n\nNone yet. To repeat an entry (rent, salary, a subscription), "
        "open it from 📋 History → ✏️ Edit → 🔁 Repeat."
    ),
    "recurring.stop": "🗑️ Stop #{n}",
    "recurring.stopped": "Stopped. Past entries stay.",
    "recurring.already_stopped": "Already stopped.",
    "recurring.logged": "🔁 <b>Recurring</b>\n{line}",
})

# --- ⚙️ Settings ---------------------------------------------------------------------------
EN.update({
    "settings.screen": (
        "⚙️ <b>Settings</b>\n\n"
        "🌐 Language: <b>{language}</b>\n"
        "💱 Currency: <b>{currency}</b> (amounts look like {example})\n"
        "🕐 Timezone: <b>{zone}</b> ({offset}, now {time})\n"
        "🔔 Weekly recap (Monday 08:00): <b>{weekly}</b>\n"
        "🗓️ Monthly recap (the 1st): <b>{monthly}</b>"
    ),
    "settings.not_set": "not set",
    "settings.language_button": "🌐 Language",
    "settings.news_button": "📢 News & offers: {state}",
    "settings.news_on": "News & offers are on.",
    "settings.news_off": "News & offers are off.",
    "settings.currency_button": "💱 Change currency",
    "settings.timezone_button": "🕐 Change timezone",
    "settings.weekly_button": "🔔 Weekly recap {state}",
    "settings.monthly_button": "🗓️ Monthly recap {state}",
    "settings.categories_button": "🏷️ Categories",
    "settings.recurring_button": "🔁 Recurring entries",
    "settings.export_button": "📤 Export CSV",
    "settings.pick_currency": "💱 Pick your currency:",
    "settings.another_code": "✏️ Another code",
    "settings.currency_toast": "Currency: {code}",
    "settings.currency_set": "✅ Currency set to {code}.",
    "settings.weekly_on": "Weekly recap on",
    "settings.weekly_off": "Weekly recap off",
    "settings.monthly_on": "Monthly recap on",
    "settings.monthly_off": "Monthly recap off",
    "settings.type_currency": "✏️ Type the 3-letter currency code, e.g. <code>USD</code> or <code>MXN</code>.",
    "settings.export_caption": "📤 All your entries. Opens in Excel and Google Sheets.",
    "settings.export_preparing": "Preparing your file…",
})

# --- 🏷️ Categories -----------------------------------------------------------------------
EN.update({
    "categories.expense": "Expense",
    "categories.income": "Income",
    "categories.title": "🏷️ <b>{kind} categories</b>",
    "categories.line": "• {name}",
    "categories.hidden": "<b>Hidden</b> (past entries still count in summaries):",
    "categories.add_button": "➕ Add",
    "categories.rename_button": "✏️ Rename",
    "categories.hide_button": "🙈 Hide",
    "categories.show_button": "👁️ Show a hidden one",
    "categories.other_button": "↔️ {kind} categories",
    "categories.settings_button": "↩️ Settings",
    "categories.which_rename": "✏️ Rename which category?",
    "categories.which_hide": "🙈 Hide which category? Its past entries still count.",
    "categories.which_show": "👁️ Show which category again?",
    "categories.hidden_toast": "Hidden",
    "categories.visible_toast": "Visible again",
    "categories.rename_prompt": "✏️ New name for {name}? Its past entries keep it. Emoji welcome, e.g. <i>🏠 Rent</i>.",
    "categories.new_prompt_expense": "➕ Name the new expense category, e.g. <i>🏠 Rent</i> or <i>📚 School fees</i>.",
    "categories.new_prompt_income": "➕ Name the new income category, e.g. <i>🏠 Rent</i> or <i>📚 School fees</i>.",
    "categories.added": "✅ Added {name}.",
    "categories.renamed": "✅ Renamed to {name}.",
})

# --- the "/" command list and the Mini App tip ---------------------------------------------
EN.update({
    "bot.description": "Track your spending and income for free: quick entries in the chat, budgets with warnings, recaps and a Mini App with charts.",
    "bot.short_description": "Personal finance\nFeedback 📥 @natanimxo",
    "cmd.start": "Welcome and the menu",
    "cmd.help": "How the bot works",
    "cmd.settings": "Currency, timezone, recaps",
    "cmd.language": "Change the language",
    "cmd.export": "Get all your entries as a CSV file",
    "cmd.cancel": "Drop the entry you're working on",
    "cmd.recap_now": "Preview your weekly recap (admin)",
    "cmd.backup_now": "Make a backup now (admin)",
    "cmd.gate_status": "Channel gate: status and numbers (admin)",
    "cmd.gate_list": "Channel gate: the channels (admin)",
    "cmd.gate_schedule": "Channel gate: upcoming schedule (admin)",
    "cmd.gate_stats": "Channel gate: numbers for the last n days (admin)",
    "cmd.gate_test": "Channel gate: send me what a blocked user sees (admin)",
    "cmd.announce_languages": "Tell existing users about the new languages (admin)",
    "cmd.broadcast": "Send a message to users (reply to it) (admin)",
    "cmd.broadcast_test": "Send a broadcast to yourself only (admin)",
    "cmd.broadcasts": "Past broadcasts and their numbers (admin)",
    "cmd.broadcast_cancel": "Stop a broadcast (admin)",
    "cmd.reset_me": "Redo my own first-time setup (admin)",
    "admin.bc_send_me": "Send me the message now (text, photo or video). Or reply to one with /broadcast.",
    "admin.bc_album": "Albums can\'t be broadcast. Send a single photo or video instead.",
    "admin.bc_preview": "👇 This is exactly what people will get:",
    "admin.bc_who": "Who should get it?",
    "admin.bc_audience_all": "All users",
    "admin.bc_by_language": "By language",
    "admin.bc_audience_active": "Active in last 30 days",
    "admin.bc_audience_test": "Only you (test)",
    "admin.bc_which_languages": "Pick one or more languages, then Next.",
    "admin.bc_pick_one": "Pick at least one language.",
    "admin.bc_next": "Next ➡️",
    "admin.bc_ask_button": "Add a link button? Send it as <code>Button text | https://link</code>",
    "admin.bc_no_button": "No button",
    "admin.bc_bad_button": "Send it as <code>Button text | https://link</code> (text up to 64 characters).",
    "admin.bc_confirm": "<b>{audience}</b>: {count} people will receive it ({skipped} opted out are skipped).\n\nSend now?",
    "admin.bc_nobody": "Nobody would receive it ({skipped} opted out). Nothing was sent.",
    "admin.bc_confirm_button": "✅ Confirm",
    "admin.bc_cancel_button": "✖️ Cancel",
    "admin.bc_cancelled": "Cancelled. Nothing was sent.",
    "admin.bc_when": "Send it now, or schedule it?\nKeep the original message in this chat until it has gone out.",
    "admin.bc_now_button": "🚀 Send now",
    "admin.bc_schedule_button": "🕒 Schedule",
    "admin.bc_ask_time": "When? Your timezone is <b>{zone}</b>.\nFor example <code>2026-12-24 09:00</code>, <code>tomorrow 09:00</code> or <code>18:30</code>.",
    "admin.bc_bad_time": "I need a time in the future ({zone}), like <code>2026-12-24 09:00</code> or <code>18:30</code>.",
    "admin.bc_scheduled": "🕒 Broadcast #{id} is scheduled for {when} ({zone}).\n/broadcast_cancel {id} stops it.",
    "admin.bc_started": "📣 Sending broadcast #{id}. /broadcast_cancel stops it.",
    "admin.bc_old": "That broadcast was already sent or cancelled.",
    "admin.bc_done": "📣 Broadcast #{id} finished.",
    "admin.bc_cancelled_one": "✋ Broadcast #{id} stopped.",
    "admin.bc_source_gone": "⚠️ Broadcast #{id} stopped: I can no longer copy the original message (was it deleted?).",
    "admin.bc_numbers": "Sent {sent} · blocked {blocked} · failed {failed} · opted out {skipped} · left {left}",
    "admin.bc_clicks": "tapped the button {clicked}",
    "admin.bc_row": "<b>#{id}</b> · {when} · {status} · {audience}\n“{snippet}”",
    "admin.bc_none": "No broadcasts yet.",
    "admin.bc_which": "Which one? {ids}. Send /broadcast_cancel with its number.",
    "admin.bc_nothing_to_cancel": "No broadcast is being sent or scheduled with that number.",
    "admin.reset_done": "🔄 Your setup is cleared (language, currency, timezone). Your data is untouched. "
                        "Send /start to go through it like a new user.",
    "announce.languages": "🌐 <b>Wallet Buddy now speaks your language!</b>\nChoose English, አማርኛ, Kiswahili, "
                          "العربية, Español, Português, Français or Русский.",
    "announce.button": "🌐 Choose language",
    "admin.announce_preview": "👆 This is the message. {count} people haven't had it yet.",
    "admin.announce_send": "📣 Send to {count}",
    "admin.announce_started": "📣 Sending… you'll get the numbers when it's done.",
    "admin.announce_running": "It is already being sent.",
    "admin.announce_nobody": "Everyone who can get it already has.",
    "admin.announce_done": "📣 Done. Sent: {sent} · blocked the bot: {blocked} · failed: {failed} · "
                           "unconfirmed: {unsure}\nRun /announce_languages again to retry the failed ones.",
    "cmd.gate_links": "Channel gate: check the join links (admin)",
    "cmd.gate_add": "Channel gate: add a channel (admin)",
    "cmd.gate_remove": "Channel gate: remove a channel (admin)",
    "cmd.gate_on": "Channel gate: turn on (admin)",
    "cmd.gate_off": "Channel gate: turn off (admin)",
    "hint.mini_app": (
        "💡 <b>Tip:</b> the Mini App is quicker than typing here: add entries in one screen, "
        "see charts, filter your history and edit anything."
    ),
    "hint.open_app": "📱 Open the app",
})

# --- the channel gate ----------------------------------------------------------------------
EN.update({
    # What users see. Never explain how the gate works (no periods, days, schedule or
    # other channels): only the current channel's name, on the Join button.
    "gate.text": "👋 Welcome to Wallet Buddy!\nIt's completely free. Just join our channel to get started.",
    "gate.text_left": "Looks like you left {name}. Rejoin to keep using Wallet Buddy. Your data is safe.",
    "gate.app_title": "🔓 One quick step",
    "gate.app_body": "Wallet Buddy is free to use. Join our community channel to unlock it.",
    "gate.join": "📢 Join {name}",
    "gate.subscribed": "✅ I've joined",
    "gate.youre_in": "✅ You're in! Welcome to Wallet Buddy.",
    "gate.confirmed": "✅ You're in! Welcome to Wallet Buddy.",
    "gate.get_started": "Tap a button to get started.",
    "gate.still_not": "We couldn't find you in the channel yet. Tap Join, then try again.",
    "gate.alert_not_admin": (
        "⚠️ <b>Channel gate</b>: the bot isn't an administrator of {channels} (or can't see the "
        "channel at all), so it can't check who joined. Users are let through until you add the bot "
        "as an admin there."
    ),
    "gate.alert_no_invite": (
        "⚠️ <b>Channel gate</b>: the bot can't make an invite link for {channels}. Give it the "
        "\"Invite users via link\" admin right there, then send /gate_on again. Until then the join "
        "screen has no Join button."
    ),
    "gate.status_title": "🔐 <b>Channel gate</b>: {state}",
    "gate.status_on": "on",
    "gate.status_off": "off (nobody is checked; /gate_on to start)",
    "gate.stats_title": "📈 <b>Channel gate, last {days} day(s)</b>",
    "gate.stats_how": "Send /gate_stats followed by a number of days, e.g. <code>/gate_stats 30</code>.",
    "gate.list_line": "{number}. {title} (<code>{chat_id}</code>) · bot admin {admin} · invite link {invite}",
    "gate.yes": "✅",
    "gate.no": "❌",
    "gate.unknown": "❓",
    "gate.count_title": "<b>{number}. {title}</b>",
    "gate.count_line": (
        "   required now {required} · shown {shown} · joined via bot {joined_via_bot} · "
        "already members {already_member} · left {left} · rejoined {rejoined} · subscribed now {subscribed}"
    ),
    "gate.rules": (
        "One schedule for everyone, no free period: each {period}-day period has one channel, "
        "in list order from the start channel, round again."
    ),
    "gate.current": (
        "📅 <b>Now:</b> {title} · period {n}, {start:%d %b %Y %H:%M} – {end:%d %b %Y %H:%M}, {days} days left\n"
        "⏭️ <b>Next:</b> {next}"
    ),
    "gate.schedule_title": "🗓️ <b>Channel schedule</b> (times in {zone})",
    "gate.schedule_line": "{n}. {title}: {start:%d %b %Y %H:%M} – {end:%d %b %Y %H:%M}",
    "gate.schedule_now": " ← now, {days} days left",
    "gate.list_empty": "No channels yet. Forward a post from a channel to me, then reply to it with /gate_add.",
    "gate.reason_not_admin": "the bot is not an admin there",
    "gate.reason_no_invite": "the bot doesn't have the “Invite users via link” right",
    "gate.reason_removed": "the bot was removed from the channel",
    "gate.reason_demoted": "the bot is no longer an admin",
    "gate.reason_link": "no working invite link could be made",
    "gate.health_broken_current": "❌ Join link broken in {channel}: {reason} — gate paused. Users are let through until it is fixed; I check again by myself.",
    "gate.health_broken_next": "❌ Join link broken in {channel} (next in the rotation): {reason}. The gate keeps running on the current channel.",
    "gate.health_fixed": "✅ Fixed: the join link in {channel} works again.",
    "gate.rotation_warning": "⚠️ The channel switches to {channel} in {days} day(s) and it isn't ready: {reason}. If it is still broken on the switch day, everyone stays on {current}.",
    "gate.rotation_held": "⏸ The new period started but {channel} isn't ready ({reason}). Everyone stays on {previous} until it is fixed.",
    "gate.nobody_through": "⚠️ Nobody is getting through the gate: {shown} users were shown the join screen in the last {hours} hours and none got in. Check the join link (/gate_test).",
    "gate.test_title": "🧪 <b>Gate test</b> · {channel}\nThe message above is exactly what a blocked user sees. Tap Join to try the link.",
    "gate.test_link": "🔗 {link}\nLink: {state}",
    "gate.test_ok": "✅ valid: permanent, no member limit, no join request, not revoked",
    "gate.test_bad": "❌ {state}",
    "gate.test_bot": "Bot admin {admin} · invite right {invite}",
    "gate.test_health_ok": "Gate: running",
    "gate.test_health_paused": "Gate: ⏸ paused for this channel ({reason}); users are let through",
    "gate.links_title": "🔗 <b>Join links</b>",
    "gate.links_line": "{number}. {title}: {state}",
    "gate.links_ok": "✅ {link}",
    "gate.links_public": "⚠️ no invite link (the bot can't make one); users get {link}",
    "gate.links_none": "❌ no link at all: check the bot is an admin with “Invite users via link”",
    "gate.list_help": "/gate_schedule · /gate_status · /gate_stats n · /gate_add (reply to a forwarded channel post) · /gate_remove n · /gate_on · /gate_off · /gate_links",
    "gate.add_how": "Forward any post from the channel to me, then reply to that forwarded post with /gate_add. (Or: /gate_add -100…)",
    "gate.add_not_numeric": "Channels are added by their numeric id, like <code>-1001234567890</code>. Forward a post from the channel and reply to it with /gate_add.",
    "gate.add_already": "That channel is already in the rotation.",
    "gate.add_full": "The rotation already has {max} channels. Remove one first with /gate_remove n.",
    "gate.add_not_admin": "❌ I'm not an administrator of {title} (<code>{chat_id}</code>), so I can't check who joined. Add me as an admin there, then try again.",
    "gate.added": "✅ Added {title} (<code>{chat_id}</code>) as channel {number}.",
    "gate.remove_how": "Send /gate_remove followed by the channel's number from /gate_list, e.g. <code>/gate_remove 2</code>.",
    "gate.removed": "🗑️ Removed {title} (<code>{chat_id}</code>). The channels after it moved up.",
    "gate.turned_on": "🔐 Channel gate is <b>on</b>.",
    "gate.turned_off": "🔓 Channel gate is <b>off</b>. Nobody is checked.",
    "gate.on_without_channels": "⚠️ There are no channels yet, so nobody is checked until you add one with /gate_add.",
})

# --- recaps --------------------------------------------------------------------------------
EN.update({
    "recap.monthly_title": "🗓️ <b>Your {start:%B} recap</b>",
    "recap.weekly_title": "📊 <b>Your weekly recap</b> ({start:%a %d %b} – {last:%a %d %b})",
    "recap.week": "week",
    "recap.month": "month",
    "recap.same": " (same as the {period} before)",
    "recap.up": " (↑ {pct}% vs the {period} before)",
    "recap.down": " (↓ {pct}% vs the {period} before)",
    "recap.income": "💵 Income: {amount}{change}",
    "recap.expenses": "💸 Expenses: {amount}{change}",
    "recap.net": "⚖️ Net: {amount}",
    "recap.savings_rate": "💹 Savings rate: {rate:.0f}%",
    "recap.top": "🏆 Top category: {label}, {amount} ({share}% of spending)",
    "recap.all_categories": "<b>All categories:</b>",
    "recap.category_line": "• {label}: {amount} ({count}x)",
})

# --- admin commands, backups and alerts ----------------------------------------------------
EN.update({
    "admin.recap_empty": "📊 Recap preview: nothing logged between {start:%a %d %b} and {end:%a %d %b}.",
    "admin.backup_written": "🗄️ Backup written: <code>{path}</code>",
    "admin.backup_caption": "🗄️ Database backup {name} ({size_kb:.0f} KB before compression)",
    "admin.restore_too_big": "That file is over 20 MB, which bots can't download. Use the restore command on the server.",
    "admin.restore_checking": "⏳ Checking the file…",
    "admin.restore_failed": "❌ Not restored: {error}. Nothing was changed.",
    "admin.restored": "✅ Restored: {expenses} entries, {users} users, {budgets} budgets.\nMigrations applied: {migrations}.\n",
    "admin.restore_safety_copy": "The previous database was saved first: <code>{path}</code>",
    "admin.error_alert": "⚠️ <b>Bot error</b>{where}\n<code>{error}</code>{skipped}\nFull traceback in the Railway logs.",
    "admin.error_where": " (user {user_id})",
    "admin.error_skipped": "\n{n} more error(s) since the last alert.",
})

# --- rules shared by the bot and the Mini App (validation errors) --------------------------
EN.update({
    "error.not_amount": "That doesn't look like an amount.",
    "error.amount_zero": "The amount has to be more than 0.",
    "error.decimals": "Use at most 2 decimal places.",
    "error.amount_max": "That's more than the maximum of {max:,}.",
    "error.invalid_amount": "Invalid amount.",
    "error.type": "Type must be expense or income.",
    "error.note_length": "Notes can be up to {max} characters.",
    "error.language": "That language is not available.",
    "error.currency": "Currency must be a 3-letter code, like USD or EUR.",
    "error.timezone": "Unknown timezone. Use a name like Europe/Berlin, or a city.",
    "error.date_format": "Use a date like 22/11 or 2026-11-22.",
    "error.date_future": "The date can't be in the future.",
    "error.date_too_old": "That date is too far back.",
    "error.unknown_account": "Unknown account.",
    "error.account_name_empty": "Give the account a name.",
    "error.account_name_length": "Account names can be up to {max} characters.",
    "error.account_name_taken": "You already have an account with that name.",
    "error.account_limit": "You can have up to {max} accounts.",
    "error.last_account": "You need at least one account that isn't archived.",
    "error.same_accounts": "Pick two different accounts.",
    "error.transfer_type": "A transfer can't become income or an expense (or the other way).",
    "error.unknown_category_expense": "Unknown expense category.",
    "error.unknown_category_income": "Unknown income category.",
    "error.unknown_category": "Unknown category.",
    "error.category_name_empty": "Give the category a name.",
    "error.category_name_length": "Category names can be up to {max} characters.",
    "error.category_name_taken": "You already have a category with that name.",
    "error.category_limit_expense": "You can have up to {max} expense categories.",
    "error.category_limit_income": "You can have up to {max} income categories.",
    "error.last_category": "Keep at least one category visible.",
    "error.repeat": "Repeat weekly or monthly.",
    "error.no_entry": "No such entry.",
    "error.repeat_type": "Only income and expenses can repeat.",
    "error.rule_limit": "You can have up to {max} recurring entries.",
    "error.no_rule": "No such recurring entry.",
    "error.cursor": "Invalid cursor.",
})

# --- the Mini App's API ------------------------------------------------------------------------
EN.update({
    "api.open_from_telegram": "Open this page from the bot in Telegram.",
    "api.session_expired": "Your session is invalid or expired. Reopen the app.",
    "api.bad_dates": "Dates must look like 2026-11-23.",
    "api.quick_needs_amount": "Start with an amount, like: 500 food lunch",
    "api.server_error": "Something went wrong. Try again.",
})

# --- the CSV export --------------------------------------------------------------------------------
EN.update({
    "csv.header": "Date,Type,Category,Account,To account,Amount,Currency,Note",
    "csv.transfer": "Transfer",
    "csv.expense": "Expense",
    "csv.income": "Income",
    "csv.filename": "expenses-{day}.csv",
})

# --- the built-in account and category names (user-typed names are never translated) -------------
EN.update({
    "account.cash": "💵 Cash",
    "account.bank": "🏦 Bank",
    "account.card": "💳 Card",
    "account.mobile_money": "📱 Mobile Wallet",
    "category.expense.food": "🍔 Food",
    "category.expense.transport": "🚗 Transport",
    "category.expense.bills": "🧾 Bills",
    "category.expense.shopping": "🛍️ Shopping",
    "category.expense.fun": "🎉 Fun",
    "category.expense.other": "📦 Other",
    "category.income.salary": "💼 Salary",
    "category.income.freelance": "🧑‍💻 Freelance",
    "category.income.business": "🏢 Business",
    "category.income.gift": "🎁 Gift",
    "category.income.other": "📦 Other",
})

# --- the Mini App's screens (sent to the app as a table; plain text, not HTML) ---------------------
EN.update({
    "app.tab_home": "Home",
    "app.tab_history": "History",
    "app.tab_budgets": "Budgets",
    "app.tab_income": "Income",
    "app.tab_settings": "Settings",
    "app.loading": "Loading",
    "app.add": "Add",
    "app.save": "Save",
    "app.save_changes": "Save changes",
    "app.remove": "Remove",
    "app.undo": "Undo",
    "app.undone": "Undone",
    "app.saved": "Saved",
    "app.added": "Added",
    "app.deleted": "Deleted",
    "app.renamed": "Renamed",
    "app.stopped": "Stopped",
    "app.restored": "Restored",
    "app.archived_toast": "Archived",
    "app.language": "Language",
    "app.request_failed": "Request failed ({status})",
    "app.open_from_bot": "Open this from the bot",
    "app.session_expired": "Your session expired. Close and reopen the app.",
    "app.only_in_telegram": "This app works inside Telegram: open it from the bot's menu button.",
    "app.wrong": "Something went wrong",
    "app.please_try_again": "Please try again.",
    "app.try_again": "Try again",
    "app.add_entry": "Add entry",
    "app.period": "Period",
    "app.this_week": "This week",
    "app.this_month": "This month",
    "app.income": "Income",
    "app.expenses": "Expenses",
    "app.net": "Net",
    "app.savings_rate": "Savings rate {rate}%",
    "app.no_spending": "No spending in this period yet.",
    "app.set_budget": "Set a monthly budget",
    "app.quick_placeholder": "Quick add: 500 food lunch",
    "app.quick_label": "Quick add",
    "app.added_entry": "Added {category} {amount}",
    "app.spending_by_category": "Spending by category",
    "app.budgets_this_month": "Budgets this month",
    "app.account_balances": "Account balances",
    "app.of": "{spent} of {limit}",
    "app.over_budget": "Over budget on {label}: {used}",
    "app.near_budget": "{percent}% of your {label} budget used ({used})",
    "app.news": "News & offers",
    "app.news_sub": "Occasional updates from Wallet Buddy",
    "app.banner_over": "⚠️ You're over your {name} budget ({percent}% used)",
    "app.banner_near": "⚠️ You've used {percent}% of your {name} budget",
    "app.history": "History",
    "app.type": "Type",
    "app.all": "All",
    "app.transfers": "Transfers",
    "app.search_notes": "Search notes",
    "app.all_categories": "All categories",
    "app.all_accounts": "All accounts",
    "app.from_date": "From date",
    "app.to_date": "To date",
    "app.clear_filters": "Clear filters",
    "app.nothing_matches": "Nothing matches these filters.",
    "app.no_transactions": "No transactions yet.",
    "app.expense": "Expense",
    "app.transfer": "Transfer",
    "app.amount": "Amount",
    "app.category": "Category",
    "app.account": "Account",
    "app.to_account": "To account",
    "app.from": "From",
    "app.to": "To",
    "app.optional": "Optional",
    "app.note": "Note",
    "app.date": "Date",
    "app.repeat": "Repeat",
    "app.once": "Once",
    "app.weekly": "Weekly",
    "app.monthly": "Monthly",
    "app.type_amount": "Type an amount first.",
    "app.pick_to": "Pick the account the money goes to.",
    "app.pick_category": "Pick a category.",
    "app.added_weekly": "Added, repeats every week",
    "app.added_monthly": "Added, repeats every month",
    "app.delete_confirm": "Delete this entry? This can't be undone.",
    "app.edit_entry": "Edit entry",
    "app.new_income": "New income",
    "app.new_transfer": "New transfer",
    "app.new_entry": "New entry",
    "app.logged_at": "Logged {when}",
    "app.delete_entry": "Delete entry",
    "app.pick_to_finish": "Pick a category to finish.",
    "app.nothing_last_week": "Nothing logged last week",
    "app.nothing_last_month": "Nothing logged last month",
    "app.same_last_week": "Same as last week",
    "app.same_last_month": "Same as last month",
    "app.vs_last_week": "{change}% vs last week",
    "app.vs_last_month": "{change}% vs last month",
    "app.total_income": "Total income",
    "app.no_income": "No income in this period yet.",
    "app.no_income_entries": "No income entries in this period.",
    "app.add_income": "+ Add income",
    "app.by_source": "By source",
    "app.entries": "Entries",
    "app.of_this_month": "{spent} of {limit} this month",
    "app.no_limit": "No limit · {spent} spent this month",
    "app.monthly_limit": "Monthly limit",
    "app.monthly_limit_for": "Monthly limit for {label}",
    "app.budget_saved": "Budget saved",
    "app.budget_removed": "Budget removed",
    "app.budgets": "Budgets",
    "app.budgets_hint": "Monthly limits per category. You're warned at 80% and when you go over.",
    "app.account_name": "Account name",
    "app.restore": "Restore",
    "app.make_default": "Make default",
    "app.make_default_of": "Make {label} the default",
    "app.default_set": "Default set",
    "app.rename_of": "Rename {label}",
    "app.archive_of": "Archive {label}",
    "app.archive_confirm": "Archive {label}? It disappears from pickers; its history and balance stay.",
    "app.new_account_placeholder": "New account, e.g. Savings",
    "app.new_account_name": "New account name",
    "app.accounts": "Accounts",
    "app.accounts_hint": "Balance = income minus expenses, plus transfers in, minus transfers out. ⭐ is where new entries go.",
    "app.transfer_between": "🔁 Transfer between accounts",
    "app.account_added": "Account added",
    "app.archived": "Archived",
    "app.every_week": "Every week",
    "app.every_month": "Every month",
    "app.next_on": "next {day}",
    "app.stop_repeating": "Stop repeating",
    "app.stop_confirm": "Stop repeating this? Entries already logged stay.",
    "app.stop": "Stop",
    "app.nothing_repeats": "Nothing repeats yet. Pick Weekly or Monthly when you add an entry.",
    "app.category_name": "Category name",
    "app.hidden_mark": "(hidden)",
    "app.show_of": "Show {label}",
    "app.hide_of": "Hide {label}",
    "app.visible_again": "Visible again",
    "app.hidden_toast": "Hidden",
    "app.new_category_expense": "New category, e.g. 🏠 Rent",
    "app.new_category_income": "New category, e.g. 🏦 Interest",
    "app.new_category_name": "New category name",
    "app.category_type": "Category type",
    "app.category_added": "Category added",
    "app.currency": "Currency",
    "app.pick": "Pick…",
    "app.timezone": "Timezone",
    "app.sent_to_chat": "Sent to your Telegram chat",
    "app.accounts_sub": "Balances, default, add, rename, archive, transfers",
    "app.settings": "Settings",
    "app.preferences": "Preferences",
    "app.timezone_sub": "When your week and month start, and when recaps arrive",
    "app.weekly_recap": "Weekly recap",
    "app.weekly_recap_sub": "Every Monday at 08:00 your time, compared with the week before",
    "app.monthly_recap": "Monthly recap",
    "app.monthly_recap_sub": "On the 1st at 08:00, for the month that just ended",
    "app.categories": "Categories",
    "app.recurring": "Recurring",
    "app.data": "Data",
    "app.export_csv": "Export CSV",
    "app.export_sub": "All your entries, sent to your Telegram chat",
    "app.export": "📤 Export",
    "app.signed_in": "Signed in as {name}",
    "app.you": "you",
    "app.pick_currency_start": "Pick your currency to get started",
})

# What only the bot's admin reads stays English (it has no translations and needs none).
USER_GATE_KEYS = ("gate.text", "gate.text_left", "gate.app_title", "gate.app_body", "gate.join", "gate.subscribed",
                  "gate.youre_in", "gate.confirmed", "gate.get_started", "gate.still_not")


def is_admin_key(key: str) -> bool:
    """Texts that stay English: the admin's, and the announcement, which is sent in English."""
    if key.startswith(("admin.", "announce.", "cmd.gate_")) or key in ("onboard.language", "cmd.reset_me", "cmd.broadcast", "cmd.broadcast_test", "cmd.broadcasts",
                                                                       "cmd.broadcast_cancel","cmd.recap_now", "cmd.backup_now",
                                                                       "cmd.announce_languages"):
        return True
    return key.startswith("gate.") and key not in USER_GATE_KEYS


def translatable_keys():
    """Every key a language file must have."""
    return [key for key in EN if not is_admin_key(key)]


def app_strings(lang: str) -> dict:
    """The Mini App's texts ({name: text}), placeholders left for the app to fill."""
    return {key[4:]: t(key, lang=lang) for key in EN if key.startswith("app.")}


def table(lang: str) -> dict:
    return EN if lang == i18n.DEFAULT else i18n.locale(lang).STRINGS


def _render(text: str, lang: str, values: dict) -> str:
    return text.format(**{k: i18n.LocalDate(v, lang) if isinstance(v, date) else v for k, v in values.items()})


def t(key: str, lang: str = None, **values) -> str:
    """The text for `key` in `lang` (default: the language in force), with {placeholders}
    filled in. A translation that is missing or broken falls back to English."""
    lang = lang or i18n.current()
    if lang != i18n.DEFAULT and i18n.supported(lang):
        text = table(lang).get(key)
        if text:
            try:
                return _render(text, lang, values) if values else text
            except (KeyError, IndexError, ValueError) as e:
                logger.error("Broken translation %s/%s: %r", lang, key, e)
    text = EN[key]  # a KeyError here means a typo in the key: tests/test_strings.py catches it
    return _render(text, i18n.DEFAULT, values) if values else text


def variants(key: str) -> list:
    """The text for `key` in every language: what a tapped keyboard button may say."""
    return list(dict.fromkeys(t(key, lang=code) for code in i18n.CODES))


def placeholders(text: str) -> set:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}
