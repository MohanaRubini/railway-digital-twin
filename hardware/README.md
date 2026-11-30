# Tabletop ESP32 prototype

This guide is for a low-voltage tabletop model only. Do not connect this
prototype to railway infrastructure, real barriers, signaling, or interlocking.
It is a classroom demonstration, not safety-rated equipment.

## Parts

- ESP32 DevKit board
- Two digital IR break-beam sensors for speed measurement
- One independent digital IR break-beam sensor for the fixed-distance fallback
- Small SG90-class servo and a lightweight model barrier
- Two microswitches for model gate-open and gate-closed feedback
- Momentary pushbutton to manually reset the model gate after confirming the
  model track is clear
- Regulated 5 V, 2 A supply for the servo, breadboard, jumper wires, and model
  track/train
- A computer on the same local network to run Mosquitto and the Python service

## Wiring (classic ESP32 DevKit)

| Signal | ESP32 GPIO | Notes |
| --- | ---: | --- |
| Upstream speed beam | 25 | Active-low output |
| Downstream speed beam | 26 | Active-low output |
| Fixed fallback beam | 27 | Independent sensor at the fallback point |
| Servo signal | 18 | Servo powered by the separate 5 V supply |
| Gate-open limit switch | 32 | Switch between GPIO and GND |
| Gate-closed limit switch | 33 | Switch between GPIO and GND |
| Manual model reset | 23 | Button between GPIO and GND; hold to reset |

Use the ESP32's 3.3 V logic only. Never connect a 5 V sensor output to an ESP32
GPIO. Power the servo from the regulated 5 V supply, not the ESP32 3.3 V pin;
connect the servo supply ground and ESP32 ground together. Check the sensor
module's output type and voltage before connecting it.

## Track measurements

The firmware example starts with these tabletop measurements:

- Speed-beam spacing: `0.30 m`
- Downstream speed beam to crossing: `0.90 m`
- Independent fallback beam to crossing: `0.65 m`

Measure your own model and update the constants in `esp32/src/main.cpp`
and the matching Python `--fixed-trigger-distance-m` setting. The two speed
beams estimate speed; the downstream beam position anchors the distance
estimate. The separate fallback beam can close the model gate if the MQTT
controller heartbeat or primary speed data is missing.

## Install and configure

1. Install PlatformIO Core or the PlatformIO VS Code extension.
2. Copy `esp32/secrets.example.h` to `esp32/secrets.h`. Set your local Wi-Fi
   SSID/password and the local broker's IP address. Do not commit `secrets.h`.
3. From `hardware/esp32`, build and upload with:

   ```powershell
   python -m platformio run
   python -m platformio run --target upload
   ```

   PlatformIO installs the pinned ESP32 libraries listed in `platformio.ini`.
4. Install Mosquitto on the computer running the software and keep it on your
   local network. On Windows, check its service with `Get-Service mosquitto`;
   if it is stopped, run `Start-Service mosquitto` from an elevated PowerShell.
   Otherwise, start `mosquitto -v` in a separate terminal. Do not expose port
   1883 to the internet.
5. From the repository root, install Python dependencies and run:

   ```powershell
   python -m pip install -r requirements.txt
   python -m railway_digital_twin.mqtt_service --broker 127.0.0.1 --crossing-id scale-1 --gate-closing-seconds 0.5 --safety-margin-seconds 0.5 --fixed-trigger-distance-m 0.65
   ```

   If Mosquitto runs on another computer, replace `127.0.0.1` with that
   computer's local IP. Set the same crossing ID in the ESP32 sketch.

6. With the model train off the track, power the ESP32 and servo supply. Place
   the model train on the approach and observe the service logs and gate limit
   switches. The controller sends a close command; it never sends an automatic
   open command. Hold the model reset button only after the model track is
   clear.

   For a scale-model servo, measure its actual travel time and use calibrated
   settings, for example `--gate-closing-seconds 0.5
   --safety-margin-seconds 0.5`. The example values are not universal.

## Prototype behavior and limitations

- The Python digital twin computes ETA and sends an MQTT close command.
- Close commands are retained so a temporarily disconnected ESP32 receives the
  command after reconnecting; a manual model reset clears the retained command.
- The ESP32 drives the model servo and publishes sensor and limit-switch state.
- The ESP32 locally closes at the independent fallback beam if its controller
  heartbeat is stale, MQTT is disconnected, or speed sensing is unavailable.
- A manual reset reopens the model gate after the train is removed.
- This single-train demonstration does not implement certified signaling,
  interlocking, collision detection, multiple-train handling, watchdog
  certification, or safety-rated hardware. Do not adapt it for real railway
  operation.
