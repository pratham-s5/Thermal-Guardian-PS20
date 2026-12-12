/*
  THERMAL GUARDIAN - PS20
  Board: Arduino Uno | Sensor: DS18B20 (Pin D2)
  Actuator: 12V DC Fan via IRLZ44N MOSFET (Pin D9)
*/

#include <OneWire.h>
#include <DallasTemperature.h>

// Pin Definitions
const int ONE_WIRE_BUS = 2;
const int GREEN_LED    = 5;
const int YELLOW_LED   = 6;
const int RED_LED      = 7;
const int BUZZER_PIN   = 8;
const int FAN_PIN      = 9;

// Temperature Thresholds (°C)
// Tip: Lower WARNING_TEMP to 31.0 during your demo so body heat triggers it easily!
const float WARNING_TEMP  = 35.0;
const float CRITICAL_TEMP = 50.0;
const float FAN_OFF_TEMP  = 32.0; // Hysteresis band (3°C)

OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature sensors(&oneWire);

bool fanOn = true;
unsigned long lastRead = 0;
const unsigned long INTERVAL = 500; // 2 readings per second

void setup() {
  Serial.begin(9600);
  sensors.begin();
  sensors.setResolution(10); // 10-bit = 0.25°C precision, fast 187ms read time

  pinMode(FAN_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);
  pinMode(YELLOW_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);

  // Start in fail-safe cooling state until first valid reading
  digitalWrite(FAN_PIN, HIGH);
  digitalWrite(BUZZER_PIN, LOW);
  digitalWrite(GREEN_LED, LOW);
  digitalWrite(YELLOW_LED, LOW);
  digitalWrite(RED_LED, HIGH);

  Serial.println("THERMAL_GUARDIAN_STARTED");
}

void triggerSensorFault() {
  fanOn = true;
  digitalWrite(FAN_PIN, HIGH);
  digitalWrite(GREEN_LED, LOW);
  digitalWrite(YELLOW_LED, LOW);
  digitalWrite(RED_LED, HIGH);
  digitalWrite(BUZZER_PIN, HIGH);
  Serial.println("TEMP,-999,FAN,1,STATE,FAULT");
}

void controlFan(float temp) {
  if (temp >= WARNING_TEMP) {
    fanOn = true;
  } else if (temp <= FAN_OFF_TEMP) {
    fanOn = false;
  }
  digitalWrite(FAN_PIN, fanOn ? HIGH : LOW);
}

String updateIndicators(float temp) {
  digitalWrite(GREEN_LED, LOW);
  digitalWrite(YELLOW_LED, LOW);
  digitalWrite(RED_LED, LOW);

  if (temp >= CRITICAL_TEMP) {
    digitalWrite(RED_LED, HIGH);
    digitalWrite(BUZZER_PIN, HIGH);
    return "CRITICAL";
  } else if (temp >= WARNING_TEMP) {
    digitalWrite(YELLOW_LED, HIGH);
    digitalWrite(BUZZER_PIN, LOW);
    return "WARNING";
  } else {
    digitalWrite(GREEN_LED, HIGH);
    digitalWrite(BUZZER_PIN, LOW);
    return "NORMAL";
  }
}

void loop() {
  if (millis() - lastRead >= INTERVAL) {
    lastRead = millis();

    sensors.requestTemperatures();
    float tempC = sensors.getTempCByIndex(0);

    // Check for disconnected sensor (-127°C) or out-of-range error
    if (tempC == DEVICE_DISCONNECTED_C || tempC < -50.0 || tempC > 125.0) {
      triggerSensorFault();
    } else {
      controlFan(tempC);
      String state = updateIndicators(tempC);

      Serial.print("TEMP,");
      Serial.print(tempC, 2);
      Serial.print(",FAN,");
      Serial.print(fanOn ? 1 : 0);
      Serial.print(",STATE,");
      Serial.println(state);
    }
  }
}