"""MQTT topic and JSON message validation for the tabletop prototype."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CrossingTopics:
    telemetry: str
    command: str
    twin_state: str
    alert: str
    heartbeat: str
    availability: str


@dataclass(frozen=True)
class TelemetryMessage:
    device_id: str
    uptime_ms: int
    distance_m: float
    speed_kmh: float | None
    sensors_available: bool
    fixed_trigger_active: bool
    gate_open_limit: bool
    gate_closed_limit: bool


def crossing_topics(crossing_id: str) -> CrossingTopics:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", crossing_id):
        raise ValueError("Crossing ID must contain 1-32 letters, digits, '_' or '-'.")

    root = f"railway/{crossing_id}"
    return CrossingTopics(
        telemetry=f"{root}/telemetry",
        command=f"{root}/command",
        twin_state=f"{root}/twin",
        alert=f"{root}/alert",
        heartbeat=f"{root}/heartbeat",
        availability=f"{root}/availability",
    )


def parse_telemetry(payload: bytes | str) -> TelemetryMessage:
    try:
        message = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as error:
        raise ValueError("Telemetry must be valid UTF-8 JSON.") from error

    if not isinstance(message, dict):
        raise ValueError("Telemetry JSON must be an object.")
    if type(message.get("schema_version")) is not int or message["schema_version"] != 1:
        raise ValueError("Unsupported telemetry schema version.")

    device_id = message.get("device_id")
    if not isinstance(device_id, str) or not device_id.strip():
        raise ValueError("Telemetry device_id must be a non-empty string.")

    uptime_ms = message.get("uptime_ms")
    if type(uptime_ms) is not int or uptime_ms < 0:
        raise ValueError("Telemetry uptime_ms must be a non-negative integer.")

    distance_m = _finite_number(message.get("distance_m"), "distance_m")
    if distance_m < 0:
        raise ValueError("Telemetry distance_m cannot be negative.")

    speed_kmh = message.get("speed_kmh")
    if speed_kmh is not None:
        speed_kmh = _finite_number(speed_kmh, "speed_kmh")
        if speed_kmh <= 0:
            raise ValueError("Telemetry speed_kmh must be greater than zero or null.")

    sensors_available = _boolean(message.get("sensors_available"), "sensors_available")
    fixed_trigger_active = _boolean(
        message.get("fixed_trigger_active"), "fixed_trigger_active"
    )
    gate_open_limit = _boolean(message.get("gate_open_limit"), "gate_open_limit")
    gate_closed_limit = _boolean(message.get("gate_closed_limit"), "gate_closed_limit")
    if gate_open_limit and gate_closed_limit:
        raise ValueError("Gate open and closed limit switches cannot both be active.")

    return TelemetryMessage(
        device_id=device_id,
        uptime_ms=uptime_ms,
        distance_m=distance_m,
        speed_kmh=speed_kmh,
        sensors_available=sensors_available,
        fixed_trigger_active=fixed_trigger_active,
        gate_open_limit=gate_open_limit,
        gate_closed_limit=gate_closed_limit,
    )


def _finite_number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Telemetry {field} must be a finite number.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"Telemetry {field} must be a finite number.")
    return number


def _boolean(value: object, field: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"Telemetry {field} must be a boolean.")
    return value
