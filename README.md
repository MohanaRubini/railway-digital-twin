# IoT-Driven Railway Level-Crossing Digital Twin

This repository starts with a Python simulation of speed-aware gate timing for
a railway level crossing. It estimates train arrival time (ETA) from the train's
distance and speed, then requests gate closure only when ETA is within the
configured gate-closing time plus a safety margin.

If speed data is missing or sensors/network are unavailable, the controller
uses a fixed-distance trigger as a fail-safe. The software and ESP32 example
are for a low-voltage tabletop model only; they are not railway signaling
equipment and must not control a real crossing.

## Run the simulation

Requires Python 3.10 or later. No third-party packages are needed.

```powershell
python -m railway_digital_twin.simulation
```

The simulation compares estimated pre-arrival gate-closed waiting time for
fixed-trigger and ETA-based timing at speeds from 30 to 130 km/h, checks whether
the fixed trigger meets the configured safety margin at each speed, and
demonstrates the sensor-loss fallback.

The time-step model can also replay timestamped sensor readings. It updates ETA
from each reading, switches to the fixed-distance trigger when primary speed
telemetry is unavailable, and tracks the gate through open, closing, and closed
states.
Each snapshot also records whether the sampled ETA met the configured closing
time plus safety margin when the close command was first issued; missing ETA
reports this as unknown rather than assuming it was safe.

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

The speed comparison assumes constant train speed and measures only the time
the gate is fully closed while waiting for the train to arrive. It does not
model train length, track occupancy, gate opening, sensor error, or real
interlocking. Sensor-loss fallback assumes an independent fixed-distance
detector remains available. The replay uses supplied readings and does not
simulate physical sensors or train movement. These are initial simulation
values, not validated railway operating settings.

## Local MQTT tabletop prototype

The Python service receives ESP32 telemetry, runs the digital twin, publishes
close commands, gate state, alerts, and a controller heartbeat. The ESP32 has a
separate fixed-trigger sensor and can close the model gate locally if the
controller heartbeat, network, or speed sensing is unavailable. It never
receives an automatic open command.

Install the Python dependency and start a local Mosquitto broker. Then run the
service from the repository root, calibrating the values to your model:

```powershell
python -m pip install -r requirements.txt
python -m railway_digital_twin.mqtt_service --broker 127.0.0.1 --crossing-id scale-1 --gate-closing-seconds 0.5 --safety-margin-seconds 0.5 --fixed-trigger-distance-m 0.65
```

If Mosquitto requires credentials, set `MQTT_USERNAME` and `MQTT_PASSWORD` in
the local environment before starting the service. Keep the broker on your
local network; do not expose it to the internet.

Message topics use `railway/<crossing-id>/`:

- `telemetry`: sensor measurements and gate limit-switch feedback
- `command`: idempotent gate-close commands
- `twin`: current simulated crossing state
- `alert`: missed safety-margin or gate-feedback alerts
- `heartbeat`: controller liveness for the ESP32 fallback

See [hardware/README.md](./hardware/README.md) for the tabletop parts list,
pin map, firmware setup, calibration notes, and safety limitations. Firmware
Wi-Fi credentials belong in the ignored `hardware/esp32/secrets.h`, never in
the committed example file.

This MQTT path is a single-model demonstration, not production railway
software. Calibrate servo closing time and track distances on the model, and
restart the Python service after manually resetting the gate for another run.

### Run the MQTT software without hardware

Install Mosquitto and ensure its broker is running. On Windows, check with
`Get-Service mosquitto`; if it is stopped, start it from an elevated PowerShell
with `Start-Service mosquitto`. In two more terminals from the repository root,
start the service and then a simulated sensor/device. Keep the crossing ID and
timing options consistent:

```powershell
python -m railway_digital_twin.mqtt_service --broker 127.0.0.1 --crossing-id scale-1 --gate-closing-seconds 0.5 --safety-margin-seconds 0.5 --fixed-trigger-distance-m 0.65
python -m railway_digital_twin.mqtt_simulator --broker 127.0.0.1 --crossing-id scale-1 --scenario dynamic --gate-closing-seconds 0.5 --fixed-trigger-distance-m 0.65
```

The simulator publishes a train approach and emulates gate limit-switch
feedback after receiving a close command. To test sensor-loss fallback, restart
the service, then run the simulator with `--scenario fallback`. This validates
the MQTT software flow only; it does not test the ESP32, sensors, servo, or
electrical wiring.

### Browser dashboard

With the broker and MQTT service running, start the local dashboard in another
terminal:

```powershell
python -m railway_digital_twin.dashboard --broker 127.0.0.1 --crossing-id scale-1
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). Use the view selector to
switch between the User status view and the Admin monitoring view. Admin
includes broker/controller/sensor health and recent alerts; both views are
read-only. The selector is only a local demo role switch, not authentication or
access control. The dashboard binds to `127.0.0.1` by default and is for the
tabletop prototype only.