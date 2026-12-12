"""Loading the operator's spreadsheet (C6). Every row below is a test input in a throwaway database."""
import io
from datetime import date
from pathlib import Path

from openpyxl import Workbook, load_workbook

from api.columns import SHEETS

from .conftest import DESK

TEMPLATE = Path(__file__).resolve().parents[2] / "data" / "template.xlsx"


def book(**rows) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, cols in SHEETS.items():
        ws = wb.create_sheet(name)
        ws.append(cols)
        for r in rows.get(name, []):
            ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def send(client, data):
    return client.post("/import", content=data, headers={**DESK, "Content-Type": "application/octet-stream"})


def test_template_has_the_five_sheets_and_no_rows():
    wb = load_workbook(TEMPLATE)
    assert wb.sheetnames == list(SHEETS)
    for name, cols in SHEETS.items():
        rows = list(wb[name].iter_rows(values_only=True))
        assert len(rows) == 1 and list(rows[0][:len(cols)]) == cols


def test_the_empty_template_loads_nothing(client):
    r = send(client, TEMPLATE.read_bytes())
    assert r.json()["loaded"] == {"machines": 0, "commitments": 0, "deals": 0, "partners": 0}


def test_a_full_sheet_loads_and_counts(client):
    r = send(client, book(
        Inventory=[["Test site", "H100", 2, 8]],
        Commitments=[["Test customer", "Test site", "H100", 12, "2020-01-01", "2099-01-01"]],
        Partners=[["Test partner", "integrator", "H100", 2]],
        Deals=[["Test partner", "Other customer", "H100", 2, date.today().isoformat(), 1000, "60%"]]))
    assert r.status_code == 200, r.json()
    assert r.json()["loaded"] == {"machines": 2, "commitments": 1, "deals": 1, "partners": 1}
    cap = client.get("/capacity", headers=DESK).json()["rows"]
    assert len(cap) == 2 and sum(row["periods"][0]["free"] for row in cap) == 2      # 16 - 12 sold - 2 dealt
    assert sum(row["periods"][0]["sold"] for row in cap) == 14
    a = client.get("/allocable", headers=DESK).json()["chips"][0]
    assert (a["chip"], a["can_offer"], a["best_site"]) == ("H100", 2, "Test site")
    deal = client.get("/deals", headers=DESK).json()["deals"][0]
    assert (deal["status"], deal["partner"], deal["chance"]) == ("approved", "Test partner", 0.6)


def test_a_deal_can_spread_over_machines_at_one_site(client):
    send(client, book(Inventory=[["Test site", "H100", 2, 8]]))
    r = client.post("/deals", headers=DESK, json={"end_customer": "Test customer", "seller_name": "Test seller",
                                                  "chip": "H100", "count": 12, "shape": 4, "periods": 2})
    assert r.status_code == 200 and r.json()["hold"]["site"] == "Test site"
    r = client.post("/deals", headers=DESK, json={"end_customer": "Other customer", "seller_name": "Test seller",
                                                  "chip": "H100", "count": 8, "shape": 8, "periods": 2})
    assert r.status_code == 409          # 4 left, and not 8 together on one machine


def test_bad_rows_load_nothing_and_say_where(client):
    r = send(client, book(Inventory=[["Test site", "H100", "two", 8], ["Test site", "NOT-A-CHIP", 1, 8]],
                          Commitments=[["Test customer", "Test site", "H100", 1, "2027-02-01", "2027-01-01"]]))
    body = r.json()
    assert r.status_code == 400 and body["code"] == "bad_rows"
    msgs = [e["message"] for e in body["errors"]]
    assert "Row 2 on Inventory: machines should be a number, not 'two'" in msgs
    assert any(m.startswith("Row 3 on Inventory: chip 'NOT-A-CHIP' is not a chip") for m in msgs)
    assert "Row 2 on Commitments: the end date is before the start date" in msgs
    assert client.get("/capacity", headers=DESK).json()["rows"] == []


