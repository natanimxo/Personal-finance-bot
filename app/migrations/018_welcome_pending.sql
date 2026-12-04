-- 1 from the moment a new user finishes setup until they get the welcome (the channel
-- join screen may come in between). Existing users stay 0.
ALTER TABLE user_prefs ADD COLUMN welcome_pending INTEGER NOT NULL DEFAULT 0;
