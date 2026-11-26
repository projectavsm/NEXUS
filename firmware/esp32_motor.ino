/*
 * NEXUS BCI Wheelchair Motor & Safety Firmware
 * Platform: ESP32 38-Pin DevKit (Arduino IDE 2.x)
 * 
 * Hardware:
 *   - L298N Dual H-Bridge Motor Driver (or TB6612FNG via STBY pin)
 *   - HC-SR04 Ultrasonic Distance Sensor
 *   - ESP32 Wi-Fi connected to Raspberry Pi 5 Hotspot
 * 
 * Safety Layers:
 *   - Safety Layer 1 (Watchdog): Stops motors if no command received for >1000 ms.
 *   - Safety Layer 2 (Ultrasonic Brake): Stops and blocks FORWARD if obstacle < 20 cm.
 */

#include <WiFi.h>
#include <AsyncTCP.h>
#include <ESPAsyncWebServer.h>
#include <ArduinoJson.h>
#include <NewPing.h>

// ---------------------------------------------------------------------------
// Network Configuration
// ---------------------------------------------------------------------------
const char* WIFI_SSID     = "Pi5_Hotspot";
const char* WIFI_PASSWORD = "nexus_secure_pass";

AsyncWebServer server(80);

// ---------------------------------------------------------------------------
// Pin Definitions (ESP32 38-Pin DevKit)
// ---------------------------------------------------------------------------
// L298N Motor Driver Pins
#define PIN_ENA 14  // Left Motor Speed (PWM)
#define PIN_IN1 27  // Left Motor Direction 1
#define PIN_IN2 26  // Left Motor Direction 2
#define PIN_ENB 13  // Right Motor Speed (PWM)
#define PIN_IN3 25  // Right Motor Direction 1
#define PIN_IN4 33  // Right Motor Direction 2

// Optional Standby pin for TB6612FNG motor driver (uncomment if using TB6612FNG instead of L298N)
// #define STBY_PIN 12

// HC-SR04 Ultrasonic Sensor Pins
#define PIN_TRIG 5
#define PIN_ECHO 18
#define MAX_DISTANCE_CM 200

NewPing sonar(PIN_TRIG, PIN_ECHO, MAX_DISTANCE_CM);

// ---------------------------------------------------------------------------
// Constants & State Variables
// ---------------------------------------------------------------------------
// 60% Duty Cycle PWM: 60% of 255 = 153
const uint8_t PWM_60_PERCENT = 153;

// Active motor state
uint8_t currentCommandCode = 0x00; // 0x00=STOP, 0x01=FORWARD, 0x02=LEFT, 0x03=RIGHT
String currentCommandName = "STOP";

// Safety Layer 1: Watchdog Timer
unsigned long lastCommandMillis = 0;
const unsigned long WATCHDOG_TIMEOUT_MS = 1000;

// Safety Layer 2: Ultrasonic Obstacle Detection
unsigned long lastSonarMillis = 0;
const unsigned long SONAR_INTERVAL_MS = 50;
bool obstacleDetected = false;
unsigned int lastDistanceCm = 999;

// ---------------------------------------------------------------------------
// Motor Control Functions
// ---------------------------------------------------------------------------
void stopMotors() {
    analogWrite(PIN_ENA, 0);
    analogWrite(PIN_ENB, 0);
    digitalWrite(PIN_IN1, LOW);
    digitalWrite(PIN_IN2, LOW);
    digitalWrite(PIN_IN3, LOW);
    digitalWrite(PIN_IN4, LOW);
    currentCommandCode = 0x00;
    currentCommandName = "STOP";
}

void moveForward() {
    // If obstacle is present within 20cm, forward motion is prohibited
    if (obstacleDetected) {
        Serial.println("[SAFETY BLOCKED] Cannot move forward: Obstacle < 20cm detected!");
        stopMotors();
        return;
    }
    // Left Motor Forward
    digitalWrite(PIN_IN1, HIGH);
    digitalWrite(PIN_IN2, LOW);
    analogWrite(PIN_ENA, PWM_60_PERCENT);

    // Right Motor Forward
    digitalWrite(PIN_IN3, HIGH);
    digitalWrite(PIN_IN4, LOW);
    analogWrite(PIN_ENB, PWM_60_PERCENT);

    currentCommandCode = 0x01;
    currentCommandName = "FORWARD";
}

void turnLeft() {
    // Left off, Right forward at 60% PWM
    analogWrite(PIN_ENA, 0);
    digitalWrite(PIN_IN1, LOW);
    digitalWrite(PIN_IN2, LOW);

    digitalWrite(PIN_IN3, HIGH);
    digitalWrite(PIN_IN4, LOW);
    analogWrite(PIN_ENB, PWM_60_PERCENT);

    currentCommandCode = 0x02;
    currentCommandName = "LEFT";
}

void turnRight() {
    // Right off, Left forward at 60% PWM
    analogWrite(PIN_ENB, 0);
    digitalWrite(PIN_IN3, LOW);
    digitalWrite(PIN_IN4, LOW);

    digitalWrite(PIN_IN1, HIGH);
    digitalWrite(PIN_IN2, LOW);
    analogWrite(PIN_ENA, PWM_60_PERCENT);

    currentCommandCode = 0x03;
    currentCommandName = "RIGHT";
}

