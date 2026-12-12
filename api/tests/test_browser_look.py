"""SS7 with a stand-in for String's browser. The price here is a test input only."""
import pytest

from api import settings
from api.market import browser
from api.tests.conftest import DESK


class Row:
    def __init__(self, text):
        self.text = text

    def inner_text(self):
        return self.text

    def screenshot(self):
        return b"\x89PNG fake"


class Cell:
    def __init__(self, page, name):
        self.page, self.name = page, name
        self.first = self

    def wait_for(self, timeout=None):
        if self.name not in self.page.rows:
            raise TimeoutError

    def locator(self, xpath):
        return Row(self.page.rows[self.name])


class Page:
    def __init__(self, rows):
        self.rows, self.visited = rows, []

    def goto(self, url, timeout=None):
        self.visited.append(url)

    def get_by_text(self, name, exact=False):
        return Cell(self, name)


class Browser:
    def __init__(self, page):
        self.contexts = [type("C", (), {"pages": [page]})()]


def fake(rows):
    page = Page(rows)
    return page, (lambda fn: fn(Browser(page)))


def test_reads_the_row_divides_by_gpus_and_keeps_proof(monkeypatch):
    monkeypatch.setattr(settings, "STRING_API_KEY", "test-only")
    page, connect = fake({"ND96isr H200 v5": "ND96isr H200 v5  96  1,900 GiB  $84.80/hour"})
    got = browser.look("H200", connect=connect)
    assert got["price_per_hour"] == 10.6 and "divided by 8" in got["note"]
    assert got["screenshot_png"] and got["source_url"].startswith("https://azure.microsoft.com/")
    assert page.visited == [got["source_url"]]          # only Azure's page from the read list


def test_says_what_is_missing(monkeypatch):
    monkeypatch.setattr(settings, "STRING_API_KEY", "")
    with pytest.raises(browser.LookFailed, match="STRING_API_KEY"):
        browser.look("H100", connect=lambda fn: None)
    monkeypatch.setattr(settings, "STRING_API_KEY", "test-only")
    with pytest.raises(browser.LookFailed, match="no machine size for L4"):
        browser.look("L4")
    _, connect = fake({})
    with pytest.raises(browser.LookFailed, match="not found"):
        browser.look("H100", connect=connect)
    _, connect = fake({"NC40ads H100 v5": "NC40ads H100 v5  Not available"})
    with pytest.raises(browser.LookFailed, match="no price"):
        browser.look("H100", connect=connect)


def test_route_is_for_the_desk_and_errors_in_plain_words(client, monkeypatch):
    assert client.post("/prices/look", json={"gpu": "H100"}).status_code == 401
    monkeypatch.setattr(settings, "STRING_API_KEY", "")
    r = client.post("/prices/look", json={"gpu": "H100"}, headers=DESK)
    assert r.status_code == 502 and "STRING_API_KEY" in r.json()["error"]
    assert client.post("/prices/look", json={}, headers=DESK).json()["code"] == "bad_gpu"
