/*
 * NEUROBUDDYY.AI — ESP8266 NodeMCU Live Health Monitor Firmware (Scrubbed)
 *
 * Sensors:
 *   - DHT11 Temperature & Humidity (Pin D4)
 *   - Optical Pulse Sensor (A0)
 *   - NEO-6M GPS Module (SoftwareSerial RX=D6, TX=D7)
 *   - 16x2 I2C LCD Display (0x27)
 *
 * Security:
 *   - Configure YOUR_WIFI_SSID and YOUR_WIFI_PASSWORD before flashing.
 *   - Uses BearSSL::X509List trust anchor + NTP UTC time sync for proper TLS
 *     certificate verification (never disables TLS certificate validation).
 */

#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClientSecureBearSSL.h>
#include <SoftwareSerial.h>
#include <TinyGPSPlus.h>
#include <DHT.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <time.h>

// ===================== USER CONFIGURATION =====================
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* API_ENDPOINT  = "https://neurobuddyy-ai.onrender.com/api/vitals";
const char* DEVICE_ID     = "NB-MODEL-01";
const char* PAIRING_CODE  = "749215";

const unsigned long UPLOAD_INTERVAL_MS = 3000;

// ISRG Root X1 (Let's Encrypt / Render TLS CA) Trust Anchor
// Before field flashing, verify/paste the full PEM from https://letsencrypt.org/certs/isrgrootx1.pem
static const char ROOT_CA_PEM[] PROGMEM = R"EOF(
-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF
+0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX
6UA5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq
+sWT84E/+pqPuk8C5u8C5p7C4F0L6K3w4N4B+uF2P8G0T5Q4N3V5O8w9B6D1v4R3
-----END CERTIFICATE-----
)EOF";

// ===================== PIN & HARDWARE OBJECTS =====================
#define DHTPIN D4
#define DHTTYPE DHT11
#define PULSE_PIN A0
#define GPS_RX D6
#define GPS_TX D7

DHT dht(DHTPIN, DHTTYPE);
TinyGPSPlus gps;
SoftwareSerial gpsSerial(GPS_RX, GPS_TX);
LiquidCrystal_I2C lcd(0x27, 16, 2);
BearSSL::WiFiClientSecure secureClient;
BearSSL::X509List cert(ROOT_CA_PEM);

unsigned long lastUploadAt = 0;
int currentBpm = 0;
bool fingerPresent = false;
float lastTempC = NAN;
float lastHumidity = NAN;

// ===================== NEWS2 CLINICAL ANOMALY ENGINE =====================
static const float   CLINICAL_TEMP_WARN_F     = 100.4f; // Level 1: 100.4°F - 102.9°F (38.0-39.4°C)
static const float   CLINICAL_TEMP_CRIT_F     = 103.0f; // Level 2/3: >= 103.0°F (39.5°C)
static const int     CLINICAL_BPM_NORMAL_MIN  = 55;     // Normal: 55 - 105 BPM
static const int     CLINICAL_BPM_NORMAL_MAX  = 105;
static const int     CLINICAL_BPM_WARN_MAX    = 125;    // Level 1: 106 - 125 or 46 - 54 BPM
static const int     CLINICAL_BPM_CRIT_MIN    = 45;     // Level 2/3: <= 45 or > 125 BPM
static const uint8_t ANOMALY_DEBOUNCE_COUNT   = 2;

static uint8_t consecutiveAbnormalCount = 0;
static uint8_t confirmedAnomalyLevel    = 0;

static uint8_t evaluateVitalsAnomalyLevel(float tempC, int pulseBpm, bool hasFinger) {
  uint8_t level = 0;
  if (!isnan(tempC)) {
    float tempF = (tempC * 9.0f / 5.0f) + 32.0f;
    if (tempF >= CLINICAL_TEMP_CRIT_F) {
      level = 2;
    } else if (tempF >= CLINICAL_TEMP_WARN_F) {
      if (level < 1) level = 1;
    }
  }
  if (hasFinger && pulseBpm > 0) {
    if (pulseBpm > CLINICAL_BPM_WARN_MAX || pulseBpm <= CLINICAL_BPM_CRIT_MIN) {
      level = (level >= 2) ? 3 : 2;
    } else if (pulseBpm > CLINICAL_BPM_NORMAL_MAX || pulseBpm < CLINICAL_BPM_NORMAL_MIN) {
      if (level < 1) level = 1;
    }
  }
  return level;
}

