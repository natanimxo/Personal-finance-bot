# Deploying on Railway: step by step

The riskiest moment is the **first redeploy**. Right now the service has no
volume, so the database lives inside the container, and **any redeploy wipes
it**. Merging a pull request, attaching a volume or changing a variable can all
trigger one. So rescue the data **before anything else**, and follow these steps
in order.

You need: the Railway dashboard (or the Railway CLI), and Telegram on your phone.

---

## 1. Rescue the live data (before any redeploy)

1. Find your Telegram user id: message [@userinfobot](https://t.me/userinfobot); it
   replies with a number like `123456789`. Make sure you have pressed **Start** in
   your own bot, so it is allowed to message you.
2. Open a shell **in the running deployment**: Railway dashboard → your service →
   the active deployment → **⋯ → Shell**, or with the CLI: `railway ssh`.
3. Check whether there is anything to rescue:
   ```sh
   ls -la *.db data/ 2>/dev/null
   ```
   The original bot keeps its data in `finance_bot.db` (or in `data/finance_bot.db`
   if you already set `DB_PATH=/app/data/finance_bot.db` on a volume, in which case
   your data is already safe and you can skip to step 2 below).
4. Send the file to yourself through your own bot (replace `123456789` with your id):
   ```sh
   python -c "import os,httpx; r=httpx.post('https://api.telegram.org/bot'+os.environ['BOT_TOKEN']+'/sendDocument', data={'chat_id':'123456789','caption':'rescued finance_bot.db'}, files={'document':open('finance_bot.db','rb')}, timeout=60); print(r.status_code, r.text[:120])"
   ```
   `200` means it arrived. You'll see the file in your chat with the bot.
   Download it to your phone or computer too, as a second copy.

If the file is missing or tiny, or nobody has used the bot yet, there's nothing
to rescue. Carry on.

## 2. Add a volume

Service → **Settings → Volumes → New Volume**, mount path **`/data`**.
Railway then sets `RAILWAY_VOLUME_MOUNT_PATH=/data` for you, and the app keeps its
database at `/data/expenses.db`. Attaching the volume triggers a redeploy, which
is fine now that the data is rescued.

> If you earlier set `DB_PATH=/app/data/finance_bot.db`, either delete that variable
> (and move the volume to `/data`), or set `DB_PATH=/data/expenses.db`.

## 3. Generate a public domain

Service → **Settings → Networking → Generate Domain**. It comes with HTTPS, which
Telegram Mini Apps require. Railway exposes it as `RAILWAY_PUBLIC_DOMAIN`, and the
app uses it automatically (or set `PUBLIC_URL` yourself).

## 4. Set the variables

Service → **Variables**:

| Variable | Value |
|---|---|
| `BOT_TOKEN` | already set |
| `WEBHOOK_SECRET` | 32+ random characters. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `ADMIN_CHAT_ID` | your Telegram id from step 1, which gets backups, error alerts and admin commands |
Don't set `DB_PATH` (the volume default is right) or `PORT` (Railway sets it).
There is no currency or timezone variable: each user picks their own on /start.
If an older setup has `APP_TIMEZONE`, `DEFAULT_CURRENCY` or `DEFAULT_ACCOUNTS`,
they're ignored and can be deleted.

## 4b. The channel gate (later)

The gate has no variables: it lives in the database and starts **off**. The six
channels are already in the rotation, by numeric id, in this order: Earn Stack,
Crypto Notebook, We Talk A Lot, Crypto Alpha Edge US, Hustle To Millions, Crypto
Wall Street. When you want it on:

1. In each channel the bot must be an **administrator** with the **"Invite users
   via link"** right (Telegram only shows members to admins, and the bot makes the
   join links itself).
2. Send `/gate_list`: every channel should show **bot admin ✅ · invite link ✅**.
3. Send `/gate_on`. It checks every channel again, makes one "Finance Bot" invite
   link per channel (kept and reused; replaced only if revoked), and reports any
   channel that fails. The same check runs at every startup while the gate is on.
4. `/gate_schedule` for the dates; later `/gate_status` for the numbers so far and
   `/gate_stats 30` for the last 30 days.

How it works for users: one schedule for everyone, no free period. It started on
24 Nov 2026 00:00 (Nairobi) with We Talk A Lot; every 30 days the required channel
moves to the next one in the list (Crypto Alpha Edge US, Hustle To Millions, Crypto
Wall Street, Earn Stack, Crypto Notebook) and round again. Users must stay in the
current channel: leaving it shows "Looks like you left …" at their next action.
Users only ever see the channel's name, never the schedule. Earlier
channels are never checked. The admin account is never checked. `/gate_schedule`
lists the next periods with dates. To change the list: forward a post from a
channel to the bot and reply to it with `/gate_add`; `/gate_remove n` takes one out.

