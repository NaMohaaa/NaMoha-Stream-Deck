# NaMoha Stream Deck (v4.1)

Desktop companion app for a 9-key ESP32-S3 macro pad. The device sends `KEY1` … `KEY9`
(and `KEYn:LONG`) over USB serial at 115200 baud; the app maps each key to actions.

Main file: `esp32_streamdeck_app.py` · exe: `dist\NaMoha Stream deck.exe`

## Features

- **10 action types per key**: App/File (admin option), Folder, Website/Link,
  Shell Command, Hotkey, Type Text, Media Control, System Action,
  **OBS Control**, **Multi-Action** (sequence of steps with waits)
- **Long press & double press** — each key can hold three different actions
  (long press needs firmware v2.1+; double press is detected by the app)
- **OBS Studio integration** (OBS 28+, Tools → WebSocket Server Settings):
  start/stop/toggle recording & streaming, save replay buffer, switch scene,
  mute mic/desktop audio; live 🔴 REC / 📡 LIVE status in the status bar
- **System tray** — closing the window keeps the app running in the tray
  (toggle in Settings; tray menu has Safe mode / Reconnect / Exit)
- **Profiles** + **per-app auto profiles** — rules like `obs64.exe → OBS profile`
  switch the active profile when you alt-tab
- **Drag & drop** — drag a card's ⠿ handle onto another key to swap them;
  per-key name, icon (emoji picker), color, enable toggle
- **Themes**: Dark, AMOLED Black, Hacker Green, Purple Pink, Light, Custom
  (pick your own colors) — plus animated backgrounds (Particles, Starfield,
  Waves, Matrix Rain) and key press animations (glow + ripple)
- **Device & firmware tools** (firmware v2.1+): check version, restart device,
  **OTA firmware update over WiFi** (pick a compiled `.bin`)
- **Safe mode** — physical keys only flash and log; nothing executes
- Import/export, automatic `.bak` backups, color-coded activity log,
  start with Windows, always-on-top

## Power key

KEY8 shuts the PC down (app action) and boots it when off. On every press the
firmware sends a Wake-on-LAN magic packet over WiFi.

**It wakes the PC the deck is plugged into** (app v4.1 + firmware v2.2):

- When the app connects to the deck, it detects that PC's wired network card and
  sends `SETMAC:<mac>`.
- The deck stores that MAC in flash, so the PC that last connected is the one it wakes.
- Settings → Device & Firmware shows both MACs and has an on/off checkbox.
- The Activity Log warns if that PC's Windows Wake-on-LAN settings are off. BIOS
  settings can't be checked from Windows.
- Until an app has set a target, the deck wakes the main PC (`BC-FC-E7-75-5C-D4`).

Each PC needs: an Ethernet cable, Wake-on-LAN enabled in the BIOS and on the network
adapter, and USB power that stays on while the PC is off (so the deck stays alive).

## Run from source

```
pip install -r requirements.txt
python esp32_streamdeck_app.py
```

pystray+Pillow (tray) and websocket-client (OBS) are optional — the app runs
without them and logs what's missing.

## Build the exe

```
pyinstaller ESP32_StreamDeck_App.spec
```

## Firmware (v2.1)

- PlatformIO project: open `firmware/` in VS Code → Upload
  (or `pio run -t upload`). Compiled binary for OTA updates:
  `firmware\.pio\build\namoha-streamdeck-s3\firmware.bin`
- Arduino IDE copy: `Documents\Arduino\NaMoha_StreamDeck\NaMoha_StreamDeck.ino`
  (board "ESP32S3 Dev Module", USB CDC On Boot: Enabled, 16MB, OPI PSRAM)
- Wiring: KEY1-KEY9 = GPIO 4,5,6,7,8,15,16,17,18 (button → GND, INPUT_PULLUP)
- Protocol: sends `KEY1`..`KEY9`, `KEYn:LONG`, `VERSION:x`, `IP:x`,
  `WIFI:*`, `WOL:*`; accepts `VERSION?`, `IP?`, `PING`, `REBOOT`
- OTA: ArduinoOTA on port 3232, hostname `namoha-streamdeck` — use the app's
  Settings → Device & Firmware → Update firmware (OTA)

## Hotkey names

Modifiers: `ctrl`, `alt`, `shift`, `win` — combine with `+`.
Named keys: `enter, esc, tab, space, backspace, delete, insert, home, end,
pageup, pagedown, up, down, left, right, printscreen, capslock, numlock,
pause, menu, f1`–`f24`, plus any single character.
