"""Broadcasts in the database. Times are naive UTC text."""
import secrets
from datetime import datetime, timedelta, timezone

from app.db import get_conn

ACTIVE_DAYS = 30


def now() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


def create(from_chat_id: int, message_id: int, snippet: str, audience: str = None) -> int:
    with get_conn() as conn:
        return conn.execute(
            "INSERT INTO broadcasts (created_at, from_chat_id, message_id, snippet, audience) VALUES (?, ?, ?, ?, ?)",
            (now(), from_chat_id, message_id, snippet, audience)).lastrowid


def get(broadcast_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM broadcasts WHERE id = ?", (broadcast_id,)).fetchone()
    return dict(row) if row else None


def update_draft(broadcast_id: int, **fields):
    """Change a broadcast that hasn't been confirmed. False if it already was."""
    names = ", ".join(f"{name} = ?" for name in fields)
    with get_conn() as conn:
        return conn.execute(f"UPDATE broadcasts SET {names} WHERE id = ? AND status = 'draft'",
                            (*fields.values(), broadcast_id)).rowcount == 1


def schedule(broadcast_id: int, send_at: str = None) -> bool:
    """The admin's yes. Only a draft can be scheduled, so a button can't send it twice."""
    return update_draft(broadcast_id, status="scheduled", send_at=send_at or now())


def _audience(conn, b: dict, admin_id):
    """[(user_id, wants news)] for everyone this broadcast is meant for."""
    if b["audience"] == "test":
        return [(admin_id, True)]
    sql = ("SELECT u.user_id, COALESCE(p.news, 1) AS news FROM users u "
           "LEFT JOIN user_prefs p ON p.user_id = u.user_id WHERE u.active = 1 AND u.user_id IS NOT ?")
    args = [admin_id]
    if b["audience"] == "active":
        since = datetime.now(timezone.utc) - timedelta(days=ACTIVE_DAYS)
        sql += " AND u.last_seen_at >= ?"
        args.append(since.date().isoformat())
    elif b["audience"] == "lang":
        codes = [c for c in b["languages"].split(",") if c]
        sql += f" AND COALESCE(p.language, 'en') IN ({','.join('?' * len(codes))})"
        args += codes
    elif b["audience"] != "all":
        return []
    return [(r["user_id"], bool(r["news"])) for r in conn.execute(sql + " ORDER BY u.user_id", args)]


def count(broadcast_id: int, admin_id):
    """(how many would receive it now, how many are skipped because they opted out)."""
    b = get(broadcast_id)
    with get_conn() as conn:
        people = _audience(conn, b, admin_id)
    wanted = sum(1 for _, news in people if news)
    return wanted, len(people) - wanted


def next_to_send():
    """The broadcast to work on: one already being sent, else the oldest that is due."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM broadcasts WHERE status = 'sending' OR (status = 'scheduled' AND send_at <= ?) "
            "ORDER BY status = 'sending' DESC, send_at, id LIMIT 1", (now(),)).fetchone()
    return row["id"] if row else None


def start(broadcast_id: int, admin_id):
    """Fix the list of recipients (once) and mark it as being sent."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM broadcasts WHERE id = ?", (broadcast_id,)).fetchone()
        if not row or row["status"] != "scheduled":
            return
        conn.executemany(
            "INSERT OR IGNORE INTO broadcast_recipients (broadcast_id, user_id, status, token) VALUES (?, ?, ?, ?)",
            [(broadcast_id, user_id, "pending" if news else "skipped", secrets.token_urlsafe(9))
             for user_id, news in _audience(conn, dict(row), admin_id)])
        conn.execute("UPDATE broadcasts SET status = 'sending' WHERE id = ?", (broadcast_id,))


def forget_interrupted(broadcast_id: int):
    """A row left "sending" by a restart may have been delivered: it is never sent again."""
    with get_conn() as conn:
        conn.execute("UPDATE broadcast_recipients SET status = 'unconfirmed' "
                     "WHERE broadcast_id = ? AND status = 'sending'", (broadcast_id,))


