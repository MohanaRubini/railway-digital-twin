import unittest
from unittest.mock import patch

from railway_digital_twin.dashboard import DashboardState


class DashboardStateTests(unittest.TestCase):
    def test_waiting_state_before_mqtt_messages(self) -> None:
        snapshot = DashboardState("scale-1").snapshot(broker_connected=False)

        self.assertEqual(snapshot["crossing_id"], "scale-1")
        self.assertFalse(snapshot["broker_connected"])
        self.assertEqual(snapshot["controller_status"], "unknown")
        self.assertEqual(snapshot["sensor_status"], "waiting")
        self.assertIsNone(snapshot["twin"])

    def test_reports_fresh_and_stale_mqtt_state(self) -> None:
        state = DashboardState("scale-1")
        with patch("railway_digital_twin.dashboard.time.monotonic", return_value=10.0):
            state.update_availability("online")
            state.update_heartbeat()
            state.update_twin({"speed_kmh": 0.36})

        with patch("railway_digital_twin.dashboard.time.monotonic", return_value=11.0):
            fresh = state.snapshot(broker_connected=True)

        self.assertEqual(fresh["controller_status"], "online")
        self.assertEqual(fresh["sensor_status"], "available")

        with patch("railway_digital_twin.dashboard.time.monotonic", return_value=16.0):
            stale = state.snapshot(broker_connected=True)

        self.assertEqual(stale["controller_status"], "stale")
        self.assertEqual(stale["sensor_status"], "stale")

    def test_marks_unavailable_speed_as_degraded(self) -> None:
        state = DashboardState("scale-1")
        state.update_twin({"speed_kmh": None})

        snapshot = state.snapshot(broker_connected=True)

        self.assertEqual(snapshot["sensor_status"], "degraded")


if __name__ == "__main__":
    unittest.main()
