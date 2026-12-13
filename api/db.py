"""SQLite connection and schema. Tables are created on startup if missing."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from . import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (id INTEGER PRIMARY KEY, name TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS chips (
  id TEXT PRIMARY KEY, name TEXT, memory_gb REAL, mem_bandwidth_gbps REAL,
  compute_tflops REAL, price_per_hour REAL,
  source_url TEXT, date_read TEXT, needs_source INTEGER DEFAULT 0,
  added_by_user INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS machines (
  id INTEGER PRIMARY KEY, site_id INTEGER, chip_id TEXT, gpus INTEGER,
  status TEXT DEFAULT 'up', available_from TEXT,
  agent_token TEXT, reported_name TEXT, reported_chip TEXT, reported_os TEXT,
  memory_gb REAL, last_seen TEXT, operator_price_per_hour REAL,
  -- not in the plan's schema; added so the desk can show them:
  has_nvidia INTEGER DEFAULT 0, models_available TEXT, agent_status TEXT, tokens_per_s REAL,
  via TEXT DEFAULT 'agent',       -- 'agent', or 'browser' for a tab that joined and cannot run jobs
  source TEXT,                    -- 'import' for a machine from the operator's spreadsheet
  specs TEXT, live TEXT,          -- JSON: what the machine is, and how hard it is working as of its last heartbeat
  test_after_id INTEGER DEFAULT 0 -- only use measurements after this registration for new rental quotes
);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY, deal_id INTEGER, machine_id INTEGER, model_id TEXT,
  status TEXT, tokens_per_s REAL, started_at TEXT, stopped_at TEXT, note TEXT,
  -- not in the plan's schema; added for the job queue:
  kind TEXT DEFAULT 'serve', prompt TEXT, reply TEXT, stop_state INTEGER DEFAULT 0, created_at TEXT,
  seconds INTEGER, steps_per_s REAL,  -- for the built-in training task
  target_ms REAL, reason TEXT,        -- for a job sent to the dispatcher: the speed limit asked for, and why this machine
  rental_id INTEGER,                  -- a job a renter started on the computer they rented
  any_model INTEGER DEFAULT 0,        -- 1 when the sender named no model, so another machine may use its own
  tried TEXT                          -- machine ids that already failed this job, so it is not sent there again
);
CREATE TABLE IF NOT EXISTS rentals (
  id INTEGER PRIMARY KEY, token TEXT UNIQUE, machine_id INTEGER, kind TEXT, reason TEXT, note TEXT,
  tried TEXT, started_at TEXT, ends_at TEXT, ended_at TEXT,
  quote TEXT  -- accepted terms (JSON), null for rentals started without a quote
);
CREATE TABLE IF NOT EXISTS commitments (
  id INTEGER PRIMARY KEY, customer TEXT, site_id INTEGER, chip_id TEXT,
  count INTEGER, shape INTEGER DEFAULT 8, start TEXT, end TEXT
);
CREATE TABLE IF NOT EXISTS placements (
  id INTEGER PRIMARY KEY, machine_id INTEGER, gpus INTEGER, kind TEXT,
  ref_id INTEGER, start TEXT, end TEXT
);
CREATE TABLE IF NOT EXISTS market (
  gpu TEXT, provider TEXT, field TEXT, value REAL, note TEXT, source_url TEXT, read_at TEXT,
  PRIMARY KEY (gpu, provider, field)
);
CREATE INDEX IF NOT EXISTS placements_machine ON placements (machine_id, end);
CREATE TABLE IF NOT EXISTS partners (
  id INTEGER PRIMARY KEY, name TEXT, kind TEXT, token TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS allocations (
  partner_id INTEGER, chip_id TEXT, max_gpus INTEGER,
  PRIMARY KEY (partner_id, chip_id)
);
CREATE TABLE IF NOT EXISTS deals (
  id INTEGER PRIMARY KEY, brought_by TEXT, partner_id INTEGER, seller_name TEXT,
  end_customer TEXT, end_customer_key TEXT, chip_id TEXT, count INTEGER,
  shape INTEGER, site_id INTEGER, start TEXT, periods INTEGER,
  chance REAL DEFAULT 0.5, status TEXT, conflict INTEGER DEFAULT 0, created_at TEXT,
  model_id TEXT,  -- not in the plan's schema; which model an approved deal serves on a real machine
  source TEXT     -- 'import' for a deal from the operator's spreadsheet
);
CREATE TABLE IF NOT EXISTS holds (
  id INTEGER PRIMARY KEY, deal_id INTEGER, site_id INTEGER, chip_id TEXT,
  count INTEGER, shape INTEGER, start TEXT, periods INTEGER,
  expires_at TEXT, released INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS profiles (
  id INTEGER PRIMARY KEY, partner_id INTEGER, name TEXT, model_id TEXT,
  bits INTEGER, input_tokens INTEGER, output_tokens INTEGER,
  context_tokens INTEGER, ms_per_token REAL, first_token_s REAL
);
CREATE TABLE IF NOT EXISTS measurements (
  id INTEGER PRIMARY KEY, chip_id TEXT, model_id TEXT, input_tokens INTEGER,
  output_tokens INTEGER, batch INTEGER, ms_per_token REAL, first_token_s REAL,
  requests_per_s REAL, source TEXT, source_note TEXT, date TEXT
);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, kind TEXT, payload TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, who TEXT, action TEXT, detail TEXT, at TEXT);
"""