## 4c. The gate checks itself (alerts and what to do)

A broken join link must never lock users out, so the gate **fails open**: when the current
channel can't be joined (the bot isn't an admin there, lacks "Invite users via link", or no
working invite link can be made) everybody goes through, you get an alert, and the gate comes
back by itself once it works again. This applies to the bot and to the Mini App.

Checked **every hour, at startup and on `/gate_on`**, for the current channel and the next
one: the bot is an admin with "Invite users via link", and the stored link is permanent (no
expiry, no member limit, no join requests, not revoked). A bad link is revoked and a new one
made without bothering you. You are alerted only when something **changes**.

| Alert | What it means | What to do |
| --- | --- | --- |
| `❌ Join link broken in X: <reason> — gate paused` | The **current** channel can't be joined; users are let through until it's fixed. Reasons: the bot is not an admin / lacks the invite right / was removed / no working link could be made | Make the bot an admin of X with "Invite users via link" (channel → Administrators), then wait for `✅ Fixed` (it re-checks every few minutes while a user is waiting, and every hour). `/gate_test` shows the link's state |
| `❌ Join link broken in X (next in the rotation)` | The **next** channel isn't ready. The gate keeps running | Fix it before the switch (see the switch alerts below) |
| `✅ Fixed: the join link in X works again` | The problem went away; the gate is back | Nothing |
| `⚠️ The channel switches to X in N day(s) and it isn't ready` | From 3 days before a switch, daily, while the next channel is broken | Fix X. If it's still broken on the switch day, everyone stays on the current channel |
| `⏸ The new period started but X isn't ready … stays on Y` | Switch day, X broken: the gate did **not** switch. After that day, a broken X just pauses the gate | Fix X; the switch happens by itself within the hour |
| `⚠️ Nobody is getting through the gate` | In the last 2 hours at least 10 people saw the join screen and none got in (at most one alert per 6 hours) | `/gate_test`, tap Join yourself, check the link and the channel |
| Bot removed / no longer an admin / lost the invite right (instant) | Telegram told the bot its own status changed in a gate channel | Give the rights back; the gate fails open for that channel meanwhile |

`/gate_test` (admin only) sends you exactly what a blocked user sees, with the real buttons
(nothing is counted in the numbers), plus the link, whether it is valid, and whether the gate
is running or paused. `/gate_links` re-checks and repairs every channel's link now.

**Tests before deploys.** The whole suite (about 740 tests, including a real-browser test of
the Join button) runs on GitHub for every push and pull request (`.github/workflows/tests.yml`).
Railway's own build is too slow to run it (it hit the build time limit), so to make Railway
**wait for that check and skip the deploy if it fails**, turn on **Wait for CI** in the service's
settings (Railway dashboard, Personal-finance-bot, Settings, Deploy). Run the suite locally
with `python -m pytest -q` (the browser test needs `pip install playwright`; it skips itself
without it).

## 5. Health check and replicas

