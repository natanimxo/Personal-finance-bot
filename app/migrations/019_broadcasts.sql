-- The admin's broadcasts, who each one goes to (one row per user: never twice), and
-- the "News & offers" opt-out (on unless the user turns it off).
ALTER TABLE user_prefs ADD COLUMN news INTEGER NOT NULL DEFAULT 1;

-- The day (UTC) the user last did something, for "Active in last 30 days". Filled
-- from what is already known: first start, opening the Mini App, latest entry.
ALTER TABLE users ADD COLUMN last_seen_at TEXT;
UPDATE users SET last_seen_at = NULLIF(MAX(
    COALESCE(substr(first_start_at, 1, 10), ''),
    COALESCE(substr(app_seen_at, 1, 10), ''),
    COALESCE((SELECT substr(MAX(e.created_at), 1, 10) FROM expenses e WHERE e.user_id = users.user_id), '')
), '');

CREATE TABLE broadcasts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   TEXT NOT NULL,
    from_chat_id INTEGER NOT NULL,
    message_id   INTEGER NOT NULL,
    snippet      TEXT NOT NULL DEFAULT '',
    button_text  TEXT,
    button_url   TEXT,
    audience     TEXT,                          -- all | lang | active | test
    languages    TEXT NOT NULL DEFAULT '',      -- comma separated, for audience = lang
    status       TEXT NOT NULL DEFAULT 'draft', -- draft | scheduled | sending | done | cancelled | failed
    send_at      TEXT,                          -- UTC
    finished_at  TEXT
);

CREATE TABLE broadcast_recipients (
    broadcast_id INTEGER NOT NULL REFERENCES broadcasts(id),
    user_id      INTEGER NOT NULL,
    status       TEXT NOT NULL,   -- pending | sending | sent | blocked | failed | unconfirmed | skipped
    token        TEXT NOT NULL,   -- in this user's tracked link
    clicked_at   TEXT,
    PRIMARY KEY (broadcast_id, user_id)
);
CREATE INDEX broadcast_recipients_status ON broadcast_recipients (broadcast_id, status);
