"""SQLite connection and schema. Tables are created on startup if missing."""
import sqlite3
from contextlib import contextmanager

from . import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (id INTEGER PRIMARY KEY, name TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS chips (
  id TEXT PRIMARY KEY, name TEXT, memory_gb REAL, mem_bandwidth_gbps REAL,
  compute_tflops REAL, price_per_hour REAL, price_is_sample INTEGER DEFAULT 0,
  source_url TEXT, date_read TEXT, needs_source INTEGER DEFAULT 0,
  added_by_user INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS machines (
  id INTEGER PRIMARY KEY, site_id INTEGER, chip_id TEXT, gpus INTEGER,
  status TEXT DEFAULT 'up', available_from TEXT
);
CREATE TABLE IF NOT EXISTS commitments (
  id INTEGER PRIMARY KEY, customer TEXT, site_id INTEGER, chip_id TEXT,
  count INTEGER, shape INTEGER DEFAULT 8, start TEXT, end TEXT
);
CREATE TABLE IF NOT EXISTS placements (
  id INTEGER PRIMARY KEY, machine_id INTEGER, gpus INTEGER, kind TEXT,
  ref_id INTEGER, start TEXT, end TEXT
);
CREATE TABLE IF NOT EXISTS partners (
  id INTEGER PRIMARY KEY, name TEXT, kind TEXT, token TEXT UNIQUE,
  is_sample INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS allocations (
  partner_id INTEGER, chip_id TEXT, max_gpus INTEGER,
  PRIMARY KEY (partner_id, chip_id)
);
CREATE TABLE IF NOT EXISTS deals (
  id INTEGER PRIMARY KEY, brought_by TEXT, partner_id INTEGER, seller_name TEXT,
  end_customer TEXT, end_customer_key TEXT, chip_id TEXT, count INTEGER,
  shape INTEGER, site_id INTEGER, start TEXT, weeks INTEGER,
  chance REAL DEFAULT 0.5, status TEXT, conflict INTEGER DEFAULT 0, created_at TEXT
);
CREATE TABLE IF NOT EXISTS holds (
  id INTEGER PRIMARY KEY, deal_id INTEGER, site_id INTEGER, chip_id TEXT,
  count INTEGER, shape INTEGER, start TEXT, weeks INTEGER,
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


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(settings.DATABASE_PATH, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    return con


def init() -> None:
    con = connect()
    con.executescript(SCHEMA)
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
