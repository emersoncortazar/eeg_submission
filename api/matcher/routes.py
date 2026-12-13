"""Partner matching, chip prices, profiles and measurements."""
from fastapi import APIRouter, Depends, Header

from .. import db
from ..common import Fail, desk, iso, not_built, now, partner
from .traffic import traffic_summary

router = APIRouter()
READY = True      # the Lightning tab shows its recommendation screen


@router.get("/models")
def models():
    """The models a recommendation can be asked for, smallest first. Their facts are in data/models.json with sources."""
    from .live import MODELS
    return {"models": [{k: m[k] for k in ("id", "name", "params_billion", "source_url")}
                       for m in sorted(MODELS.values(), key=lambda m: m["params_billion"])]}


@router.post("/match")
def match(body: dict, x_partner_token: str | None = Header(None)):
    if body.get("fleet", "ours") not in ("ours", "lightning_list"):
        raise Fail(400, "Choose our machines or Lightning's price list.", "bad_fleet")
    public = body.get("fleet") == "lightning_list"
    who = None if public else partner(x_partner_token)
    checked = None
    if body.get("parsed") is not None or body.get("text") is not None or body.get("form") is None:
        from ..agents.dispatch import MODEL_SIZE
        from .live import MODELS
        from .parse import guard

        if body.get("form") is not None:
            raise Fail(400, "Send a form or a parsed request, one at a time.", "bad_form")
        bits = None if public else {mid: int(width * 8) for mid, (_, width) in MODEL_SIZE.items()}
        checked = guard(body.get("parsed"), models=MODELS, start=body.get("start"),
                        periods=body.get("periods"), serving_bits=bits)
        # Keep the requested dates. Top-level dates are defaults for missing fields only.
        body = {"form": checked["form"]}

    if public:
        from .lightning import list_match
        result = list_match(body)
    else:
        from .live import live_match
        result = live_match(body, who)
    result["traffic"] = traffic_summary(result["form"]["users_at_peak"])
    if checked:
        result["assumptions"] = checked["assumptions"] + result["assumptions"]
        result["questions"] = checked["questions"]
    return result


@router.get("/chips")
def chips():
    from .lightning import CATALOG

    con = db.connect()
    out = [dict(r) for r in con.execute("SELECT * FROM chips ORDER BY price_per_hour IS NULL, price_per_hour")]
    con.close()
    # Specs and prices have different sources. Studio-only rates have a note in place of a public link.
    published = {c["id"]: c for c in CATALOG["chips"]}
    for row in out:
        c = published.get(row["id"])
        if not row["added_by_user"] and c and row["price_per_hour"] == c["price_per_hour"]:
            row["price_note"] = c.get("price_note")
            row["price_source_url"] = None if row["price_note"] else CATALOG["price_source_url"]
    return {"chips": out}


@router.post("/chips", dependencies=[Depends(desk)])
def add_chip(body: dict):
    if not body.get("id") or not body.get("source_url"):
        raise Fail(400, "A chip needs an id and a link to where its numbers were published.", "no_source")
    con = db.connect()
    try:
        con.execute("INSERT INTO chips (id, name, memory_gb, mem_bandwidth_gbps, compute_tflops, price_per_hour,"
                    " source_url, date_read, added_by_user) VALUES (?,?,?,?,?,?,?,?,1)",
                    (body["id"], body.get("name") or body["id"], body.get("memory_gb"), body.get("mem_bandwidth_gbps"),
                     body.get("compute_tflops"), body.get("price_per_hour"), body["source_url"], iso(now())[:10]))
    except db.sqlite3.IntegrityError:
        raise Fail(409, "A chip with that id is already in the table.", "exists")
    finally:
        con.close()
    return {"ok": True, "id": body["id"]}


PROFILE = ["name", "model_id", "bits", "input_tokens", "output_tokens", "context_tokens", "ms_per_token", "first_token_s"]


@router.get("/profiles")
def profiles(who: dict = Depends(partner)):
    con = db.connect()
    out = [dict(r) for r in con.execute(f"SELECT id, {', '.join(PROFILE)} FROM profiles WHERE partner_id = ?", (who["id"],))]
    con.close()
    return {"profiles": out}


@router.post("/profiles")
def add_profile(body: dict, who: dict = Depends(partner)):
    if not body.get("name") or not body.get("model_id"):
        raise Fail(400, "A product needs a name and a model.", "bad_profile")
    con = db.connect()
    pid = con.execute(f"INSERT INTO profiles (partner_id, {', '.join(PROFILE)}) VALUES (?{',?' * len(PROFILE)})",
                      (who["id"], *[body.get(k) for k in PROFILE])).lastrowid
    con.close()
    return {"id": pid}


@router.get("/price-to-win", dependencies=[Depends(desk)])
def price_to_win():
    not_built("Price to win")


MEASURE = ["chip_id", "model_id", "input_tokens", "output_tokens", "batch", "ms_per_token", "first_token_s",
           "requests_per_s", "source", "source_note"]


DID_NOT_FIT = "did not fit"     # source_note of a row with no speed: the model would not load on that machine


@router.get("/measurements")
def measurements():
    con = db.connect()
    rows = [dict(r) for r in con.execute("SELECT * FROM measurements ORDER BY id")]
    per = [dict(r) for r in con.execute("SELECT chip_id, COUNT(*) count FROM measurements WHERE ms_per_token IS NOT NULL GROUP BY chip_id")]
    con.close()
    return {"measurements": rows, "per_chip": per}


@router.post("/measurements")
def add_measurement(body: dict, x_agent_token: str | None = Header(None), x_desk_passcode: str | None = Header(None)):
    """From a machine's own self-test (agent token), or a published result typed in on the desk."""
    con = db.connect()
    try:
        m = con.execute("SELECT chip_id FROM machines WHERE agent_token = ?", (x_agent_token or "",)).fetchone()
        if m:
            body = {**body, "chip_id": m["chip_id"], "source": "measured"}     # a machine can only report itself
        else:
            desk(x_desk_passcode)
            if body.get("source") != "published" or not body.get("source_note"):
                raise Fail(400, "A result that did not come from a machine needs its published source.", "no_source")
        did_not_fit = body.get("ms_per_token") is None and body.get("source_note") == DID_NOT_FIT
        if not body.get("chip_id") or not body.get("model_id") or not (
                did_not_fit or isinstance(body.get("ms_per_token"), (int, float))):
            raise Fail(400, "A measurement needs a chip, a model and a time per token.", "bad_measurement")
        if did_not_fit:     # a model that would not load: kept as a fact, never used as a speed
            body = {**body, "first_token_s": None, "requests_per_s": None}
        con.execute(f"INSERT INTO measurements ({', '.join(MEASURE)}, date) VALUES (?{',?' * len(MEASURE)})",
                    (*[body.get(k) for k in MEASURE], iso(now())))
    finally:
        con.close()
    return {"ok": True}
