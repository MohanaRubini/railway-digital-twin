"""Simulation components for the railway level-crossing digital twin."""

from .comparison import SpeedScenario, compare_speed_scenarios
from .controller import CrossingConfig, GateDecision, decide_gate_action
from .protocol import CrossingTopics, TelemetryMessage, crossing_topics, parse_telemetry
from .twin import (
    CrossingDigitalTwin,
    TrainSensorSample,
    TwinSnapshot,
    replay_sensor_samples,
)

__all__ = [
    "CrossingConfig",
    "CrossingDigitalTwin",
    "CrossingTopics",
    "GateDecision",
    "SpeedScenario",
    "TrainSensorSample",
    "TwinSnapshot",
    "TelemetryMessage",
    "compare_speed_scenarios",
    "crossing_topics",
    "decide_gate_action",
    "parse_telemetry",
    "replay_sensor_samples",
]
