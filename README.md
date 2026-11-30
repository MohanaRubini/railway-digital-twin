# IoT-Driven Railway Level-Crossing Digital Twin

This repository starts with a Python simulation of speed-aware gate timing for
a railway level crossing. It estimates train arrival time (ETA) from the train's
distance and speed, then requests gate closure only when ETA is within the
configured gate-closing time plus a safety margin.

If speed data is missing or sensors/network are unavailable, the controller
uses a fixed-distance trigger as a fail-safe. The current version is a software
simulation only; it is not railway signaling equipment and must not control a
real crossing.

## Run the simulation

Requires Python 3.10 or later. No third-party packages are needed.

```powershell
python -m railway_digital_twin.simulation
```

The simulation compares ETA-based decisions for train speeds from 30 to
130 km/h at a fixed distance, then demonstrates the fixed-trigger fallback.

## Run tests

```powershell
python -m unittest discover -s tests -v
```

## Current model

- Gate closing time: 12 seconds
- Safety margin: 5 seconds
- Fixed fallback trigger: 650 metres
- Dynamic close condition: `ETA <= gate closing time + safety margin`
- Fallback close condition: `distance <= fixed trigger distance`

These are initial simulation values, not validated railway operating settings.