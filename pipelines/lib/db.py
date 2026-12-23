"""SQLite store: schema and idempotent upsert helpers.

The database is committed to the repo; git history is the audit log, so
tables carry no created_at/updated_at columns (they would churn the file
on no-change days for nothing).
"""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = REPO_ROOT / "data" / "eurostep.sqlite"
SCRATCH_DIR = REPO_ROOT / "data" / "scratch"
EXPORTS_DIR = REPO_ROOT / "data" / "exports"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id        TEXT PRIMARY KEY,          -- Euroleague person code
    full_name        TEXT NOT NULL,
    birth_date       TEXT,                      -- ISO date
    country          TEXT,                      -- EuroLeague Country, not nationality
    birth_country    TEXT,
    nationalities    TEXT,                      -- JSON list from Wikidata citizenship
    position         TEXT,                      -- Guard | Forward | Center
    height_cm        INTEGER,
    nba_person_id    INTEGER,
    nba_match_status TEXT NOT NULL DEFAULT 'unattempted'
        -- unattempted | matched | no_match | ambiguous | blocked
);

CREATE TABLE IF NOT EXISTS teams (
    team_id    TEXT PRIMARY KEY,                -- Euroleague club code
    name       TEXT NOT NULL,
    short_code TEXT,
    logo_url   TEXT                             -- official crest from EL/EC feed
);

CREATE TABLE IF NOT EXISTS seasons (
    season_id   TEXT PRIMARY KEY,               -- 'E2025' | 'U2025' | 'N2019' (NBA)
    competition TEXT NOT NULL,                  -- 'E' | 'U' | 'N'
    start_year  INTEGER NOT NULL,
    label       TEXT NOT NULL                   -- '2025-26'
);

CREATE TABLE IF NOT EXISTS team_seasons (
    season_id TEXT NOT NULL,
    team_id   TEXT NOT NULL,
    PRIMARY KEY (season_id, team_id)
);

-- Accumulated (total) stats; per-game and per-36 are derived at export time.
CREATE TABLE IF NOT EXISTS player_season_stats (
    player_id     TEXT NOT NULL,
    season_id     TEXT NOT NULL,
    team_id       TEXT,
    source        TEXT NOT NULL DEFAULT 'euroleague',  -- 'euroleague' | 'nba'
    games         INTEGER,
    games_started INTEGER,
    minutes       REAL,
    pts REAL, fg2m REAL, fg2a REAL, fg3m REAL, fg3a REAL, ftm REAL, fta REAL,
    orb REAL, drb REAL, reb REAL, ast REAL, stl REAL, blk REAL, blka REAL,
    tov REAL, pf REAL, fd REAL, pir REAL,
    PRIMARY KEY (player_id, season_id, source)
);

CREATE TABLE IF NOT EXISTS games (
    season_id    TEXT NOT NULL,
    gamecode     INTEGER NOT NULL,
    round        INTEGER,
    phase        TEXT,
    utc_date     TEXT,
    home_team_id TEXT,
    away_team_id TEXT,
    home_score   INTEGER,
    away_score   INTEGER,
    played       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (season_id, gamecode)
);

-- Per-game box scores from api-live .../games/{gamecode}/stats (JSON payload).
-- Current season only in practice; payload is already site-shaped.
CREATE TABLE IF NOT EXISTS game_boxscores (
    season_id TEXT NOT NULL,
    gamecode  INTEGER NOT NULL,
    payload   TEXT NOT NULL,
    PRIMARY KEY (season_id, gamecode)
);

CREATE TABLE IF NOT EXISTS standings (
    season_id      TEXT NOT NULL,
    round          INTEGER NOT NULL,
    group_name     TEXT NOT NULL DEFAULT '',   -- EuroCup group stages
    team_id        TEXT NOT NULL,
    position       INTEGER,
    games_played   INTEGER,
    wins           INTEGER,
    losses         INTEGER,
    points_for     INTEGER,
    points_against INTEGER,
    PRIMARY KEY (season_id, round, group_name, team_id)
);

CREATE TABLE IF NOT EXISTS roster_snapshots (
    snapshot_date TEXT NOT NULL,
    season_id     TEXT NOT NULL,
    team_id       TEXT NOT NULL,
    player_id     TEXT NOT NULL,
    dorsal        TEXT,
    position_name TEXT,
    active        INTEGER,
    stint_start   TEXT,
    stint_end     TEXT,
    last_team     TEXT,                         -- free-text origin from the feed
    PRIMARY KEY (snapshot_date, season_id, team_id, player_id)
);

CREATE TABLE IF NOT EXISTS movements (
    movement_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id      TEXT NOT NULL,
    date_detected  TEXT NOT NULL,
    season_id      TEXT,
    from_team_id   TEXT,
    to_team_id     TEXT,
    from_label     TEXT,                        -- origin outside EL/EC (people.lastTeam)
    movement_type  TEXT NOT NULL,               -- transfer | arrival | departure
    status         TEXT NOT NULL DEFAULT 'confirmed_roster',
        -- confirmed_roster | reported | rumour  (news layer, future)
    low_confidence INTEGER NOT NULL DEFAULT 0,
    fee_eur        INTEGER,
    salary_eur     INTEGER,
    contract_years REAL,
    source_url     TEXT,
    confidence     REAL
);
CREATE UNIQUE INDEX IF NOT EXISTS movements_dedupe ON movements (
    player_id, date_detected, movement_type,
    COALESCE(from_team_id, ''), COALESCE(to_team_id, '')
);

