"""ETA-based crossing gate decisions with a fixed-distance fallback."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CrossingConfig:
    gate_closing_seconds: float = 12.0
    safety_margin_seconds: float = 5.0
    fixed_trigger_distance_m: float = 650.0

    def __post_init__(self) -> None:
        values = (
            self.gate_closing_seconds,
            self.safety_margin_seconds,
            self.fixed_trigger_distance_m,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Configuration values must be finite.")
        if self.gate_closing_seconds < 0 or self.safety_margin_seconds < 0:
            raise ValueError("Closing time and safety margin cannot be negative.")
        if self.fixed_trigger_distance_m <= 0:
            raise ValueError("Fixed trigger distance must be greater than zero.")


@dataclass(frozen=True)
class GateDecision:
    close_gate: bool
    mode: Literal["dynamic", "fixed-fallback"]
    eta_seconds: float | None
    reason: str


def _compare_eta_to_threshold(eta_seconds: float, threshold_seconds: float) -> int:
    if math.isclose(eta_seconds, threshold_seconds, rel_tol=1e-12, abs_tol=1e-12):
        return 0
    return -1 if eta_seconds < threshold_seconds else 1


def decide_gate_action(
    distance_m: float,
    speed_kmh: float | None,
    config: CrossingConfig = CrossingConfig(),
    sensors_available: bool = True,
) -> GateDecision:
    """Decide whether to close based on ETA, or use the fixed trigger."""
    if not math.isfinite(distance_m) or distance_m < 0:
        raise ValueError("Distance must be a finite, non-negative value.")

    if (
        not sensors_available
        or speed_kmh is None
        or not math.isfinite(speed_kmh)
        or speed_kmh <= 0
    ):
        close_gate = distance_m <= config.fixed_trigger_distance_m
        return GateDecision(
            close_gate=close_gate,
            mode="fixed-fallback",
            eta_seconds=None,
            reason=(
                "Train is within the fixed fallback trigger."
                if close_gate
                else "Train is beyond the fixed fallback trigger."
            ),
        )

    eta_seconds = distance_m / (speed_kmh / 3.6)
    required_seconds = config.gate_closing_seconds + config.safety_margin_seconds
    close_gate = _compare_eta_to_threshold(eta_seconds, required_seconds) <= 0
    return GateDecision(
        close_gate=close_gate,
        mode="dynamic",
        eta_seconds=eta_seconds,
        reason=(
            "ETA is within the gate-closing time and safety margin."
            if close_gate
            else "ETA is greater than the gate-closing time and safety margin."
        ),
    )
