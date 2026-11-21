-- Decision journal (#116): a thesis with a probability, resolved later by the user, plus the Monte Carlo P10-P90 band
-- in force when it was written, checked against the split-adjusted price on the review date.
CREATE TABLE journal_entries (
  id                TEXT PRIMARY KEY,
  user_id           TEXT NOT NULL DEFAULT 'local',
  ticker            TEXT NOT NULL,
  thesis            TEXT NOT NULL CHECK (length(thesis) BETWEEN 1 AND 500),
  probability       REAL NOT NULL CHECK (probability >= 0 AND probability <= 1),
  review_date       TEXT NOT NULL,
  price_at_entry    REAL,
  value_at_entry    REAL,
  mc_p10            REAL,
  mc_p90            REAL,
  outcome           INTEGER CHECK (outcome IN (0, 1)),
  resolved_at       TEXT,
  price_at_review   REAL,
  band_hit          INTEGER CHECK (band_hit IN (0, 1)),
  created_at        TEXT NOT NULL
);
CREATE INDEX ix_journal_user_time ON journal_entries(user_id, created_at DESC);
