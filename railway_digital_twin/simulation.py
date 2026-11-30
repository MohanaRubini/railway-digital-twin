"""Compare fixed-trigger and ETA-based timing across train speeds."""

from __future__ import annotations

from .comparison import compare_speed_scenarios
from .controller import CrossingConfig, decide_gate_action
from .twin import TrainSensorSample, replay_sensor_samples


def main() -> None:
    config = CrossingConfig()
    speeds_kmh = (30, 45, 80, 110, 130)
    scenarios = compare_speed_scenarios(speeds_kmh, config)

    print("Pre-arrival gate-closed waiting time (seconds)")
    print(f"Fixed trigger: {config.fixed_trigger_distance_m:.0f} m")
    print(
        "Speed | Fixed wait | Dynamic wait | Reduction | "
        "Fixed trigger safety margin"
    )
    print("------|------------|--------------|-----------|--------------------------")
    for scenario in scenarios:
        reduction = (
            f"{scenario.reduction_percent:>8.1f}%"
            if scenario.reduction_percent is not None
            else "      n/a"
        )
        margin_status = "met" if scenario.fixed_trigger_meets_margin else "MISSED"
        print(
            f"{scenario.speed_kmh:>5.0f} | "
            f"{scenario.fixed_wait_seconds:>10.1f} | "
            f"{scenario.dynamic_wait_seconds:>12.1f} | "
            f"{reduction} | {margin_status}"
        )

    distance_m = 500.0
    fallback = decide_gate_action(
        distance_m,
        speed_kmh=None,
        config=config,
        sensors_available=False,
    )
    action = "CLOSE" if fallback.close_gate else "KEEP OPEN"
    print(f"\nSensor/network loss: {fallback.mode} -> {action}")

    replay = replay_sensor_samples(
        (
            TrainSensorSample(0, 500, 30),
            TrainSensorSample(1, 491.67, 130),
            TrainSensorSample(13, 58.33, 130),
        ),
        config,
    )
    print("\nSynthetic abrupt speed-up replay")
    print("Time | Distance | Speed | Gate state | Margin at close request")
    print("-----|----------|-------|------------|------------------------")
    for snapshot in replay:
        margin = (
            "met"
            if snapshot.closure_started_in_time is True
            else "MISSED"
            if snapshot.closure_started_in_time is False
            else "unknown"
        )
        print(
            f"{snapshot.elapsed_seconds:>4.0f}s | "
            f"{snapshot.distance_m:>8.1f}m | "
            f"{snapshot.speed_kmh:>5.0f} | "
            f"{snapshot.gate_state:>10} | {margin}"
        )


if __name__ == "__main__":
    main()
