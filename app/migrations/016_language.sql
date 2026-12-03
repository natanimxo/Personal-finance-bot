-- The user's chosen language (en, am, sw, ar, es, pt, fr, ru). NULL = not chosen:
-- a new user gets Telegram's language_code, an existing one stays in English.
ALTER TABLE user_prefs ADD COLUMN language TEXT;
