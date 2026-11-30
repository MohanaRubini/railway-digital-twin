"""Publish simulated tabletop sensor readings to the local MQTT service."""

from __future__ import annotations

import argparse
import json
import logging
import math
import threading
import time

from .protocol import crossing_topics

LOGGER = logging.getLogger("railway_digital_twin.mqtt_simulator")


def _positive_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Value must be a positive number.") from error
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("Value must be a positive number.")
    return number


def main() -> None:
    try:
        from paho.mqtt import client as mqtt
    except ImportError as error:
        raise SystemExit(
            "MQTT dependency missing. Install it with: python -m pip install -r requirements.txt"
        ) from error

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--broker", default="127.0.0.1", help="Local MQTT broker host")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--crossing-id", default="scale-1")
    parser.add_argument(
        "--scenario",
        choices=("dynamic", "fallback"),
        default="dynamic",
        help="Simulate valid speed sensing or sensor loss at the fixed trigger",
    )
    parser.add_argument(
        "--gate-closing-seconds",
        type=_positive_float,
        default=0.5,
        help="Match the value passed to mqtt_service",
    )
    parser.add_argument(
        "--interval-seconds",
        type=_positive_float,
        default=0.25,
        help="Time between simulated sensor readings",
    )
    parser.add_argument("--fixed-trigger-distance-m", type=_positive_float, default=0.65)
    args = parser.parse_args()

    topics = crossing_topics(args.crossing_id)
    connected = threading.Event()
    gate_lock = threading.Lock()
    close_requested_at: float | None = None
    started_at = time.monotonic()

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"railway-model-sim-{args.crossing_id}",
    )

    def on_connect(
        mqtt_client: mqtt.Client,
        userdata: object,
        flags: object,
        reason_code: object,
        properties: object,
    ) -> None:
        if reason_code != 0:
            LOGGER.error("Broker connection rejected: %s", reason_code)
            return
        mqtt_client.publish(topics.command, payload=b"", qos=1, retain=True)
        mqtt_client.subscribe(topics.command, qos=1)
        connected.set()
        LOGGER.info("Connected; listening for simulated gate-close commands.")

    def on_message(
        mqtt_client: mqtt.Client,
        userdata: object,
        message: mqtt.MQTTMessage,
    ) -> None:
        nonlocal close_requested_at

        try:
            command = json.loads(message.payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            LOGGER.error("Ignored invalid command payload: %s", error)
            return
        if not isinstance(command, dict) or command.get("command") != "close":
            return

        with gate_lock:
            if close_requested_at is None:
                close_requested_at = time.monotonic()
                LOGGER.info("Received gate-close command: %s", command.get("reason", ""))

    client.on_connect = on_connect
    client.on_message = on_message

    def gate_limits() -> tuple[bool, bool]:
        with gate_lock:
            requested_at = close_requested_at
        if requested_at is None:
            return True, False
        if time.monotonic() - requested_at >= args.gate_closing_seconds:
            return False, True
        return False, False

    def publish_reading(
        distance_m: float,
        speed_kmh: float | None,
        sensors_available: bool,
        fixed_trigger_active: bool,
    ) -> None:
        gate_open_limit, gate_closed_limit = gate_limits()
        payload = {
            "schema_version": 1,
            "device_id": f"simulator-{args.crossing_id}",
            "uptime_ms": int((time.monotonic() - started_at) * 1000),
            "distance_m": distance_m,
            "speed_kmh": speed_kmh,
            "sensors_available": sensors_available,
            "fixed_trigger_active": fixed_trigger_active,
            "gate_open_limit": gate_open_limit,
            "gate_closed_limit": gate_closed_limit,
        }
        result = client.publish(
            topics.telemetry,
            json.dumps(payload, separators=(",", ":"), allow_nan=False),
            qos=1,
        )
        result.wait_for_publish(timeout=5)
        if not result.is_published():
            raise TimeoutError("Timed out publishing simulated telemetry.")
        LOGGER.info(
            "Telemetry: distance=%.3fm speed=%s sensors=%s gate_closed=%s",
            distance_m,
            f"{speed_kmh:.3f}km/h" if speed_kmh is not None else "unavailable",
            "available" if sensors_available else "unavailable",
            gate_closed_limit,
        )

    client.connect(args.broker, args.port, keepalive=30)
    client.loop_start()
    try:
        if not connected.wait(timeout=10):
            raise TimeoutError("Timed out connecting to the MQTT broker.")

        if args.scenario == "dynamic":
            speed_kmh = 0.36
            speed_mps = speed_kmh / 3.6
            start_distance_m = 0.9
            publish_reading(
                start_distance_m,
                speed_kmh,
                sensors_available=True,
                fixed_trigger_active=False,
            )
            step_count = math.ceil(
                start_distance_m / (speed_mps * args.interval_seconds)
            )
            for step in range(1, step_count + 1):
                time.sleep(args.interval_seconds)
                distance_m = max(
                    0.0,
                    round(
                        start_distance_m
                        - step * speed_mps * args.interval_seconds,
                        6,
                    ),
                )
                publish_reading(
                    distance_m,
                    speed_kmh,
                    sensors_available=True,
                    fixed_trigger_active=distance_m <= args.fixed_trigger_distance_m,
                )
        else:
            publish_reading(
                0.9,
                0.36,
                sensors_available=True,
                fixed_trigger_active=False,
            )
            time.sleep(args.interval_seconds)
            publish_reading(
                args.fixed_trigger_distance_m,
                None,
                sensors_available=False,
                fixed_trigger_active=True,
            )
            time.sleep(args.gate_closing_seconds + args.interval_seconds)
            publish_reading(
                max(0.0, args.fixed_trigger_distance_m - 0.05),
                None,
                sensors_available=False,
                fixed_trigger_active=True,
            )
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    main()
