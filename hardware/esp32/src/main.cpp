// Low-voltage tabletop model firmware only.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>
#include <PubSubClient.h>
#include <WiFi.h>

#include "secrets.h"

namespace {

constexpr int kSpeedBeamOnePin = 25;
constexpr int kSpeedBeamTwoPin = 26;
constexpr int kFallbackBeamPin = 27;
constexpr int kServoPin = 18;
constexpr int kGateOpenLimitPin = 32;
constexpr int kGateClosedLimitPin = 33;
constexpr int kManualResetPin = 23;

constexpr int kGateOpenAngle = 0;
constexpr int kGateClosedAngle = 90;
constexpr float kSpeedBeamSpacingM = 0.30F;
constexpr float kDownstreamBeamToCrossingM = 0.90F;
constexpr float kFallbackBeamToCrossingM = 0.65F;
constexpr unsigned long kTelemetryIntervalMs = 250;
constexpr unsigned long kControllerHeartbeatTimeoutMs = 3000;
constexpr unsigned long kSpeedMeasurementTimeoutMs = 10000;
constexpr unsigned long kManualResetHoldMs = 1500;

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);
Servo gateServo;

char telemetryTopic[80];
char commandTopic[80];
char heartbeatTopic[80];
unsigned long lastMqttAttemptMs = 0;
unsigned long lastTelemetryMs = 0;
unsigned long lastControllerHeartbeatMs = 0;
unsigned long firstBeamMs = 0;
unsigned long downstreamBeamMs = 0;
unsigned long lastValidSpeedMs = 0;
unsigned long resetPressedAtMs = 0;

bool previousSpeedBeamOne = HIGH;
bool previousSpeedBeamTwo = HIGH;
bool previousFallbackBeam = HIGH;
bool speedBeamOneSeen = false;
bool speedMeasurementValid = false;
bool hasControllerHeartbeat = false;
bool gateCloseCommanded = false;
bool resetHoldHandled = false;
float measuredSpeedKmh = 0.0F;

void closeModelGate() {
  if (!gateCloseCommanded) {
    gateServo.write(kGateClosedAngle);
    gateCloseCommanded = true;
    Serial.println("Model gate close commanded");
  }
}

void publishTelemetry(
    float distanceM,
    bool sensorsAvailable,
    bool fixedTriggerActive
) {
  if (!mqttClient.connected()) {
    return;
  }

  JsonDocument document;
  document["schema_version"] = 1;
  document["device_id"] = DEVICE_ID;
  document["uptime_ms"] = millis();
  document["distance_m"] = distanceM;
  if (sensorsAvailable) {
    document["speed_kmh"] = measuredSpeedKmh;
  } else {
    document["speed_kmh"] = nullptr;
  }
  document["sensors_available"] = sensorsAvailable;
  document["fixed_trigger_active"] = fixedTriggerActive;
  document["gate_open_limit"] = digitalRead(kGateOpenLimitPin) == LOW;
  document["gate_closed_limit"] = digitalRead(kGateClosedLimitPin) == LOW;

  char payload[384];
  const size_t length = serializeJson(document, payload, sizeof(payload));
  if (length > 0) {
    mqttClient.publish(telemetryTopic, payload, false);
  }
}

void handleMqttMessage(char* topic, byte* payload, unsigned int length) {
  JsonDocument document;
  const DeserializationError error = deserializeJson(document, payload, length);
  if (error || document["schema_version"] != 1) {
    return;
  }

  if (strcmp(topic, heartbeatTopic) == 0) {
    const char* type = document["type"] | "";
    const char* crossingId = document["crossing_id"] | "";
    if (strcmp(type, "controller_heartbeat") == 0 &&
        strcmp(crossingId, CROSSING_ID) == 0) {
      lastControllerHeartbeatMs = millis();
      hasControllerHeartbeat = true;
    }
    return;
  }

  if (strcmp(topic, commandTopic) == 0) {
    const char* command = document["command"] | "";
    if (strcmp(command, "close") == 0) {
      closeModelGate();
    }
  }
}

void connectWifiIfNeeded() {
  static unsigned long lastAttemptMs = 0;
  static bool attemptedConnection = false;
  if (WiFi.status() == WL_CONNECTED ||
      (attemptedConnection && millis() - lastAttemptMs < 5000)) {
    return;
  }

  attemptedConnection = true;
  lastAttemptMs = millis();
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}

void connectMqttIfNeeded() {
  if (WiFi.status() != WL_CONNECTED || mqttClient.connected() ||
      millis() - lastMqttAttemptMs < 2000) {
    return;
  }

  lastMqttAttemptMs = millis();
  const bool connected = strlen(MQTT_USERNAME) > 0
      ? mqttClient.connect(DEVICE_ID, MQTT_USERNAME, MQTT_PASSWORD)
      : mqttClient.connect(DEVICE_ID);
  if (connected) {
    mqttClient.subscribe(commandTopic, 1);
    mqttClient.subscribe(heartbeatTopic);
    Serial.println("Connected to local MQTT broker");
  }
}