def pending(broadcast_id: int, limit: int):
    with get_conn() as conn:
        return [(r["user_id"], r["token"]) for r in conn.execute(
            "SELECT user_id, token FROM broadcast_recipients WHERE broadcast_id = ? AND status = 'pending' "
            "ORDER BY user_id LIMIT ?", (broadcast_id, limit))]


def claim(broadcast_id: int, user_id: int):
    """Take one recipient just before sending: "send", "skip" (nothing to do), or
    "stop" when the broadcast is no longer being sent. Someone who opted out or
    blocked the bot since the list was made is marked, not sent to."""
    with get_conn() as conn:
        b = conn.execute("SELECT status, audience FROM broadcasts WHERE id = ?", (broadcast_id,)).fetchone()
        if not b or b["status"] != "sending":
            return "stop"
        taken = conn.execute("UPDATE broadcast_recipients SET status = 'sending' "
                             "WHERE broadcast_id = ? AND user_id = ? AND status = 'pending'",
                             (broadcast_id, user_id)).rowcount == 1
        if not taken:
            return "skip"
        if b["audience"] == "test":
            return "send"
        row = conn.execute("SELECT u.active, COALESCE(p.news, 1) AS news FROM users u "
                           "LEFT JOIN user_prefs p ON p.user_id = u.user_id WHERE u.user_id = ?", (user_id,)).fetchone()
        gone = "blocked" if row and not row["active"] else "skipped" if row and not row["news"] else None
        if gone:
            conn.execute("UPDATE broadcast_recipients SET status = ? WHERE broadcast_id = ? AND user_id = ?",
                         (gone, broadcast_id, user_id))
            return "skip"
        return "send"


def mark(broadcast_id: int, user_id: int, status: str):
    with get_conn() as conn:
        conn.execute("UPDATE broadcast_recipients SET status = ? WHERE broadcast_id = ? AND user_id = ?",
                     (status, broadcast_id, user_id))


def finish(broadcast_id: int, status: str = "done", only_from=("sending",)) -> bool:
    with get_conn() as conn:
        return conn.execute(
            f"UPDATE broadcasts SET status = ?, finished_at = ? WHERE id = ? "
            f"AND status IN ({','.join('?' * len(only_from))})",
            (status, now(), broadcast_id, *only_from)).rowcount == 1


def cancellable():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM broadcasts WHERE status IN ('sending', 'scheduled') ORDER BY id")]


def cancel_all():
    """After a restore: an older database must not resume and send again."""
    for b in cancellable():
        finish(b["id"], "cancelled", ("sending", "scheduled"))


def numbers(broadcast_id: int) -> dict:
    with get_conn() as conn:
        by = {r["status"]: r["n"] for r in conn.execute(
            "SELECT status, COUNT(*) AS n FROM broadcast_recipients WHERE broadcast_id = ? GROUP BY status",
            (broadcast_id,))}
        clicked = conn.execute("SELECT COUNT(*) FROM broadcast_recipients WHERE broadcast_id = ? "
                               "AND clicked_at IS NOT NULL", (broadcast_id,)).fetchone()[0]
    return {"sent": by.get("sent", 0), "blocked": by.get("blocked", 0),
            "failed": by.get("failed", 0) + by.get("unconfirmed", 0), "skipped": by.get("skipped", 0),
            "left": by.get("pending", 0) + by.get("sending", 0), "clicked": clicked}


def recent(limit: int = 10):
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM broadcasts WHERE status != 'draft' ORDER BY id DESC LIMIT ?", (limit,))]


def click(broadcast_id: int, token: str):
    """Where the link goes (None for no such link), counting this user's first tap."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT b.button_url FROM broadcast_recipients r JOIN broadcasts b ON b.id = r.broadcast_id "
            "WHERE r.broadcast_id = ? AND r.token = ?", (broadcast_id, token)).fetchone()
        if not row or not row["button_url"]:
            return None
        conn.execute("UPDATE broadcast_recipients SET clicked_at = ? "
                     "WHERE broadcast_id = ? AND token = ? AND clicked_at IS NULL", (now(), broadcast_id, token))
        return row["button_url"]
