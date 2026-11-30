"""Run a small speed-sweep simulation from the command line."""

from __future__ import annotations

from .controller import CrossingConfig, decide_gate_action


def main() -> None:
    config = CrossingConfig()
    distance_m = 500.0

    print(f"Train distance: {distance_m:.0f} m")
    print("Speed (km/h) | ETA (s) | Gate action")
    print("-------------|---------|------------")
    for speed_kmh in (30, 45, 80, 110, 130):
        decision = decide_gate_action(distance_m, speed_kmh, config)
        action = "CLOSE" if decision.close_gate else "KEEP OPEN"
        print(f"{speed_kmh:>12} | {decision.eta_seconds:>7.1f} | {action}")

    fallback = decide_gate_action(
        distance_m,
        speed_kmh=None,
        config=config,
        sensors_available=False,
    )
    action = "CLOSE" if fallback.close_gate else "KEEP OPEN"
    print(f"\nSensor/network loss: {fallback.mode} -> {action}")


if __name__ == "__main__":
    main()
