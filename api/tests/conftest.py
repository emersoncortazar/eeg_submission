"""Tests run against their own empty database file. Nothing here appears in the product."""
import os
import tempfile

os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DESK_PASSCODE"] = "test-passcode"
os.environ["JOIN_CODE"] = "test-join"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api import db  # noqa: E402
from api.main import app  # noqa: E402

DESK = {"X-Desk-Passcode": "test-passcode"}


@pytest.fixture
def client():
    con = db.connect()
    for t in ("machines", "jobs", "rentals", "market", "commitments", "placements", "partners", "allocations", "deals", "holds",
              "profiles", "measurements", "events", "audit"):
        con.execute(f"DELETE FROM {t}")
    con.close()
    return TestClient(app)
