import json
import unittest

from railway_digital_twin.protocol import crossing_topics, parse_telemetry


def valid_telemetry() -> dict[str, object]:
    return {
        "schema_version": 1,
        "device_id": "esp32-scale-1",
        "uptime_ms": 1234,
        "distance_m": 0.8,
        "speed_kmh": 0.3,
        "sensors_available": True,
        "fixed_trigger_active": False,
        "gate_open_limit": True,
        "gate_closed_limit": False,
    }


class ProtocolTests(unittest.TestCase):
    def test_builds_topics_for_a_valid_crossing_id(self) -> None:
        topics = crossing_topics("scale-1")

        self.assertEqual(topics.telemetry, "railway/scale-1/telemetry")
        self.assertEqual(topics.command, "railway/scale-1/command")
        self.assertEqual(topics.alert, "railway/scale-1/alert")
        self.assertEqual(topics.heartbeat, "railway/scale-1/heartbeat")

    def test_rejects_topic_wildcards_in_crossing_id(self) -> None:
        with self.assertRaises(ValueError):
            crossing_topics("scale/+")

    def test_parses_valid_telemetry(self) -> None:
        telemetry = parse_telemetry(json.dumps(valid_telemetry()))

        self.assertEqual(telemetry.device_id, "esp32-scale-1")
        self.assertEqual(telemetry.distance_m, 0.8)
        self.assertEqual(telemetry.speed_kmh, 0.3)
        self.assertTrue(telemetry.sensors_available)

    def test_allows_unavailable_speed_for_fallback(self) -> None:
        payload = valid_telemetry()
        payload["speed_kmh"] = None
        payload["sensors_available"] = False

        telemetry = parse_telemetry(json.dumps(payload))

        self.assertIsNone(telemetry.speed_kmh)
        self.assertFalse(telemetry.sensors_available)

    def test_rejects_invalid_values_and_switch_conflicts(self) -> None:
        payload = valid_telemetry()
        payload["distance_m"] = -1
        with self.assertRaises(ValueError):
            parse_telemetry(json.dumps(payload))

        payload = valid_telemetry()
        payload["gate_closed_limit"] = True
        with self.assertRaises(ValueError):
            parse_telemetry(json.dumps(payload))

    def test_rejects_malformed_or_unsupported_messages(self) -> None:
        with self.assertRaises(ValueError):
            parse_telemetry(b"\xff")
        payload = valid_telemetry()
        payload["schema_version"] = 2
        with self.assertRaises(ValueError):
            parse_telemetry(json.dumps(payload))


if __name__ == "__main__":
    unittest.main()
