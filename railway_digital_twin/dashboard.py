"""Local web dashboard for the tabletop railway-crossing digital twin."""

from __future__ import annotations

import argparse
import json
import logging
import os
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .protocol import CrossingTopics, crossing_topics

LOGGER = logging.getLogger("railway_digital_twin.dashboard")
STALE_AFTER_SECONDS = 5.0
MAX_ALERTS = 50


class DashboardState:
    """Thread-safe MQTT state shared with the web request handlers."""

    def __init__(self, crossing_id: str) -> None:
        self.crossing_id = crossing_id
        self._lock = threading.Lock()
        self._twin: dict[str, Any] | None = None
        self._telemetry_at: float | None = None
        self._availability = "unknown"
        self._heartbeat_at: float | None = None
        self._alerts: deque[dict[str, Any]] = deque(maxlen=MAX_ALERTS)

    def update_twin(self, message: dict[str, Any]) -> None:
        with self._lock:
            self._twin = dict(message)
            self._telemetry_at = time.monotonic()

    def update_availability(self, status: str) -> None:
        with self._lock:
            self._availability = status

    def update_heartbeat(self) -> None:
        with self._lock:
            self._heartbeat_at = time.monotonic()

    def add_alert(self, message: dict[str, Any]) -> None:
        alert = dict(message)
        alert["received_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock:
            self._alerts.appendleft(alert)

    def snapshot(self, broker_connected: bool) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            twin = dict(self._twin) if self._twin is not None else None
            telemetry_at = self._telemetry_at
            availability = self._availability
            heartbeat_at = self._heartbeat_at
            alerts = [dict(alert) for alert in self._alerts]

        telemetry_age = _age_seconds(telemetry_at, now)
        heartbeat_age = _age_seconds(heartbeat_at, now)
        if telemetry_age is None:
            sensor_status = "waiting"
        elif telemetry_age > STALE_AFTER_SECONDS:
            sensor_status = "stale"
        elif twin is not None and twin.get("speed_kmh") is None:
            sensor_status = "degraded"
        else:
            sensor_status = "available"

        if availability == "offline":
            controller_status = "offline"
        elif availability == "online":
            controller_status = (
                "online"
                if heartbeat_age is not None and heartbeat_age <= STALE_AFTER_SECONDS
                else "stale"
            )
        else:
            controller_status = "unknown"
        return {
            "crossing_id": self.crossing_id,
            "broker_connected": broker_connected,
            "controller_status": controller_status,
            "heartbeat_age_seconds": heartbeat_age,
            "telemetry_age_seconds": telemetry_age,
            "sensor_status": sensor_status,
            "twin": twin,
            "alerts": alerts,
        }


def _age_seconds(timestamp: float | None, now: float) -> float | None:
    if timestamp is None:
        return None
    return round(max(0.0, now - timestamp), 1)


def _message_object(payload: bytes, topic: str) -> dict[str, Any] | None:
    try:
        message = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        LOGGER.error("Ignored invalid JSON on %s: %s", topic, error)
        return None
    if not isinstance(message, dict):
        LOGGER.error("Ignored non-object JSON on %s", topic)
        return None
    return message


def _create_handler(
    state: DashboardState,
    client: Any,
    dashboard_html: bytes,
) -> type[BaseHTTPRequestHandler]:
    class DashboardHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            route = self.path.split("?", 1)[0]
            if route in ("/", "/index.html"):
                self._send_response(
                    200,
                    dashboard_html,
                    "text/html; charset=utf-8",
                )
                return
            if route == "/api/state":
                body = json.dumps(
                    state.snapshot(client.is_connected()),
                    separators=(",", ":"),
                    allow_nan=False,
                ).encode("utf-8")
                self._send_response(200, body, "application/json; charset=utf-8")
                return
            self._send_response(404, b"Not found", "text/plain; charset=utf-8")

        def _send_response(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format_string: str, *args: object) -> None:
            LOGGER.info("HTTP %s - %s", self.address_string(), format_string % args)

    return DashboardHandler


def main() -> None:
    try:
        from paho.mqtt import client as mqtt
    except ImportError as error:
        raise SystemExit(
            "MQTT dependency missing. Install it with: python -m pip install -r requirements.txt"
        ) from error

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--broker", default="127.0.0.1", help="Local MQTT broker host")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    parser.add_argument("--crossing-id", default="scale-1")
    parser.add_argument("--host", default="127.0.0.1", help="Web host; local only by default")
    parser.add_argument("--web-port", type=int, default=8080)
    args = parser.parse_args()

    topics: CrossingTopics = crossing_topics(args.crossing_id)
    state = DashboardState(args.crossing_id)
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"railway-dashboard-{args.crossing_id}",
    )
    username = os.environ.get("MQTT_USERNAME")
    if username:
        client.username_pw_set(username, os.environ.get("MQTT_PASSWORD"))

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
        mqtt_client.subscribe(
            [
                (topics.twin_state, 1),
                (topics.alert, 1),
                (topics.heartbeat, 1),
                (topics.availability, 1),
            ]
        )
        LOGGER.info("Connected to broker; watching crossing %s", args.crossing_id)

    def on_message(
        mqtt_client: mqtt.Client,
        userdata: object,
        message: mqtt.MQTTMessage,
    ) -> None:
        if message.topic == topics.availability:
            try:
                status = message.payload.decode("utf-8")
            except UnicodeDecodeError as error:
                LOGGER.error("Ignored invalid availability message: %s", error)
                return
            if status not in ("online", "offline"):
                LOGGER.error("Ignored unexpected availability status: %s", status)
                return
            state.update_availability(status)
        elif message.topic == topics.heartbeat:
            if _message_object(message.payload, message.topic) is not None:
                state.update_heartbeat()
        elif message.topic == topics.twin_state:
            twin = _message_object(message.payload, message.topic)
            if twin is not None:
                state.update_twin(twin)
        elif message.topic == topics.alert:
            alert = _message_object(message.payload, message.topic)
            if alert is not None:
                state.add_alert(alert)

    client.on_connect = on_connect
    client.on_message = on_message

    dashboard_html = Path(__file__).with_name("dashboard.html").read_bytes()
    handler = _create_handler(state, client, dashboard_html)
    server = ThreadingHTTPServer((args.host, args.web_port), handler)
    try:
        client.connect(args.broker, args.port, keepalive=30)
        client.loop_start()
        LOGGER.info("Dashboard available at http://%s:%d", args.host, args.web_port)
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Stopping dashboard.")
    finally:
        server.server_close()
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    main()