CREATE TABLE IF NOT EXISTS valuations (
    player_id      TEXT NOT NULL,
    valuation_date TEXT NOT NULL,
    value_eur      INTEGER NOT NULL,
    value_low      INTEGER NOT NULL,
    value_high     INTEGER NOT NULL,
    model_version  TEXT NOT NULL,
    inputs_json    TEXT NOT NULL,
    PRIMARY KEY (player_id, valuation_date, model_version)
);

-- GDPR-minimal availability status from public league/club filings.
-- NEVER store body part, diagnosis, surgery notes, or expected-return medical text.
CREATE TABLE IF NOT EXISTS injury_status (
    player_id    TEXT NOT NULL,
    as_of        TEXT NOT NULL,                 -- ISO date of the report
    season_id    TEXT,
    round        INTEGER,
    status       TEXT NOT NULL,                 -- out | questionable | available
    provenance   TEXT NOT NULL,                 -- official | reported
    source_url   TEXT NOT NULL,
    source_outlet TEXT,
    PRIMARY KEY (player_id, as_of)
);

-- Contract end year only (not salary). High-confidence extractions only.
CREATE TABLE IF NOT EXISTS contracts (
    player_id          TEXT NOT NULL,
    contract_end_year  INTEGER NOT NULL,        -- calendar year contract runs through (e.g. 2028)
    announced_on       TEXT,                    -- ISO date if known
    provenance         TEXT NOT NULL,           -- official | reported
    source_url         TEXT NOT NULL,
    source_outlet      TEXT,
    confidence         REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (player_id, contract_end_year, source_url)
);

-- Attributed transfer/interest claims. Headline + URL only; no article body.
CREATE TABLE IF NOT EXISTS claims (
    claim_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id      TEXT NOT NULL,
    claim_type     TEXT NOT NULL,               -- interest | talks | agreement | signing
    summary        TEXT NOT NULL,               -- our one-line paraphrase / headline truncate
    status         TEXT NOT NULL DEFAULT 'rumour',  -- rumour | reported
    source_outlet  TEXT NOT NULL,
    source_url     TEXT NOT NULL,
    published_at   TEXT,
    ingested_at    TEXT NOT NULL,
    language       TEXT NOT NULL DEFAULT 'en',
    confidence     REAL NOT NULL DEFAULT 0.0,
    trending       INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS claims_dedupe ON claims (player_id, source_url);

-- Wikidata / external identity grounding (not stats).
CREATE TABLE IF NOT EXISTS player_xrefs (
    player_id   TEXT NOT NULL,
    system      TEXT NOT NULL,                  -- wikidata | nba | balldontlie
    external_id TEXT NOT NULL,
    PRIMARY KEY (player_id, system)
);
"""


def connect(path: Path | str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = DELETE")
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    # Additive columns for DBs created before logo_url existed.
    team_cols = {r[1] for r in conn.execute("PRAGMA table_info(teams)")}
    if "logo_url" not in team_cols:
        conn.execute("ALTER TABLE teams ADD COLUMN logo_url TEXT")
    player_cols = {r[1] for r in conn.execute("PRAGMA table_info(players)")}
    if "birth_country" not in player_cols:
        conn.execute("ALTER TABLE players ADD COLUMN birth_country TEXT")
    if "nationalities" not in player_cols:
        conn.execute("ALTER TABLE players ADD COLUMN nationalities TEXT")
    conn.commit()


def upsert(conn: sqlite3.Connection, table: str, key_cols: list[str], row: dict) -> None:
    cols = list(row)
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c not in key_cols)
    sql = (
        f"INSERT INTO {table} ({', '.join(cols)}) "
        f"VALUES ({', '.join('?' * len(cols))}) "
        f"ON CONFLICT ({', '.join(key_cols)}) DO UPDATE SET {updates}"
        if updates
        else f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) "
             f"VALUES ({', '.join('?' * len(cols))})"
    )
    conn.execute(sql, [row[c] for c in cols])


def scratch_copy() -> Path:
    """Copy the live DB to a scratch path; pipelines write there and only
    promote (os.replace) after QA gates pass — a failed run never leaves a
    partially-written live DB."""
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    scratch = SCRATCH_DIR / "work.sqlite"
    if DB_PATH.exists():
        shutil.copyfile(DB_PATH, scratch)
    elif scratch.exists():
        scratch.unlink()
    return scratch


def promote(scratch: Path) -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    scratch.replace(DB_PATH)


def promote_if_clean(conn, scratch: Path, **gate_kwargs) -> None:
    """Commit the scratch DB and promote it only when every QA gate passes."""
    import sys

    from pipelines.lib.qa_gates import run_gates

    conn.commit()
    failures = run_gates(conn, **gate_kwargs)
    if failures:
        for failure in failures:
            print(f"QA GATE FAILED [{failure.gate}] {failure.detail}", file=sys.stderr)
        conn.close()
        sys.exit(1)
    conn.close()
    promote(scratch)
