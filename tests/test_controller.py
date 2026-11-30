import unittest

from railway_digital_twin.controller import CrossingConfig, decide_gate_action


class DecideGateActionTests(unittest.TestCase):
    def test_dynamic_decision_adapts_to_train_speed(self) -> None:
        slow_train = decide_gate_action(500, 30)
        fast_train = decide_gate_action(500, 130)

        self.assertFalse(slow_train.close_gate)
        self.assertTrue(fast_train.close_gate)
        self.assertEqual(slow_train.mode, "dynamic")
        self.assertEqual(fast_train.mode, "dynamic")

    def test_closes_at_exact_safety_threshold(self) -> None:
        config = CrossingConfig(
            gate_closing_seconds=0.5,
            safety_margin_seconds=0.5,
            fixed_trigger_distance_m=0.65,
        )

        decision = decide_gate_action(0.1, 0.36, config)

        self.assertTrue(decision.close_gate)

    def test_missing_sensor_data_uses_fixed_distance_fallback(self) -> None:
        inside_trigger = decide_gate_action(500, None, sensors_available=False)
        outside_trigger = decide_gate_action(700, None, sensors_available=False)

        self.assertTrue(inside_trigger.close_gate)
        self.assertFalse(outside_trigger.close_gate)
        self.assertEqual(inside_trigger.mode, "fixed-fallback")
        self.assertIsNone(inside_trigger.eta_seconds)

    def test_missing_speed_uses_fallback_even_if_network_is_available(self) -> None:
        decision = decide_gate_action(500, 0)

        self.assertTrue(decision.close_gate)
        self.assertEqual(decision.mode, "fixed-fallback")

    def test_rejects_invalid_distance(self) -> None:
        with self.assertRaises(ValueError):
            decide_gate_action(-1, 80)

    def test_rejects_invalid_configuration(self) -> None:
        with self.assertRaises(ValueError):
            CrossingConfig(fixed_trigger_distance_m=0)

    def test_non_finite_speed_uses_fixed_distance_fallback(self) -> None:
        decision = decide_gate_action(500, float("nan"))

        self.assertTrue(decision.close_gate)
        self.assertEqual(decision.mode, "fixed-fallback")


if __name__ == "__main__":
    unittest.main()
