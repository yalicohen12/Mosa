-- Per-user settings as small JSON documents keyed by name (verdict thresholds, policy rules, ...).
-- user_id per ADR 012; the value is validated by the service that owns the key, not by SQL.
CREATE TABLE user_settings (
  user_id     TEXT NOT NULL DEFAULT 'local',
  key         TEXT NOT NULL CHECK (length(key) BETWEEN 1 AND 64),
  value_json  TEXT NOT NULL CHECK (json_valid(value_json)),
  updated_at  TEXT NOT NULL,
  PRIMARY KEY (user_id, key)
);
