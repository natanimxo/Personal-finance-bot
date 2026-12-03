-- When this user was sent the one-time "more languages" announcement (never twice).
ALTER TABLE users ADD COLUMN language_announced_at TEXT;
