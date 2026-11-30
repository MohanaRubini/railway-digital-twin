"""Replay sensor samples through the crossing controller and gate model."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .controller import CrossingConfig, _compare_eta_to_threshold, decide_gate_action

GateState = Literal["open", "closing", "closed"]


@dataclass(frozen=True)
class TrainSensorSample:
    elapsed_seconds: float
    distance_m: float
    speed_kmh: float | None
    sensors_available: bool = True


@dataclass(frozen=True)
class TwinSnapshot:
    elapsed_seconds: float
    distance_m: float
    speed_kmh: float | None
    eta_seconds: float | None
    controller_mode: Literal["dynamic", "fixed-fallback"]
    close_commanded: bool
    gate_state: GateState
    closure_started_in_time: bool | None
    reason: str


class CrossingDigitalTwin:
    """Stateful crossing model for live telemetry or recorded samples."""

    def __init__(self, config: CrossingConfig = CrossingConfig()) -> None:
        self.config = config
        self._close_requested_at: float | None = None
        self._closure_started_in_time: bool | None = None
        self._previous_elapsed: float | None = None

    def update(self, sample: TrainSensorSample) -> TwinSnapshot:
        """Process one reading and return the resulting gate/twin state."""
        if not math.isfinite(sample.elapsed_seconds) or sample.elapsed_seconds < 0:
            raise ValueError("Sample times must be finite and non-negative.")
        if (
            self._previous_elapsed is not None
            and sample.elapsed_seconds <= self._previous_elapsed
        ):
            raise ValueError("Sample times must be strictly increasing.")

        decision = decide_gate_action(
            distance_m=sample.distance_m,
            speed_kmh=sample.speed_kmh,
            config=self.config,
            sensors_available=sample.sensors_available,
        )

        if self._close_requested_at is None and decision.close_gate:
            self._close_requested_at = sample.elapsed_seconds
            self._closure_started_in_time = (
                None
                if decision.eta_seconds is None
                else _compare_eta_to_threshold(
                    decision.eta_seconds,
                    self.config.gate_closing_seconds + self.config.safety_margin_seconds,
                )
                >= 0
            )

        if self._close_requested_at is None:
            gate_state: GateState = "open"
        elif (
            sample.elapsed_seconds - self._close_requested_at
            >= self.config.gate_closing_seconds
        ):
            gate_state = "closed"
        else:
            gate_state = "closing"

        snapshot = TwinSnapshot(
            elapsed_seconds=sample.elapsed_seconds,
            distance_m=sample.distance_m,
            speed_kmh=sample.speed_kmh,
            eta_seconds=decision.eta_seconds,
            controller_mode=decision.mode,
            close_commanded=self._close_requested_at is not None,
            gate_state=gate_state,
            closure_started_in_time=self._closure_started_in_time,
            reason=decision.reason,
        )
        self._previous_elapsed = sample.elapsed_seconds
        return snapshot


def replay_sensor_samples(
    samples: Iterable[TrainSensorSample],
    config: CrossingConfig = CrossingConfig(),
) -> tuple[TwinSnapshot, ...]:
    """Replay timestamped readings; gate closure remains latched once requested."""
    twin = CrossingDigitalTwin(config)
    snapshots = tuple(twin.update(sample) for sample in samples)
    if not snapshots:
        raise ValueError("Provide at least one sensor sample to replay.")
    return snapshots