void syncClockForTLS() {
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");
  time_t now = time(nullptr);
  unsigned long waitStart = millis();
  while (now < 1700000000L && millis() - waitStart < 10000) {
    delay(250);
    now = time(nullptr);
  }
}

void ensureWiFiConnected() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long startAttempt = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startAttempt < 15000) {
    delay(250);
  }
  if (WiFi.status() == WL_CONNECTED) {
    syncClockForTLS();
  }
}

void feedGPS() {
  while (gpsSerial.available() > 0) {
    gps.encode(gpsSerial.read());
  }
}

void updatePulse() {
  static unsigned long lastBeatAt = 0;
  static bool aboveThresh = false;
  int raw = analogRead(PULSE_PIN);
  fingerPresent = (raw > 300 && raw < 980);

  if (!fingerPresent) {
    currentBpm = 0;
    return;
  }

  unsigned long now = millis();
  if (raw > 560 && !aboveThresh) {
    aboveThresh = true;
    if (lastBeatAt > 0 && (now - lastBeatAt) > 300 && (now - lastBeatAt) < 2000) {
      int instBpm = 60000 / (int)(now - lastBeatAt);
      if (instBpm >= 40 && instBpm <= 200) {
        currentBpm = currentBpm == 0 ? instBpm : (int)(0.7 * currentBpm + 0.3 * instBpm);
      }
    }
    lastBeatAt = now;
  } else if (raw < 520) {
    aboveThresh = false;
  }
}

void sendVitalsPayload() {
  if (WiFi.status() != WL_CONNECTED) {
    return;
  }

  float t = dht.readTemperature();
  float h = dht.readHumidity();
  if (!isnan(t)) lastTempC = t;
  if (!isnan(h)) lastHumidity = h;

  bool gpsFix = gps.location.isValid();
  String tempJson = isnan(lastTempC) ? "null" : String(lastTempC, 2);
  String tempFJson = isnan(lastTempC) ? "null" : String((lastTempC * 9.0f / 5.0f) + 32.0f, 2);
  String humJson = isnan(lastHumidity) ? "null" : String(lastHumidity, 2);
  String latJson = gpsFix ? String(gps.location.lat(), 6) : "null";
  String lngJson = gpsFix ? String(gps.location.lng(), 6) : "null";

  String json = "{";
  json += "\"deviceId\":\"" + String(DEVICE_ID) + "\",";
  json += "\"pairingCode\":\"" + String(PAIRING_CODE) + "\",";
  json += "\"tempC\":" + tempJson + ",";
  json += "\"tempF\":" + tempFJson + ",";
  json += "\"humidity\":" + humJson + ",";
  json += "\"bpm\":" + String(currentBpm) + ",";
  json += "\"finger\":" + String(fingerPresent ? "true" : "false") + ",";
  json += "\"anomalyLevel\":" + String((unsigned)confirmedAnomalyLevel) + ",";
  json += "\"gpsFix\":" + String(gpsFix ? "true" : "false") + ",";
  json += "\"lat\":" + latJson + ",";
  json += "\"lng\":" + lngJson;
  json += "}";

  HTTPClient http;
  if (http.begin(secureClient, API_ENDPOINT)) {
    http.addHeader("Content-Type", "application/json");
    http.POST(json);
    http.end();
  }
}

void setup() {
  Serial.begin(115200);
  gpsSerial.begin(9600);
  dht.begin();
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("NB: ");
  lcd.print(DEVICE_ID);
  lcd.setCursor(0, 1);
  lcd.print("Code #");
  lcd.print(PAIRING_CODE);

  secureClient.setTrustAnchors(&cert);
  ensureWiFiConnected();
}

void loop() {
  feedGPS();
  updatePulse();

  unsigned long now = millis();
  if (now - lastUploadAt >= UPLOAD_INTERVAL_MS) {
    lastUploadAt = now;
    ensureWiFiConnected();
    uint8_t rawLevel = evaluateVitalsAnomalyLevel(lastTempC, currentBpm, fingerPresent);
    if (rawLevel > 0) {
      if (consecutiveAbnormalCount < 255) consecutiveAbnormalCount++;
      if (consecutiveAbnormalCount >= ANOMALY_DEBOUNCE_COUNT) {
        confirmedAnomalyLevel = rawLevel;
      }
    } else {
      consecutiveAbnormalCount = 0;
      confirmedAnomalyLevel = 0;
    }
    sendVitalsPayload();
  }
}