def test_commitments_that_do_not_fit_load_nothing(client):
    r = send(client, book(Inventory=[["Test site", "H100", 1, 8]],
                          Commitments=[["Test customer", "Test site", "H100", 9, "2027-01-01", "2027-02-01"]]))
    assert r.status_code == 400 and r.json()["errors"][0]["row"] == 2
    assert client.get("/capacity", headers=DESK).json()["rows"] == []


def test_a_missing_sheet_or_column_or_a_bad_file_is_named(client):
    wb = Workbook()
    wb.active.title = "Inventory"
    wb.active.append(["site", "chip", "machines"])
    out = io.BytesIO()
    wb.save(out)
    msgs = [e["message"] for e in send(client, out.getvalue()).json()["errors"]]
    assert "Row 1 on Inventory: the column 'gpus_per_machine' is missing" in msgs
    assert "Partners: the sheet 'Partners' is missing" in msgs
    assert send(client, b"not a spreadsheet").json()["errors"][0]["sheet"] is None
    assert send(client, b"").json()["code"] == "no_file"


def test_a_second_import_replaces_the_first_and_keeps_joined_machines(client):
    r = client.post("/agents/register", json={"name": "Test machine", "join_code": "test-join", "models_available": []})
    client.post("/agents/heartbeat", json={"status": "idle"}, headers={"X-Agent-Token": r.json()["agent_token"]})
    send(client, book(Inventory=[["Test site", "H100", 3, 8]]))
    send(client, book(Inventory=[["Test site", "L40S", 1, 8]]))
    rows = client.get("/capacity", headers=DESK).json()["rows"]
    assert sorted(r["chip"] for r in rows) == ["L40S", "m1"]


def test_a_deal_from_the_tool_is_kept_or_the_import_refused(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    client.post("/deals", headers=DESK, json={"end_customer": "Test customer", "seller_name": "Test seller",
                                              "chip": "H100", "count": 8, "periods": 2})
    assert send(client, book(Inventory=[["Test site", "H100", 1, 8]])).status_code == 200
    assert client.get("/allocable", headers=DESK).json()["chips"][0]["can_offer"] == 0      # still held
    r = send(client, book(Inventory=[["Test site", "H100", 1, 4]]))
    assert r.status_code == 400 and "would no longer fit" in r.json()["error"]


def test_arrivals_count_only_from_their_date(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]], Arrivals=[["Test site", "H100", 16, "2099-01-01"]]))
    rows = client.get("/capacity", headers=DESK).json()["rows"]
    assert len(rows) == 3 and sum(r["periods"][0]["owned"] for r in rows) == 8
    assert client.get("/allocable", headers=DESK).json()["chips"][0]["can_offer"] == 8


def test_partners_only_from_the_desk(client):
    assert client.post("/import", content=b"x").status_code == 401


def test_the_operator_types_a_price_and_can_clear_it(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    mid = client.get("/machines", headers=DESK).json()["machines"][0]["id"]
    assert client.put(f"/machines/{mid}/price", json={"price_per_hour": 3.5}, headers=DESK).json()["ok"]
    assert client.get("/machines", headers=DESK).json()["machines"][0]["operator_price_per_hour"] == 3.5
    assert client.put(f"/machines/{mid}/price", json={"price_per_hour": "cheap"}, headers=DESK).status_code == 400
    client.put(f"/machines/{mid}/price", json={"price_per_hour": None}, headers=DESK)
    assert client.get("/machines", headers=DESK).json()["machines"][0]["operator_price_per_hour"] is None
    assert client.put(f"/machines/{mid}/price", json={"price_per_hour": 1}).status_code == 401


def test_the_template_can_be_downloaded(client):
    r = client.get("/template.xlsx")
    assert r.status_code == 200 and load_workbook(io.BytesIO(r.content)).sheetnames == list(SHEETS)
