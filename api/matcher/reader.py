"""Reads one typed message about a customer and fills the matcher's four fields, with Claude.

The model only fills the form (rule 3). It never names a GPU, a count or a price: POST /match does that.
The key stays on the server. When this fails for any reason the web app reads the message by its own fixed rules.
"""
import json
import time

from fastapi import APIRouter

from .. import settings
from ..common import Fail

router = APIRouter()

KINDS = {"chat": "a chat assistant", "qa": "short questions and answers", "lookup": "answers from documents",
         "summarize": "summarizing long text", "code": "writing code"}
FEELS = {"relaxed": "answers may take a while", "normal": "ordinary chat speed", "fast": "answers must feel instant"}
SLOTS = ("kind", "model_id", "users", "feel")
MAX_TEXT = 600           # characters in one message
PER_MINUTE = 40          # reads a minute, everyone together: the route is open and each read costs money
_recent: list[float] = []
_refused_key = ""       # a key Anthropic turned down; not tried again until the key changes


def ready() -> bool:
    """True when there is a key and Anthropic has not refused it."""
    return bool(settings.LLM_API_KEY) and settings.LLM_API_KEY != _refused_key


def choices() -> list[dict]:
    """The models a data center GPU is sized for. The two smallest run on our machines."""
    from .live import MODELS
    return sorted((m for m in MODELS.values() if m["params_billion"] >= 2), key=lambda m: m["params_billion"])


def _or_null(inner: dict) -> dict:
    return {"anyOf": [inner, {"type": "null"}]}


def _schema(models: list[dict]) -> dict:
    return {
        "type": "object", "additionalProperties": False, "required": [*SLOTS, "say"],
        "properties": {
            "kind": _or_null({"type": "string", "enum": list(KINDS)}),
            "model_id": _or_null({"type": "string", "enum": [m["id"] for m in models]}),
            "users": _or_null({"type": "integer"}),
            "feel": _or_null({"type": "string", "enum": list(FEELS)}),
            "say": _or_null({"type": "string"}),
        },
    }


def _system(models: list[dict]) -> str:
    return "\n".join([
        "You read one message from a person who sells GPU capacity. They are describing what their customer wants to run.",
        "Your only job is to fill a four-field form from what the message says. A separate program then works out which"
        " GPUs to sell; you never do that.",
        "",
        "The fields:",
        "- kind: what it is used for. " + "; ".join(f"{k} = {v}" for k, v in KINDS.items()) + ".",
        "- model_id: the model it runs. Only these exist: "
        + "; ".join(f"{m['id']} = {m['name']}" for m in models) + ".",
        "- users: how many people use it at the same moment, a whole number.",
        "- feel: how fast answers must come. " + "; ".join(f"{k} = {v}" for k, v in FEELS.items()) + ".",
        "",
        "Rules:",
        "- Fill a field only when the message settles it. Leave every other field null. Never guess, and never fill a"
        " field with a default.",
        "- The message may answer the question that was just asked with a bare word or number, such as \"200\" or"
        " \"fine\". Read it as the answer to that question.",
        "- The message may also change a field that is already known. Return the new value.",
        "- When the message names a model family with several sizes and no size (for example just \"llama\"), leave"
        " model_id null. The app asks which one. \"The smallest\" or \"the biggest\" does settle it.",
        "- When the message names a model that is not on the list, leave model_id null and say so in `say`.",
        "- A head count such as \"a team of 200\" counts as users.",
        "- `say` is for the person: at most two short plain sentences, for answering something they asked or"
        " explaining why a field was left empty. Use null when there is nothing to add. Do not repeat what you"
        " understood. Never ask a question in `say`, of any kind: the app asks every question itself, right after"
        " your sentence, so a question from you would be asked twice.",
        "- Never put a GPU, a number of GPUs, a price or a recommendation in `say`.",
    ])


def ask_model(text: str, need: dict, asking: str | None, models: list[dict]) -> dict:
    """One call to Claude. Returns the raw filled form. Kept apart so tests can stand in for it."""
    import anthropic

    client = anthropic.Anthropic(api_key=settings.LLM_API_KEY, timeout=15.0, max_retries=0)
    known = {k: need.get(k) for k in SLOTS if need.get(k) is not None}
    response = client.messages.create(
        model=settings.LLM_MODEL,
        max_tokens=2000,
        system=_system(models),
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": _schema(models)}},
        messages=[{"role": "user", "content": (
            f"Already known: {json.dumps(known) if known else 'nothing yet'}\n"
            f"Question just asked: {asking or 'none, the form is full'}\n"
            f"The message:\n<message>\n{text}\n</message>")}],
    )
    if response.stop_reason != "end_turn":      # a refusal or a cut-off answer has no form to read
        raise ValueError(f"stopped with {response.stop_reason}")
    return json.loads(next(b.text for b in response.content if b.type == "text"))


def clean(raw: dict, models: list[dict]) -> dict:
    """Only values the form can hold. Anything else the model returned is dropped."""
    out: dict = {}
    if raw.get("kind") in KINDS:
        out["kind"] = raw["kind"]
    if raw.get("model_id") in {m["id"] for m in models}:
        out["model_id"] = raw["model_id"]
    users = raw.get("users")
    if isinstance(users, int) and not isinstance(users, bool) and 1 <= users <= 1_000_000:
        out["users"] = users
    if raw.get("feel") in FEELS:
        out["feel"] = raw["feel"]
    return out


@router.post("/read")
def read(body: dict):
    """{ text, need?, asking? } -> { fields: { kind?, model_id?, users?, feel? }, say: string | null }. Open."""
    global _refused_key
    if not ready():
        raise Fail(503, "Reading with a language model is not set up.", "llm_off")
    text = str(body.get("text") or "").strip()
    if not text:
        raise Fail(400, "There was no text to read.", "no_text")
    if len(text) > MAX_TEXT:
        raise Fail(400, f"Keep the message under {MAX_TEXT} characters.", "too_long")
    t = time.monotonic()
    _recent[:] = [x for x in _recent if t - x < 60]
    if len(_recent) >= PER_MINUTE:
        raise Fail(429, "Too many messages in the last minute. Try again shortly.", "busy")
    _recent.append(t)
    need = body.get("need") if isinstance(body.get("need"), dict) else {}
    asking = body.get("asking") if body.get("asking") in SLOTS else None
    models = choices()
    try:
        raw = ask_model(text, need, asking, models)
    except Exception as e:      # no network, a bad key, a refusal, a timeout: the web app falls back to its own rules
        print(f"[read] the language model did not answer: {type(e).__name__}: {e}")
        if type(e).__name__ in ("AuthenticationError", "PermissionDeniedError"):
            _refused_key = settings.LLM_API_KEY      # a wrong key fails every time: stop asking, so the chat does not wait on it
        raise Fail(502, "The language model could not read that.", "llm_failed", why=f"{type(e).__name__}: {e}"[:300])
    say = raw.get("say") if isinstance(raw, dict) else None
    return {"fields": clean(raw if isinstance(raw, dict) else {}, models),
            "say": say.strip()[:400] if isinstance(say, str) and say.strip() else None}