# Columns added after the first version. A database file made earlier gets them on startup,
# so a server that is already running keeps its rows.
ADDED = {
    "machines": [("has_nvidia", "INTEGER DEFAULT 0"), ("models_available", "TEXT"), ("agent_status", "TEXT"),
                 ("tokens_per_s", "REAL"), ("via", "TEXT DEFAULT 'agent'"), ("source", "TEXT"),
                 ("specs", "TEXT"), ("live", "TEXT"), ("test_after_id", "INTEGER DEFAULT 0")],
    "jobs": [("kind", "TEXT DEFAULT 'serve'"), ("prompt", "TEXT"), ("reply", "TEXT"),
             ("stop_state", "INTEGER DEFAULT 0"), ("created_at", "TEXT"),
             ("seconds", "INTEGER"), ("steps_per_s", "REAL"), ("target_ms", "REAL"), ("reason", "TEXT"), ("tried", "TEXT"), ("any_model", "INTEGER DEFAULT 0"), ("rental_id", "INTEGER")],
    "rentals": [("quote", "TEXT")],
    "deals": [("model_id", "TEXT"), ("source", "TEXT")],
}


def migrate(con: sqlite3.Connection) -> None:
    for table, cols in ADDED.items():
        have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, kind in cols:
            if have and name not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(settings.DATABASE_PATH, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    return con


def init() -> None:
    """Creates the tables. Inserts nothing except the published chips in data/chips.json."""
    con = connect()
    cols = {r["name"] for r in con.execute("PRAGMA table_info(machines)")}
    if cols and "agent_token" not in cols:
        # A database file from the first scaffold, before real machines. It never held real rows.
        con.close()
        old = Path(settings.DATABASE_PATH)
        old.replace(old.with_name(old.name + ".old"))
        con = connect()
    con.executescript(SCHEMA)
    migrate(con)
    chips = json.loads((Path(__file__).resolve().parent.parent / "data" / "chips.json").read_text(encoding="utf-8"))["chips"]
    for c in chips:
        con.execute(
            "INSERT INTO chips (id, name, memory_gb, mem_bandwidth_gbps, compute_tflops, price_per_hour,"
            " source_url, date_read, needs_source) VALUES (?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(id) DO UPDATE SET memory_gb=excluded.memory_gb,"
            " mem_bandwidth_gbps=excluded.mem_bandwidth_gbps, compute_tflops=excluded.compute_tflops,"
            " price_per_hour=excluded.price_per_hour, source_url=excluded.source_url,"
            " date_read=excluded.date_read, needs_source=excluded.needs_source"
            " WHERE chips.added_by_user=0 AND (chips.date_read IS NULL OR chips.date_read < excluded.date_read)",
            (c["id"], c["name"], c["memory_gb"], c["mem_bandwidth_gbps"], c["compute_tflops"],
             c["price_per_hour"], c["source_url"], c["date_read"], int(c["needs_source"])))
    con.close()


@contextmanager
def transaction():
    """Use for holds: BEGIN IMMEDIATE takes the write lock before the check."""
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        con.close()
