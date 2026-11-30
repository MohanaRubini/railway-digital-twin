"""Compare fixed-trigger and ETA-based pre-arrival gate waiting time."""

from __future__ import annotations

import math
from dataclasses import dataclass
from collections.abc import Iterable

from .controller import CrossingConfig


@dataclass(frozen=True)
class SpeedScenario:
    speed_kmh: float
    fixed_wait_seconds: float
    dynamic_wait_seconds: float
    reduction_percent: float | None
    fixed_trigger_meets_margin: bool


def compare_speed_scenarios(
    speeds_kmh: Iterable[float],
    config: CrossingConfig = CrossingConfig(),
) -> tuple[SpeedScenario, ...]:
    """Compare gate-closed waiting before train arrival at constant speed."""
    scenarios: list[SpeedScenario] = []
    required_lead_time = config.gate_closing_seconds + config.safety_margin_seconds

    for speed_kmh in speeds_kmh:
        if not math.isfinite(speed_kmh) or speed_kmh <= 0:
            raise ValueError("Train speeds must be finite and greater than zero.")

        speed_mps = speed_kmh / 3.6
        fixed_trigger_eta = config.fixed_trigger_distance_m / speed_mps
        fixed_wait = max(fixed_trigger_eta - config.gate_closing_seconds, 0.0)
        dynamic_wait = config.safety_margin_seconds
        reduction = (
            (fixed_wait - dynamic_wait) / fixed_wait * 100
            if fixed_wait > 0
            else None
        )
        scenarios.append(
            SpeedScenario(
                speed_kmh=speed_kmh,
                fixed_wait_seconds=fixed_wait,
                dynamic_wait_seconds=dynamic_wait,
                reduction_percent=reduction,
                fixed_trigger_meets_margin=fixed_trigger_eta >= required_lead_time,
            )
        )

    if not scenarios:
        raise ValueError("Provide at least one train speed to simulate.")

    return tuple(scenarios)