void applyCommand(uint8_t code) {
    lastCommandMillis = millis(); // Refresh watchdog timer on valid command
    switch (code) {
        case 0x01: // FORWARD
            moveForward();
            break;
        case 0x02: // LEFT
            turnLeft();
            break;
        case 0x03: // RIGHT
            turnRight();
            break;
        case 0x00: // STOP
        default:
            stopMotors();
            break;
    }
    Serial.printf("[MOTOR] Applied Command: %s (0x%02X)\n", currentCommandName.c_str(), currentCommandCode);
}

// ---------------------------------------------------------------------------
// HTTP API Handler
// ---------------------------------------------------------------------------
void setupWebServer() {
    server.on(
        "/command",
        HTTP_POST,
        [](AsyncWebServerRequest *request) {
            // Handled in body callback below
        },
        NULL,
        [](AsyncWebServerRequest *request, uint8_t *data, size_t len, size_t index, size_t total) {
            #if ARDUINOJSON_VERSION_MAJOR >= 7
            JsonDocument doc;
            #else
            StaticJsonDocument<256> doc;
            #endif

            DeserializationError err = deserializeJson(doc, data, len);
            if (err) {
                request->send(400, "application/json", "{\"status\":\"error\",\"message\":\"JSON parsing failed\"}");
                return;
            }

            const char* command = doc["command"] | "STOP";
            uint8_t code = doc["code"] | 0x00;

            // Handle safety block response
            if (code == 0x01 && obstacleDetected) {
                Serial.printf("[HTTP] Rejected FORWARD: Obstacle at %u cm\n", lastDistanceCm);
                stopMotors();
                request->send(409, "application/json", "{\"status\":\"blocked\",\"message\":\"Obstacle detected within 20cm\"}");
                return;
            }

            applyCommand(code);

            char response[128];
            snprintf(response, sizeof(response), "{\"status\":\"ok\",\"command\":\"%s\",\"code\":%u}", command, code);
            request->send(200, "application/json", response);
        }
    );

    server.begin();
    Serial.println("[HTTP] Web server started on port 80. POST /command ready.");
}

// ---------------------------------------------------------------------------
// Arduino Setup & Loop
// ---------------------------------------------------------------------------
void setup() {
    Serial.begin(115200);
    delay(500);
    Serial.println("\n=== NEXUS ESP32 Motor Controller Initializing ===");

    // Motor Pin Modes
    pinMode(PIN_ENA, OUTPUT);
    pinMode(PIN_IN1, OUTPUT);
    pinMode(PIN_IN2, OUTPUT);
    pinMode(PIN_ENB, OUTPUT);
    pinMode(PIN_IN3, OUTPUT);
    pinMode(PIN_IN4, OUTPUT);

    #ifdef STBY_PIN
    pinMode(STBY_PIN, OUTPUT);
    digitalWrite(STBY_PIN, HIGH); // Enable TB6612FNG driver
    #endif

    // Initial safe state: motors fully stopped
    stopMotors();

    // Connect to Hotspot
    Serial.printf("[WIFI] Connecting to %s...\n", WIFI_SSID);
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    unsigned long startAttemptTime = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - startAttemptTime < 8000) {
        delay(250);
        Serial.print(".");
    }

    if (WiFi.status() == WL_CONNECTED) {
        Serial.printf("\n[WIFI] Connected! IP: %s\n", WiFi.localIP().toString().c_str());
    } else {
        Serial.println("\n[WIFI] Offline mode: Hotspot not found. Continuing with safety loops active.");
    }

    setupWebServer();
    lastCommandMillis = millis();
    lastSonarMillis = millis();
}

void loop() {
    unsigned long now = millis();

    // -----------------------------------------------------------------------
    // Safety Layer 2: Ultrasonic Distance Check (~50 ms interval)
    // -----------------------------------------------------------------------
    if (now - lastSonarMillis >= SONAR_INTERVAL_MS) {
        lastSonarMillis = now;
        unsigned int distance = sonar.ping_cm();

        // 0 cm indicates out of range / timeout; values between 1 and 19 cm trigger brake
        if (distance > 0 && distance < 20) {
            lastDistanceCm = distance;
            if (!obstacleDetected) {
                Serial.printf("[SAFETY BRAKE] Obstacle detected at %u cm! Engaging emergency stop.\n", distance);
            }
            obstacleDetected = true;
            if (currentCommandCode == 0x01) {
                stopMotors();
            }
        } else {
            if (obstacleDetected && (distance >= 20 || distance == 0)) {
                Serial.println("[SAFETY CLEAR] Obstacle cleared. Forward commands allowed.");
            }
            obstacleDetected = false;
        }
    }

    // -----------------------------------------------------------------------
    // Safety Layer 1: Watchdog Heartbeat Check (>1000 ms timeout)
    // -----------------------------------------------------------------------
    if (currentCommandCode != 0x00 && (now - lastCommandMillis > WATCHDOG_TIMEOUT_MS)) {
        Serial.printf("[WATCHDOG TIMEOUT] No command received for %lu ms. Auto-stopping motors.\n",
                      now - lastCommandMillis);
        stopMotors();
    }
}