These come from `railway.json`: health check path `/healthz`, **1 replica**
(SQLite can't be shared between replicas), restart on failure, built from the
`Dockerfile`. Check that nothing in the dashboard overrides them.

## 6. Deploy

Check that Railway deploys `main`: service → **Settings → Source → Branch**. (A
service first connected to another branch, such as `muraja`, keeps deploying that
branch until this is changed.) Then merge the pull requests **in order** (#1 → #2
→ … → #6) into `main`. In **Deployments → Logs**, look for:

- `Database: /data/expenses.db (from RAILWAY_VOLUME_MOUNT_PATH)`
- `Bot started (webhook). Mini App: https://<your-domain>/`
- **no** line containing `WIPE`. If you see one, the volume isn't attached.

At startup the app registers the webhook and the **Open app** menu button.
Doing that again on every start is harmless.

## 7. Put the rescued data back

In your chat with the bot (from the `ADMIN_CHAT_ID` account), send the rescued
`finance_bot.db` file again, with the caption **`/restore`**. The bot:

1. checks the file is a real expense-bot database (if not: "Not restored", nothing changed),
2. saves the current database to `/data/backups/pre-restore-….db` first,
3. copies the file in and upgrades it (all migrations), then
4. replies with the counts: entries, users, budgets.

A daily backup `.db.gz` from the admin chat works the same way.

## 8. Check it

- In the bot: /start asks your currency, then your timezone (try 📍 Share my
  location). After that 📋 History shows your old entries and ➕ Add Expense works.
- The **Open app** button (bottom left of the chat) opens the Mini App.
- `/backup_now`: a `.db.gz` arrives in the admin chat.
- `/gate_list`: the gate off and the six channels, each with bot admin ✅ and invite link ✅.
- `/recap_now`: a recap preview arrives.

Then do the **phone test** below.

---

## Switching to a different bot

Change `BOT_TOKEN` on Railway; the redeploy does the rest:

- the webhook, the **Open app** menu button and the command list are set for the
  new bot at startup;
- the channel gate forgets the old bot's invite links and, with the gate on, the new
  bot makes its own (otherwise on `/gate_on`);
- nothing in the code or the texts names a bot, so there is nothing to edit.

By hand: make the new bot an **administrator with "Invite users via link"** in
every gate channel (`/gate_list` shows ✅/❌ for each), and tell people to press
**Start** in the new bot. Telegram only lets a bot message people who have started
it, so recaps and recurring-entry messages reach each user only after that. The
database (entries, budgets, accounts) belongs to the user ids, so it carries over.

## Optional: a staging bot

A second environment lets you try changes before users see them:
Railway → your project → **Environments → New Environment** (`staging`), with its
own volume and a **separate test bot** from @BotFather (its own `BOT_TOKEN`,
`WEBHOOK_SECRET` and domain). The cost is roughly one more small service.

## Cost

Expect about **$5–8 a month** at 1,000 users on the Hobby plan. Watch
**Usage** for the first week. If you regularly go over the included credit, the
same Docker image also runs on a small VPS.

## Restoring a backup later

- From Telegram: send the backup file (`.db` or `.db.gz`) with the caption `/restore` (admin only).
- From a shell on the server, with the bot stopped:
  `python -m app.services.backup restore <file.db or file.db.gz> [target]`.

---

## Phone test (light and dark)

Do this on a real phone, once in Telegram's light theme and once in dark.

- [ ] Open the bot, tap **Open app**: Home loads with this week's numbers.
- [ ] Week / Month toggle; quick add `200 food lunch`, then **Undo**.
- [ ] First start with a second Telegram account: pick a currency, then a timezone by location, list and typed city.
- [ ] Add an expense with the date set to yesterday, then a transfer Mobile Wallet → Cash.
- [ ] History: scroll, filter by Income, search a note, open an entry and edit it.
- [ ] Budgets: set a limit, add spending past 80%. The warning appears in the app **and** as a bot message.
- [ ] Income tab: week / month, sources, + Add income. Settings → Accounts: rename one, make another the default, make a transfer.
- [ ] Settings: change the currency and the timezone, switch the monthly recap off, export the CSV (it arrives in the chat and opens in Excel or Sheets).
- [ ] In the bot: `500 food lunch` → Undo; History → Older → open an entry → Delete.
- [ ] The main button and the back button work, and the colours follow the theme.

## Final acceptance checklist

| Item | How it's checked |
|---|---|
| All nine Phase 1 bugs fixed, each with a test | Automated: `tests/test_nine_fixes.py` |
| Data survives a redeploy | Steps 2 + 6 above (log shows `/data/expenses.db`, no `WIPE`), then redeploy once and check History |
| A daily backup arrives in the admin chat; a restore has been tried once | Automated: `tests/test_scale.py`, `tests/test_restore.py`. On Railway: wait for 03:00 UTC, or `/backup_now`, then step 7 |
| The weekly recap arrives Monday 08:00 in each user's own timezone | Automated: `tests/test_worldwide.py` (Tokyo and New York users), `tests/test_better_recaps.py`. On Railway: `/recap_now`, then wait for Monday |
| Every user picks their currency and timezone at first start | Automated: `tests/test_worldwide.py`. Phone test |
| All bot text is in one file | Automated: `tests/test_strings.py` |
| Channel gate: by numeric id in the database, off until /gate_on, one shared schedule (no free period), must stay in the current channel, one stored invite link, events counted | Automated: `tests/test_gate.py`. On Railway: `/gate_list`, `/gate_status` |
| The Mini App opens from the menu button and works in light and dark themes | Phone test |
| Entries match between the bot and the Mini App | Automated: `tests/test_api.py::test_entry_added_in_the_app_shows_in_bot_history_and_back`. Phone test |
| Quick entry, editing, past dates and transfers work in both | Automated: `tests/test_quick_entry.py`, `test_edit_entries.py`, `test_past_dates.py`, `test_transfers.py`. Phone test |
| The README matches what the app does | Automated: every command in the README must exist (`tests/test_nine_fixes.py::test_3…`) |
