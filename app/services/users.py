from datetime import datetime, timezone

from app.db import get_conn


def register_user(user_id: int):
    """Adds the user (noting their first contact, which starts the free month), or
    marks them active again if they had blocked the bot."""
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO users (user_id, first_start_at) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET active = 1, first_start_at = COALESCE(first_start_at, ?) "
            "WHERE active = 0 OR first_start_at IS NULL",
            (user_id, now, now),
        )


def bot_entry_logged(user_id: int):
    """Count an entry logged in the bot. Returns (how many now, has opened the Mini App)."""
    with get_conn() as conn:
        conn.execute("UPDATE users SET bot_entries = bot_entries + 1 WHERE user_id = ?", (user_id,))
        row = conn.execute("SELECT bot_entries, app_seen_at FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return (row["bot_entries"], bool(row["app_seen_at"])) if row else (0, True)


def app_opened(user_id: int):
    """The user opened the Mini App: they are never nudged towards it."""
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")
    with get_conn() as conn:
        conn.execute("UPDATE users SET app_seen_at = ? WHERE user_id = ? AND app_seen_at IS NULL", (now, user_id))


def get_all_users():
    with get_conn() as conn:
        rows = conn.execute("SELECT user_id FROM users").fetchall()
        return [r["user_id"] for r in rows]


def mark_inactive(user_id: int):
    with get_conn() as conn:
        conn.execute("UPDATE users SET active = 0 WHERE user_id = ?", (user_id,))


def is_active(user_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT active FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return bool(row and row["active"])


RECAP_KINDS = {  # kind -> (the user's switch, the "already sent" column)
    "weekly": ("recap_enabled", "last_recap_sent"),
    "monthly": ("monthly_recap_enabled", "last_monthly_recap_sent"),
}


def recap_candidates(period_key: str, kind: str = "weekly"):
    """Active users with this recap switched on who haven't been sent the one for `period_key`."""
    switch, sent = RECAP_KINDS[kind]
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT u.user_id FROM users u LEFT JOIN user_prefs p ON p.user_id = u.user_id "
            f"WHERE u.active = 1 AND COALESCE(p.{switch}, 1) = 1 "
            f"AND (u.{sent} IS NULL OR u.{sent} <> ?) ORDER BY u.user_id",
            (period_key,),
        ).fetchall()
        return [r["user_id"] for r in rows]


def recap_rows(kind: str = "weekly"):
    """[(user_id, timezone, last_sent)] of active users with this recap switched on.
    A user who hasn't picked a timezone yet is on UTC."""
    switch, sent = RECAP_KINDS[kind]
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT u.user_id, COALESCE(p.timezone, 'UTC') AS zone, u.{sent} AS last_sent FROM users u "
            f"LEFT JOIN user_prefs p ON p.user_id = u.user_id "
            f"WHERE u.active = 1 AND COALESCE(p.{switch}, 1) = 1 ORDER BY u.user_id",
        ).fetchall()
    return [(r["user_id"], r["zone"], r["last_sent"]) for r in rows]


def mark_recap_sent(user_id: int, period_key: str, kind: str = "weekly"):
    sent = RECAP_KINDS[kind][1]
    with get_conn() as conn:
        conn.execute(f"UPDATE users SET {sent} = ? WHERE user_id = ?", (period_key, user_id))


def to_announce(admin_id: int = None):
    """Active users (not the admin) who haven't had the language announcement."""
    with get_conn() as conn:
        rows = conn.execute("SELECT user_id FROM users WHERE active = 1 AND language_announced_at IS NULL "
                            "AND user_id IS NOT ? AND user_id NOT IN (SELECT user_id FROM user_prefs WHERE news = 0) "
                            "ORDER BY user_id", (admin_id,)).fetchall()
    return [r["user_id"] for r in rows]


def claim_announcement(user_id: int) -> bool:
    """Mark the announcement as sent to this user; False if it already was."""
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")
    with get_conn() as conn:
        return conn.execute("UPDATE users SET language_announced_at = ? "
                            "WHERE user_id = ? AND language_announced_at IS NULL", (now, user_id)).rowcount == 1


def release_announcement(user_id: int):
    """Telegram refused the message: allow another try."""
    with get_conn() as conn:
        conn.execute("UPDATE users SET language_announced_at = NULL WHERE user_id = ?", (user_id,))


def seen(user_id: int, day: str):
    with get_conn() as conn:
        conn.execute("UPDATE users SET last_seen_at = ? WHERE user_id = ?", (day, user_id))
