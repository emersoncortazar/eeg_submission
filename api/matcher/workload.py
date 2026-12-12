from typing import Literal

from pydantic import ConfigDict, Field, PositiveFloat, PositiveInt
from pydantic.dataclasses import dataclass

from ..common import PERIOD, parse, period_start


def check_window(start, periods):
    """The last period must fit on the calendar too."""
    try:
        return period_start(parse(start)) + periods * PERIOD
    except OverflowError:
        raise ValueError("The booking goes beyond the calendar.") from None


@dataclass(config=ConfigDict(
    strict=True,
    str_strip_whitespace=True,
    str_min_length=1,
    allow_inf_nan=False
))
class Workload:
    kind: Literal["chat", "qa", "lookup", "summarize", "code", "finetune", "train"]
    model_id: str
    bits: Literal[4, 8, 16]
    users_at_peak: PositiveInt
    input_tokens: PositiveInt
    output_tokens: PositiveInt
    context_tokens: PositiveInt
    ms_per_token: PositiveFloat
    first_token_s: PositiveFloat
    start: str
    periods: int = Field(ge=1, le=520)
    budget_per_month: float | None = Field(default=None, ge=0)

    def __post_init__(self):
        check_window(self.start, self.periods)

        if self.input_tokens + self.output_tokens > self.context_tokens:
            raise ValueError("The prompt and reply must fit in the context window.")