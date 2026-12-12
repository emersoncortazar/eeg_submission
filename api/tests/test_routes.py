"""Every route in docs/api.md answers. These are stubs for now; this guards the wiring."""
import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)

GETS = ["/health", "/chips", "/profiles", "/price-to-win", "/measurements", "/capacity?from=2026-12-07&weeks=12",
        "/allocable?start=2027-01-11&weeks=26", "/partner/sample-token-c/capacity", "/partners", "/deals",
        "/plan?weeks=12", "/calibration"]
POSTS = ["/match", "/chips", "/profiles", "/measurements", "/check", "/partners", "/deals",
         "/deals/41/approve", "/deals/41/decline", "/events"]


@pytest.mark.parametrize("path", GETS)
def test_get(path):
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", POSTS)
def test_post(path):
    assert client.post(path, json={}).status_code == 200


def test_match_tells_the_demo_story():
    r = client.post("/match", json={"text": "x", "start": "2027-01-11", "weeks": 26}).json()
    assert r["memory"]["total_gb"] == 29.7
    assert r["options"][0]["gpus"][0]["chip"] == "L40S"
