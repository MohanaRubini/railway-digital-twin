import unittest

from railway_digital_twin.controller import CrossingConfig
from railway_digital_twin.twin import TrainSensorSample, replay_sensor_samples


class ReplaySensorSamplesTests(unittest.TestCase):
    def test_speed_change_updates_eta_and_triggers_closure(self) -> None:
        snapshots = replay_sensor_samples(
            (
                TrainSensorSample(0, 500, 30),
                TrainSensorSample(1, 491.67, 130),
            )
        )

        self.assertEqual(snapshots[0].gate_state, "open")
        self.assertEqual(snapshots[0].controller_mode, "dynamic")
        self.assertEqual(snapshots[1].gate_state, "closing")
        self.assertTrue(snapshots[1].close_commanded)
        self.assertFalse(snapshots[1].closure_started_in_time)

    def test_gate_finishes_closing_and_stays_closed(self) -> None:
        samples = (
            TrainSensorSample(0, 500, 130),
            TrainSensorSample(12, 66.67, 130),
            TrainSensorSample(13, 30.56, 130),
        )

        snapshots = replay_sensor_samples(samples)

        self.assertEqual(snapshots[0].gate_state, "closing")
        self.assertEqual(snapshots[1].gate_state, "closed")
        self.assertEqual(snapshots[2].gate_state, "closed")

    def test_sensor_loss_uses_independent_fixed_trigger(self) -> None:
        snapshots = replay_sensor_samples(
            (
                TrainSensorSample(0, 700, None, sensors_available=False),
                TrainSensorSample(1, 650, None, sensors_available=False),
            )
        )

        self.assertEqual(snapshots[0].gate_state, "open")
        self.assertEqual(snapshots[1].controller_mode, "fixed-fallback")
        self.assertEqual(snapshots[1].gate_state, "closing")
        self.assertIsNone(snapshots[1].closure_started_in_time)

    def test_dynamic_close_records_when_margin_is_met(self) -> None:
        snapshot = replay_sensor_samples(
            (TrainSensorSample(0, 0.1, 0.36),),
            CrossingConfig(
                gate_closing_seconds=0.5,
                safety_margin_seconds=0.5,
                fixed_trigger_distance_m=0.65,
            ),
        )[0]

        self.assertTrue(snapshot.close_commanded)
        self.assertTrue(snapshot.closure_started_in_time)

    def test_rejects_empty_or_out_of_order_samples(self) -> None:
        with self.assertRaises(ValueError):
            replay_sensor_samples(())
        with self.assertRaises(ValueError):
            replay_sensor_samples(
                (
                    TrainSensorSample(2, 500, 50),
                    TrainSensorSample(1, 400, 50),
                )
            )

    def test_rejects_non_finite_sample_time(self) -> None:
        with self.assertRaises(ValueError):
            replay_sensor_samples((TrainSensorSample(float("nan"), 500, 50),))

    def test_zero_gate_close_time_closes_immediately(self) -> None:
        config = CrossingConfig(gate_closing_seconds=0, safety_margin_seconds=20)

        snapshot = replay_sensor_samples(
            (TrainSensorSample(0, 500, 130),),
            config,
        )[0]

        self.assertEqual(snapshot.gate_state, "closed")


if __name__ == "__main__":
    unittest.main()
