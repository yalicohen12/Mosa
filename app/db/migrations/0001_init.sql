-- mosa.db initial schema (ADR 018; plan 04 section 5.2). schema_migrations is created by the runner.
-- Every user-owned table carries user_id DEFAULT 'local' (ADR 012): single-user installs never set it,
-- and adding accounts later needs no table rewrite.

CREATE TABLE scenarios (                -- named, editable assumption sets ("my bull case")
  id                   TEXT PRIMARY KEY,
  user_id              TEXT NOT NULL DEFAULT 'local',
  ticker               TEXT NOT NULL,
  name                 TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  assumptions_json     TEXT NOT NULL CHECK (json_valid(assumptions_json)),
  assumptions_version  INTEGER NOT NULL,
  created_at           TEXT NOT NULL,
  updated_at           TEXT NOT NULL,
  UNIQUE (user_id, ticker, name)
);

CREATE TABLE snapshots (                -- immutable record of "what I thought on date X"
  id                   TEXT PRIMARY KEY,
  user_id              TEXT NOT NULL DEFAULT 'local',
  ticker               TEXT NOT NULL,
  scenario_id          TEXT REFERENCES scenarios(id) ON DELETE SET NULL,
  kind                 TEXT NOT NULL CHECK (kind IN ('manual', 'auto')),
  label                TEXT,
  note                 TEXT,
  assumptions_json     TEXT NOT NULL CHECK (json_valid(assumptions_json)),
  assumptions_version  INTEGER NOT NULL,
  data_version         TEXT NOT NULL,
  engine_version       TEXT NOT NULL,
  price                REAL,
  price_as_of          TEXT,
  value_per_share      REAL NOT NULL,
  value_bear           REAL,
  value_base           REAL,
  value_bull           REAL,
  mc_p50               REAL,
  mc_p_above_price     REAL,
  inputs_digest_json   TEXT NOT NULL CHECK (json_valid(inputs_digest_json)),
  created_at           TEXT NOT NULL
);
CREATE INDEX ix_snapshots_user_ticker_time ON snapshots(user_id, ticker, created_at DESC);

CREATE TABLE watchlists (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL DEFAULT 'local',
  name       TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (user_id, name)
);

CREATE TABLE watchlist_items (
  watchlist_id  TEXT NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
  ticker        TEXT NOT NULL,
  scenario_id   TEXT REFERENCES scenarios(id) ON DELETE SET NULL,
  target_mos    REAL,
  position      INTEGER NOT NULL DEFAULT 0,
  added_at      TEXT NOT NULL,
  PRIMARY KEY (watchlist_id, ticker)
);

CREATE TABLE peer_overrides (           -- will replace DATA_DIR/peers.json
  user_id    TEXT NOT NULL DEFAULT 'local',
  ticker     TEXT NOT NULL,
  peers_json TEXT NOT NULL CHECK (json_valid(peers_json)),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, ticker)
);

CREATE TABLE valuation_rows (           -- nightly computed defaults for watchlist and screener (global, not per user)
  ticker            TEXT PRIMARY KEY,
  computed_at       TEXT NOT NULL,
  data_version      TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN ('ready', 'unsupported', 'error')),
  error_code        TEXT,
  price             REAL,
  market_cap        REAL,
  value_bear        REAL,
  value_base        REAL,
  value_bull        REAL,
  value_blended     REAL,
  margin_of_safety  REAL,
  mc_p_above_price  REAL,
  mc_p25            REAL,
  mc_p50            REAL,
  mc_p75            REAL,
  implied_growth    REAL,
  roic              REAL,
  ev_ebitda         REAL,
  pe                REAL,
  sector            TEXT,
  industry          TEXT,
  dq_critical_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_valuation_rows_mos ON valuation_rows(margin_of_safety);

CREATE TABLE jobs (
  id           TEXT PRIMARY KEY,
  kind         TEXT NOT NULL,
  scope_json   TEXT NOT NULL CHECK (json_valid(scope_json)),
  status       TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
  lease_until  TEXT,
  started_at   TEXT,
  finished_at  TEXT,
  stats_json   TEXT CHECK (stats_json IS NULL OR json_valid(stats_json)),
  error        TEXT,
  created_at   TEXT NOT NULL
);
CREATE INDEX ix_jobs_kind_status ON jobs(kind, status);