void readSpeedBeams() {
  const unsigned long now = millis();
  const bool beamOne = digitalRead(kSpeedBeamOnePin);
  const bool beamTwo = digitalRead(kSpeedBeamTwoPin);

  if (previousSpeedBeamOne == HIGH && beamOne == LOW) {
    firstBeamMs = now;
    speedBeamOneSeen = true;
  }

  if (previousSpeedBeamTwo == HIGH && beamTwo == LOW) {
    if (speedBeamOneSeen) {
      const unsigned long elapsedMs = now - firstBeamMs;
      if (elapsedMs > 0 && elapsedMs <= kSpeedMeasurementTimeoutMs) {
        const float elapsedSeconds = elapsedMs / 1000.0F;
        const float speedMps = kSpeedBeamSpacingM / elapsedSeconds;
        measuredSpeedKmh = speedMps * 3.6F;
        downstreamBeamMs = now;
        lastValidSpeedMs = now;
        speedMeasurementValid = true;
      }
    }
    speedBeamOneSeen = false;
  }

  previousSpeedBeamOne = beamOne;
  previousSpeedBeamTwo = beamTwo;
}

void handleFallbackBeam() {
  const bool fallbackBeam = digitalRead(kFallbackBeamPin);
  const bool fallingEdge = previousFallbackBeam == HIGH && fallbackBeam == LOW;
  previousFallbackBeam = fallbackBeam;
  if (!fallingEdge) {
    return;
  }

  const unsigned long now = millis();
  const bool heartbeatFresh =
      hasControllerHeartbeat &&
      now - lastControllerHeartbeatMs <= kControllerHeartbeatTimeoutMs;
  const bool speedFresh =
      speedMeasurementValid &&
      now - lastValidSpeedMs <= kSpeedMeasurementTimeoutMs;

  if (!mqttClient.connected() || !heartbeatFresh || !speedFresh) {
    closeModelGate();
  }
  publishTelemetry(
      kFallbackBeamToCrossingM,
      speedFresh,
      true
  );
}

void updateApproachTelemetry() {
  const unsigned long now = millis();
  const bool speedFresh =
      speedMeasurementValid &&
      now - lastValidSpeedMs <= kSpeedMeasurementTimeoutMs;
  if (!speedFresh || now - lastTelemetryMs < kTelemetryIntervalMs) {
    return;
  }

  lastTelemetryMs = now;
  const float elapsedSeconds = (now - downstreamBeamMs) / 1000.0F;
  const float speedMps = measuredSpeedKmh / 3.6F;
  const float distanceM = max(
      0.0F,
      kDownstreamBeamToCrossingM - speedMps * elapsedSeconds
  );
  publishTelemetry(distanceM, true, digitalRead(kFallbackBeamPin) == LOW);
  if (distanceM <= 0.0F) {
    speedMeasurementValid = false;
  }
}

void handleManualReset() {
  if (digitalRead(kManualResetPin) == HIGH) {
    resetPressedAtMs = 0;
    resetHoldHandled = false;
    return;
  }

  if (resetPressedAtMs == 0) {
    resetPressedAtMs = millis();
  }
  if (!resetHoldHandled &&
      millis() - resetPressedAtMs >= kManualResetHoldMs) {
    gateServo.write(kGateOpenAngle);
    gateCloseCommanded = false;
    speedMeasurementValid = false;
    speedBeamOneSeen = false;
    if (mqttClient.connected()) {
      mqttClient.publish(commandTopic, "", true);
    }
    resetHoldHandled = true;
    Serial.println("Model reset: gate opened manually");
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  pinMode(kSpeedBeamOnePin, INPUT_PULLUP);
  pinMode(kSpeedBeamTwoPin, INPUT_PULLUP);
  pinMode(kFallbackBeamPin, INPUT_PULLUP);
  pinMode(kGateOpenLimitPin, INPUT_PULLUP);
  pinMode(kGateClosedLimitPin, INPUT_PULLUP);
  pinMode(kManualResetPin, INPUT_PULLUP);

  gateServo.setPeriodHertz(50);
  gateServo.attach(kServoPin, 500, 2400);
  gateServo.write(kGateOpenAngle);

  snprintf(telemetryTopic, sizeof(telemetryTopic),
           "railway/%s/telemetry", CROSSING_ID);
  snprintf(commandTopic, sizeof(commandTopic),
           "railway/%s/command", CROSSING_ID);
  snprintf(heartbeatTopic, sizeof(heartbeatTopic),
           "railway/%s/heartbeat", CROSSING_ID);

  mqttClient.setServer(MQTT_HOST, MQTT_PORT);
  mqttClient.setCallback(handleMqttMessage);
  mqttClient.setBufferSize(512);
  WiFi.mode(WIFI_STA);
  connectWifiIfNeeded();
}

void loop() {
  connectWifiIfNeeded();
  connectMqttIfNeeded();
  mqttClient.loop();
  readSpeedBeams();
  handleFallbackBeam();
  updateApproachTelemetry();
  handleManualReset();
  delay(2);
}
