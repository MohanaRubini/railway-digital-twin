"""Local MQTT bridge between ESP32 telemetry and the digital-twin controller."""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from dataclasses import asdict

from .controller import CrossingConfig
from .protocol import crossing_topics, parse_telemetry
from .twin import CrossingDigitalTwin, TrainSensorSample

LOGGER = logging.getLogger("railway_digital_twin.mqtt_service")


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
    parser.add_argument("--gate-closing-seconds", type=float, default=12.0)
    parser.add_argument("--safety-margin-seconds", type=float, default=5.0)
    parser.add_argument("--fixed-trigger-distance-m", type=float, default=0.65)
    args = parser.parse_args()

    topics = crossing_topics(args.crossing_id)
    config = CrossingConfig(
        gate_closing_seconds=args.gate_closing_seconds,
        safety_margin_seconds=args.safety_margin_seconds,
        fixed_trigger_distance_m=args.fixed_trigger_distance_m,
    )
    twin = CrossingDigitalTwin(config)
    close_command_sent = False
    margin_alert_sent = False
    feedback_alert_sent = False
    close_command_id = 0

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"railway-twin-{args.crossing_id}",
    )
    username = os.environ.get("MQTT_USERNAME")
    if username:
        client.username_pw_set(username, os.environ.get("MQTT_PASSWORD"))
    client.will_set(topics.availability, payload="offline", qos=1, retain=True)

    def publish_json(
        topic: str,
        data: dict[str, object],
        qos: int = 1,
        retain: bool = False,
    ) -> bool:
        result = client.publish(
            topic,
            json.dumps(data, separators=(",", ":"), allow_nan=False),
            qos=qos,
            retain=retain,
        )
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            LOGGER.error("MQTT publish failed for %s (code %s)", topic, result.rc)
            return False
        return True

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
        mqtt_client.subscribe(topics.telemetry, qos=1)
        mqtt_client.publish(topics.availability, "online", qos=1, retain=True)
        LOGGER.info("Connected to local broker; listening on %s", topics.telemetry)

    def on_disconnect(
        mqtt_client: mqtt.Client,
        userdata: object,
        disconnect_flags: object,
        reason_code: object,
        properties: object,
    ) -> None:
        if reason_code != 0:
            LOGGER.warning("Disconnected from broker: %s", reason_code)

    def on_message(
        mqtt_client: mqtt.Client,
        userdata: object,
        message: mqtt.MQTTMessage,
    ) -> None:
        nonlocal close_command_sent, margin_alert_sent
        nonlocal feedback_alert_sent, close_command_id

        if message.topic != topics.telemetry:
            return
        try:
            telemetry = parse_telemetry(message.payload)
            snapshot = twin.update(
                TrainSensorSample(
                    elapsed_seconds=time.monotonic(),
                    distance_m=telemetry.distance_m,
                    speed_kmh=telemetry.speed_kmh,
                    sensors_available=telemetry.sensors_available,
                )
            )
        except ValueError as error:
            LOGGER.error("Rejected telemetry: %s", error)
            return

        state = asdict(snapshot)
        state.update(
            {
                "device_id": telemetry.device_id,
                "uptime_ms": telemetry.uptime_ms,
                "fixed_trigger_active": telemetry.fixed_trigger_active,
                "gate_open_limit": telemetry.gate_open_limit,
                "gate_closed_limit": telemetry.gate_closed_limit,
            }
        )
        publish_json(topics.twin_state, state)
        LOGGER.info(
            "ETA=%s mode=%s gate=%s",
            (
                f"{snapshot.eta_seconds:.1f}s"
                if snapshot.eta_seconds is not None
                else "unavailable"
            ),
            snapshot.controller_mode,
            snapshot.gate_state,
        )

        if snapshot.close_commanded and not close_command_sent:
            close_command_id += 1
            close_command_sent = publish_json(
                topics.command,
                {
                    "schema_version": 1,
                    "command_id": close_command_id,
                    "command": "close",
                    "reason": snapshot.reason,
                },
                retain=True,
            )

        if snapshot.closure_started_in_time is False and not margin_alert_sent:
            publish_json(
                topics.alert,
                {
                    "schema_version": 1,
                    "event": "safety_margin_missed",
                    "device_id": telemetry.device_id,
                    "distance_m": telemetry.distance_m,
                    "speed_kmh": telemetry.speed_kmh,
                    "message": (
                        "Sampled ETA was below closing time plus safety margin "
                        "when closure was requested."
                    ),
                },
            )
            margin_alert_sent = True

        if (
            snapshot.gate_state == "closed"
            and not telemetry.gate_closed_limit
            and not feedback_alert_sent
        ):
            publish_json(
                topics.alert,
                {
                    "schema_version": 1,
                    "event": "gate_feedback_mismatch",
                    "device_id": telemetry.device_id,
                    "message": "Twin expects a closed gate but closed-limit feedback is inactive.",
                },
            )
            feedback_alert_sent = True

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message

    client.connect(args.broker, args.port, keepalive=30)
    client.loop_start()
    try:
        while True:
            if client.is_connected():
                publish_json(
                    topics.heartbeat,
                    {
                        "schema_version": 1,
                        "type": "controller_heartbeat",
                        "crossing_id": args.crossing_id,
                    },
                    qos=0,
                )
            time.sleep(1)
    except KeyboardInterrupt:
        LOGGER.info("Stopping digital-twin MQTT service.")
    finally:
        if client.is_connected():
            client.publish(topics.availability, "offline", qos=1, retain=True)
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    main()
