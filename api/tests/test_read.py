"""POST /read: Claude fills the recommendation form. The model itself is stood in for; no test calls it."""
from api import settings
from api.matcher import reader

from .conftest import client  # noqa: F401


def stand_in(monkeypatch, answer):
    seen = {}

    def fake(text, need, asking, models):
        seen.update(text=text, need=need, asking=asking, models=[m["id"] for m in models])
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(settings, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(reader, "ask_model", fake)
    reader._recent.clear()
    monkeypatch.setattr(reader, "_refused_key", "")
    return seen


def test_off_without_a_key(client, monkeypatch):
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    r = client.post("/read", json={"text": "a chatbot"})
    assert r.status_code == 503 and r.json()["code"] == "llm_off"
    assert client.get("/status").json()["reads_with_model"] is False


def test_returns_only_what_the_form_can_hold(client, monkeypatch):
    seen = stand_in(monkeypatch, {"kind": "chat", "model_id": "not-a-model", "users": 200, "feel": "warp", "say": " Fine. "})
    r = client.post("/read", json={"text": "a chatbot for 200 people", "need": {"feel": "fast"}, "asking": "kind"})
    assert r.status_code == 200
    assert r.json() == {"fields": {"kind": "chat", "users": 200}, "say": "Fine."}
    assert seen["asking"] == "kind" and seen["need"] == {"feel": "fast"}
    assert "qwen2.5:0.5b" not in seen["models"] and "llama-3.3-70b" in seen["models"]     # machine models are not offered
    assert client.get("/status").json()["reads_with_model"] is True


def test_nulls_and_bad_numbers_are_left_out(client, monkeypatch):
    stand_in(monkeypatch, {"kind": None, "model_id": "llama-3.3-70b", "users": 0, "feel": None, "say": None})
    assert client.post("/read", json={"text": "llama 70b"}).json() == {"fields": {"model_id": "llama-3.3-70b"}, "say": None}


def test_a_model_that_does_not_answer_is_a_502(client, monkeypatch):
    stand_in(monkeypatch, RuntimeError("no network"))
    r = client.post("/read", json={"text": "a chatbot"})
    assert r.status_code == 502 and r.json()["code"] == "llm_failed"


def test_a_refused_key_is_not_tried_again(client, monkeypatch):
    class AuthenticationError(Exception):
        pass
    stand_in(monkeypatch, AuthenticationError("invalid x-api-key"))
    assert client.post("/read", json={"text": "a chatbot"}).json()["code"] == "llm_failed"
    assert client.post("/read", json={"text": "a chatbot"}).json()["code"] == "llm_off"
    assert client.get("/status").json()["reads_with_model"] is False


def test_empty_and_long_messages_are_refused(client, monkeypatch):
    stand_in(monkeypatch, {})
    assert client.post("/read", json={"text": "  "}).json()["code"] == "no_text"
    assert client.post("/read", json={"text": "x" * 601}).json()["code"] == "too_long"


def test_too_many_reads_in_a_minute(client, monkeypatch):
    stand_in(monkeypatch, {"kind": "chat"})
    for _ in range(reader.PER_MINUTE):
        assert client.post("/read", json={"text": "a chatbot"}).status_code == 200
    assert client.post("/read", json={"text": "a chatbot"}).json()["code"] == "busy"
