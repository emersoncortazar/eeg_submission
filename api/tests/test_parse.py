"""The extraction guard can be tested without sending customer text to a provider."""
import json

import pytest

from api.common import Fail
from api.matcher.live import MODELS
from api.matcher.parse import PROMPT, guard

WINDOW = dict(start="2026-12-12T18:00:00Z", periods=2)


def request(**values):
    blank = json.loads(PROMPT[PROMPT.index("{"):])
    return blank | dict(kind="chat", model_name="Llama 3.2 1B", users_at_peak=30) | values


def checked(raw, **kwargs):
    return guard(raw, models=MODELS, **WINDOW, **kwargs)


def test_chat_defaults_and_customer_budget():
    raw = request(budget_per_month=2000, questions=["How fast should it feel?"])
    result = checked(raw)
    assert result["form"] == dict(
        kind="chat", model_id="llama3.2:1b", bits=16, users_at_peak=30, input_tokens=1000,
        output_tokens=250, context_tokens=4000, first_token_s=2, ms_per_token=100,
        budget_per_month=2000, **WINDOW)
    assert result["questions"] == raw["questions"]
    assert raw["input_tokens"] is None and raw["assumptions"] == []
    for item in ("input", "output", "context", "bits", "speed", "start", "periods"):
        assert any(item in line for line in result["assumptions"])


@pytest.mark.parametrize("kind,expected", [
    ("qa", (500, 150, 4000, 2, 100)), ("lookup", (4000, 300, 4300, 3, 100)),
    ("summarize", (8000, 500, 8500, 5, 150)), ("code", (2000, 500, 4000, 2, 50)),
])
def test_questionnaire_presets(kind, expected):
    form = checked(request(kind=kind))["form"]
    keys = ("input_tokens", "output_tokens", "context_tokens", "first_token_s", "ms_per_token")
    assert tuple(form[k] for k in keys) == expected


def test_explicit_values_and_model_limits():
    raw = request(speed_words="Fast", bits=4, model_name="qwen2.5:0.5b",
                  start="2028-02-29", periods=520, input_tokens=600, output_tokens=300,
                  context_tokens=32768, budget_per_month=0, assumptions=["Word count converted."],
                  questions=["Any peak times?", "How many days?"])
    result = checked(raw, serving_bits={"qwen2.5:0.5b": 4})
    form = result["form"]
    assert (form["ms_per_token"], form["first_token_s"]) == (50, 1)
    assert form["model_id"] == "qwen2.5:0.5b"
    for key in ("bits", "start", "periods", "input_tokens", "output_tokens",
                "context_tokens", "budget_per_month"):
        assert form[key] == raw[key]
    assert "Word count converted." in result["assumptions"]
    assert result["questions"] == raw["questions"]


@pytest.mark.parametrize("changes", [
    {"bits": True}, {"bits": 4.0}, {"bits": 32}, {"users_at_peak": False}, {"users_at_peak": 0},
    {"users_at_peak": "30"}, {"users_at_peak": 2**53}, {"periods": 0}, {"periods": 521},
    {"start": "2026-02-29"}, {"start": "20261212"}, {"input_tokens": -1}, {"output_tokens": 0},
    {"context_tokens": 1249}, {"context_tokens": 131073}, {"params_billion": -1},
    {"budget_per_month": -1}, {"budget_per_month": True}, {"budget_per_month": float("inf")},
    {"params_billion": float("nan")}, {"kind": "train"}, {"kind": "something else"},
    {"questions": ["one", "two", "three"]}, {"questions": ["  "]}, {"assumptions": [None]},
    {"model_name": "unknown"}, {"model_name": "H100"}, {"speed_words": "$80/hour"},
    {"questions": ["Use 2 A100s?"]}, {"assumptions": ["The cost is 3 USD per hour."]},
    {"assumptions": ["Use an H100."]}, {"gpu_count": 2}, {"per_hour": 1}, {"options": []},
])
def test_bad_extraction_needs_manual_input(changes):
    with pytest.raises(Fail) as error:
        checked(request(**changes))
    assert error.value.status == 400 and error.value.body["code"] == "need_form"


def test_preserve_only_valid_manual_answers():
    raw = request(users_at_peak=None, budget_per_month=1200, speed_words="fast",
                  periods=3, questions=["How many people at once?"], gpus=["H100"])
    with pytest.raises(Fail) as error:
        checked(raw)
    assert error.value.body["prefill"] == {
        "kind": "chat", "model_id": "llama3.2:1b", "budget_per_month": 1200,
        "feel": "fast", "periods": 3,
    }


def test_no_guess_for_an_unknown_number_of_simultaneous_users():
    with pytest.raises(Fail) as error:
        checked(request(users_at_peak=None))
    assert "users_at_peak" not in error.value.body["prefill"]


def test_omitted_field_is_different_from_null():
    raw = request()
    del raw["bits"]
    with pytest.raises(Fail):
        checked(raw)


@pytest.mark.parametrize("raw", [None, "bad", [], {}])
def test_bad_shape(raw):
    with pytest.raises(Fail) as error:
        checked(raw)
    assert error.value.body["prefill"] == {}


def test_serving_precision_is_fixed_by_the_machine():
    bits = {"llama3.2:1b": 8}
    assert checked(request(), serving_bits=bits)["form"]["bits"] == 8
    with pytest.raises(Fail):
        checked(request(bits=16), serving_bits=bits)
