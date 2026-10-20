/*
 * NaMoha Stream Deck - firmware v2.2 for ESP32-S3 DevKitC-1 (N16R8)
 * =================================================================
 * PlatformIO copy - identical to the Arduino IDE sketch at
 * Documents\Arduino\NaMoha_StreamDeck\NaMoha_StreamDeck.ino
 *
 * v2.2 (works with companion app v4.1):
 *   - KEY8 wakes the PC the deck is plugged into: the app sends
 *     "SETMAC:AA:BB:CC:DD:EE:FF" (that PC's Ethernet MAC) on connect and
 *     the deck remembers it in flash. "MAC?" reports the current target.
 *     Until an app sets one, the deck wakes DEFAULT_PC_MAC.
 * v2.1 (works with companion app v4.0):
 *   - LONG PRESS: hold a key ~0.6 s -> sends "KEYn:LONG"
 *     (short press now fires on release; double-press is detected app-side)
 *   - Serial commands from the app: VERSION? / IP? / PING / REBOOT
 *   - Reports "VERSION:.." and "IP:.." when WiFi connects
 *   - ArduinoOTA: the app can upload new firmware over WiFi
 * v2.0 features kept:
 *   - KEY8 = PC power key: sends Wake-on-LAN on press-down (boots the PC
 *     when it is off); the app maps KEY8 to Shut Down when the PC is on
 *   - Events on BOTH USB ports; RGB status LED on GPIO 48:
 *       dim red = WiFi down, 2x green = connected / WoL sent, 3x red = no WiFi
 *
 * Wiring (unchanged): GPIO -> button -> GND, INPUT_PULLUP, pressed = LOW.
 * KEY1..KEY9 = GPIO 4,5,6,7,8,15,16,17,18.
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <ArduinoOTA.h>
#include <Preferences.h>

#define FW_VERSION "2.2.0"

// ------------------------- CONFIG -----------------------------------
const char* WIFI_SSID = "Moha3_5G";            // dual-band; ESP32 uses 2.4 GHz
const char* WIFI_PASS = "M251807f.";           // your WiFi password

// Wake-on-LAN target until an app sets one: main PC's Ethernet (Intel I226-V)
const uint8_t DEFAULT_PC_MAC[6] = {0xBC, 0xFC, 0xE7, 0x75, 0x5C, 0xD4};

// KEY1..KEY9 -> GPIO (same wiring as the original firmware)
const int KEY_PINS[9] = {4, 5, 6, 7, 8, 15, 16, 17, 18};

const int           POWER_KEY     = 8;      // KEY8 boots / shuts down the PC
const unsigned long DEBOUNCE_MS   = 35;
const unsigned long COOLDOWN_MS   = 350;    // min gap between events per key
const unsigned long LONG_PRESS_MS = 600;    // hold time for "KEYn:LONG"
const unsigned long WIFI_RETRY_MS = 15000;
const uint16_t      WOL_PORT      = 9;

#define STATUS_LED_PIN 48                   // DevKitC-1 onboard RGB LED
// ---------------------------------------------------------------------

WiFiUDP udp;

bool          lastReading[9];
bool          stableState[9];
unsigned long lastChangeTime[9];
unsigned long pressStart[9];
bool          longSent[9];
unsigned long lastEventTime[9];
unsigned long lastWifiAttempt = 0;
bool          wasConnected = false;
bool          otaStarted = false;
String        bufUsb, bufUart;

void setLed(uint8_t r, uint8_t g, uint8_t b) {
#if STATUS_LED_PIN >= 0
  neopixelWrite(STATUS_LED_PIN, r, g, b);
#endif
}

void flashLed(int times, uint8_t r, uint8_t g, uint8_t b) {
  for (int i = 0; i < times; i++) {
    setLed(r, g, b);
    delay(90);
    setLed(0, 0, 0);
    delay(90);
  }
}

void sendLine(const String& text) {
  Serial.println(text);
#if ARDUINO_USB_CDC_ON_BOOT
  Serial0.println(text);
#endif
}

void sendIp() {
  if (WiFi.status() == WL_CONNECTED) {
    sendLine("IP:" + WiFi.localIP().toString());
  } else {
    sendLine("IP:0.0.0.0");
  }
}

void connectWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  lastWifiAttempt = millis();
}

void maintainWifi() {
  bool connected = (WiFi.status() == WL_CONNECTED);
  if (connected != wasConnected) {
    wasConnected = connected;
    if (connected) {
      flashLed(2, 0, 40, 0);
      sendLine("WIFI:CONNECTED");
      sendLine("VERSION:" FW_VERSION);
      sendIp();
      if (!otaStarted) {
        ArduinoOTA.setHostname("namoha-streamdeck");
        ArduinoOTA.begin();
        otaStarted = true;
      }
    } else {
      setLed(12, 0, 0);
      sendLine("WIFI:LOST");
    }
  }
  if (!connected && millis() - lastWifiAttempt >= WIFI_RETRY_MS) {
    WiFi.disconnect();
    connectWifi();
  }
}

// ---- Wake-on-LAN target (remembered in flash across reboots) ----
Preferences prefs;
uint8_t     pcMac[6];

String macToString(const uint8_t* m) {
  char b[18];
  snprintf(b, sizeof(b), "%02X:%02X:%02X:%02X:%02X:%02X",
           m[0], m[1], m[2], m[3], m[4], m[5]);
  return String(b);
}

// "AA:BB:CC:DD:EE:FF" or "AA-BB-CC-DD-EE-FF"
bool parseMac(const String& s, uint8_t* out) {
  if (s.length() != 17) return false;
  for (int i = 0; i < 6; i++) {
    char hi = s[i * 3], lo = s[i * 3 + 1];
    if (!isxdigit(hi) || !isxdigit(lo)) return false;
    if (i < 5 && s[i * 3 + 2] != ':' && s[i * 3 + 2] != '-') return false;
    char hex[3] = {hi, lo, 0};
    out[i] = (uint8_t)strtol(hex, nullptr, 16);
  }
  return true;
}

void loadWakeTarget() {
  memcpy(pcMac, DEFAULT_PC_MAC, 6);
  prefs.begin("namoha", true);
  if (prefs.getBytesLength("pcmac") == 6) {
    prefs.getBytes("pcmac", pcMac, 6);
  }
  prefs.end();
}

void setWakeTarget(const uint8_t* mac) {
  if (memcmp(mac, pcMac, 6) != 0) {      // only write flash on a change
    memcpy(pcMac, mac, 6);
    prefs.begin("namoha", false);
    prefs.putBytes("pcmac", pcMac, 6);
    prefs.end();
  }
  sendLine("MAC:" + macToString(pcMac));
}

// Magic packet = 6 x 0xFF + target MAC repeated 16 times, UDP broadcast.
void sendWakeOnLan() {
  if (WiFi.status() != WL_CONNECTED) {
    sendLine("WOL:NO_WIFI");
    flashLed(3, 60, 0, 0);
    return;
  }
  uint8_t packet[102];
  memset(packet, 0xFF, 6);
  for (int i = 1; i <= 16; i++) {
    memcpy(packet + i * 6, pcMac, 6);
  }
  for (int i = 0; i < 3; i++) {
    udp.beginPacket(IPAddress(255, 255, 255, 255), WOL_PORT);
    udp.write(packet, sizeof(packet));
    udp.endPacket();
    delay(50);
  }
  sendLine("WOL:SENT");
  flashLed(2, 0, 60, 0);
}

void handleCommand(String cmd) {
  cmd.trim();
  cmd.toUpperCase();
  if (cmd == "VERSION?") {
    sendLine("VERSION:" FW_VERSION);
  } else if (cmd == "IP?") {
    sendIp();
  } else if (cmd == "PING") {
    sendLine("PONG");
  } else if (cmd == "MAC?") {
    sendLine("MAC:" + macToString(pcMac));
  } else if (cmd.startsWith("SETMAC:")) {
    uint8_t mac[6];
    if (parseMac(cmd.substring(7), mac)) {
      setWakeTarget(mac);
    } else {
      sendLine("MAC:ERR");
    }
  } else if (cmd == "REBOOT") {
    sendLine("REBOOTING");
    delay(150);
    ESP.restart();
  }
}

void pollSerial(Stream& s, String& buf) {
  while (s.available()) {
    char c = (char)s.read();
    if (c == '\n' || c == '\r') {
      if (buf.length()) {
        handleCommand(buf);
        buf = "";
      }
    } else if (buf.length() < 64) {
      buf += c;
    }
  }
}

void setup() {
  Serial.begin(115200);
#if ARDUINO_USB_CDC_ON_BOOT
  Serial0.begin(115200);
#endif
  delay(1000);
  sendLine("NAMOHA STREAMDECK READY v" FW_VERSION);

  for (int i = 0; i < 9; i++) {
    pinMode(KEY_PINS[i], INPUT_PULLUP);
    lastReading[i] = digitalRead(KEY_PINS[i]);
    stableState[i] = lastReading[i];
    lastChangeTime[i] = millis();
    pressStart[i] = 0;
    longSent[i] = false;
    lastEventTime[i] = 0;
  }

  loadWakeTarget();
  setLed(12, 0, 0);
  connectWifi();
}

void loop() {
  maintainWifi();
  if (otaStarted && WiFi.status() == WL_CONNECTED) {
    ArduinoOTA.handle();
  }
  pollSerial(Serial, bufUsb);
#if ARDUINO_USB_CDC_ON_BOOT
  pollSerial(Serial0, bufUart);
#endif

  unsigned long now = millis();
  for (int i = 0; i < 9; i++) {
    bool reading = digitalRead(KEY_PINS[i]);

    if (reading != lastReading[i]) {
      lastChangeTime[i] = now;
      lastReading[i] = reading;
    }

    if ((now - lastChangeTime[i]) > DEBOUNCE_MS) {
      if (reading != stableState[i]) {
        stableState[i] = reading;

        if (stableState[i] == LOW) {           // pressed down
          pressStart[i] = now;
          longSent[i] = false;
          if (i + 1 == POWER_KEY) {
            sendWakeOnLan();                   // boots the PC when it is off
          }
        } else {                               // released
          if (!longSent[i] && now - lastEventTime[i] > COOLDOWN_MS) {
            lastEventTime[i] = now;
            sendLine("KEY" + String(i + 1));
          }
        }
      }

      // fire the long-press event while still held
      if (stableState[i] == LOW && !longSent[i]
          && now - pressStart[i] >= LONG_PRESS_MS) {
        longSent[i] = true;
        if (now - lastEventTime[i] > COOLDOWN_MS) {
          lastEventTime[i] = now;
          sendLine("KEY" + String(i + 1) + ":LONG");
        }
      }
    }
  }
}
