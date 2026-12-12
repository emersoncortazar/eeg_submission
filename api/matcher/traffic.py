from dataclasses import dataclass
from math import ceil

from .. import settings
from .workload import Workload


# Each pair is (length multiplier, share of requests).
SIZES = [(0.5, 0.25), (1, 0.50), (2, 0.25)]
SLICES_PER_BUCKET = 4


@dataclass(frozen=True)
class TrafficSlice:
    input_tokens: int
    output_tokens: int
    requests_per_s: float


def _peak_rate(people: int) -> float:
    return people / settings.SECONDS_BETWEEN_REQUESTS * settings.PEAK_HEADROOM


def traffic_summary(people: int) -> dict:
    return dict(people=people, seconds_between_requests=settings.SECONDS_BETWEEN_REQUESTS,
                spare_percent=round((settings.PEAK_HEADROOM - 1) * 100, 6),
                requests_per_hour=round(_peak_rate(people) * 3600, 6))


def make_slices(workload: Workload) -> list[TrafficSlice]:
    rate = _peak_rate(workload.users_at_peak)
    slices = []

    for input_scale, input_share in SIZES:
        for output_scale, output_share in SIZES:
            prompt = ceil(workload.input_tokens * input_scale)
            reply = ceil(workload.output_tokens * output_scale)

            bucket_rate = rate * input_share * output_share
            slice_rate = bucket_rate / SLICES_PER_BUCKET

            for _ in range(SLICES_PER_BUCKET):
                slices.append(TrafficSlice(prompt, reply, slice_rate))

    return slices