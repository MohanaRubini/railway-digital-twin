import unittest

from railway_digital_twin.comparison import compare_speed_scenarios
from railway_digital_twin.controller import CrossingConfig


class CompareSpeedScenariosTests(unittest.TestCase):
    def test_dynamic_timing_reduces_slow_train_wait(self) -> None:
        scenario = compare_speed_scenarios((30,))[0]

        self.assertAlmostEqual(scenario.fixed_wait_seconds, 66)
        self.assertAlmostEqual(scenario.dynamic_wait_seconds, 5)
        self.assertAlmostEqual(scenario.reduction_percent, 92.4242, places=3)
        self.assertTrue(scenario.fixed_trigger_meets_margin)

    def test_checks_fixed_trigger_safety_margin_at_each_speed(self) -> None:
        scenarios = compare_speed_scenarios((130, 140))

        self.assertTrue(scenarios[0].fixed_trigger_meets_margin)
        self.assertFalse(scenarios[1].fixed_trigger_meets_margin)

    def test_no_percentage_when_fixed_wait_is_zero(self) -> None:
        config = CrossingConfig(
            gate_closing_seconds=12,
            safety_margin_seconds=5,
            fixed_trigger_distance_m=100,
        )

        scenario = compare_speed_scenarios((130,), config)[0]

        self.assertEqual(scenario.fixed_wait_seconds, 0)
        self.assertIsNone(scenario.reduction_percent)
        self.assertFalse(scenario.fixed_trigger_meets_margin)

    def test_rejects_empty_or_invalid_speed_sweeps(self) -> None:
        with self.assertRaises(ValueError):
            compare_speed_scenarios(())
        with self.assertRaises(ValueError):
            compare_speed_scenarios((30, 0))
        with self.assertRaises(ValueError):
            compare_speed_scenarios((float("inf"),))


if __name__ == "__main__":
    unittest.main()
