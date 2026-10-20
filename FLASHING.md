# Putting the deck firmware on a new ESP32-S3

## The easy way (recommended)

1. Wire the buttons: KEY1–KEY9 → GPIO **4, 5, 6, 7, 8, 15, 16, 17, 18**, other side of
   each button → **GND**.
2. Plug the board into the PC with a **data** USB cable (either USB port on the board).
3. Double-click **`Flash New Deck.bat`** in this folder.

It closes the companion app (it keeps the COM port busy), finds the board, checks the
chip, backs up whatever firmware is on it now, builds + uploads, confirms the deck boots
and joins WiFi, then restarts the app. Options: `--port COM5`, `--no-backup`, `--yes`.

## The manual way (VS Code + PlatformIO)

1. **Exit the companion app** — right-click its tray icon → Exit. Also close the Arduino IDE
   and any serial monitor. Otherwise the upload fails with *Access is denied*.
2. In VS Code: **File → Open Folder → `C:\ESP32_StreamDeck\firmware`**.
3. Check `platformio.ini` matches the board (only matters if it is not an N16R8):

   | Module marking | `board_build.flash_size` | `board_build.arduino.memory_type` |
   |---|---|---|
   | N16R8 (current) | 16MB | qio_opi |
   | N8R8 | 8MB | qio_opi |
   | N8R2 / N4R2 | 8MB / 4MB | qio_qspi |
   | N8 / N16 (no PSRAM) | 8MB / 16MB | qio_qspi |

   A wrong flash size makes the board boot-loop. `Flash New Deck.bat` picks the right values
   automatically.
4. Click **PlatformIO: Upload** (→ arrow in the blue status bar).
5. Click **Serial Monitor** (plug icon), 115200 baud. You should see
   `NAMOHA STREAMDECK READY v2.x`, then `WIFI:CONNECTED`, `VERSION:…`, `IP:…`.
   Press each key: `KEY1`…`KEY9` appear. Close the monitor.
6. Start the companion app (port setting **Auto**).

Command-line equivalent of steps 4–5:

```
%USERPROFILE%\.platformio\penv\Scripts\platformio.exe run -d C:\ESP32_StreamDeck\firmware -t upload --upload-port COM4
%USERPROFILE%\.platformio\penv\Scripts\platformio.exe device monitor -b 115200 -p COM4
```

## After the first USB flash

Further firmware updates can go over WiFi: build in PlatformIO (✓), then in the app
**Settings → Device & Firmware → Update firmware (OTA)** and pick
`firmware\.pio\build\namoha-streamdeck-s3\firmware.bin`.

## Troubleshooting

| Problem | Fix |
|---|---|
| *Access is denied* / port busy | Exit the companion app, Arduino IDE, serial monitors |
| *Failed to connect* / no COM port | Hold **BOOT**, tap **RESET**, release BOOT, retry. Try another cable (many are charge-only) or the other USB port |
| Board boot-loops after flashing | Wrong flash size / memory type — see the table above |
| Keys do nothing | Check wiring to GND; the app's Activity Log shows every `KEYn` received |
| No WiFi (LED stays dim red) | WiFi name/password in `firmware\src\main.cpp`; the network must have a 2.4 GHz band |
| Other chip (ESP32, C3, C6…) | Not supported as-is — the key pins only exist on the S3 |

Each new board has its own MAC/IP, but Wake-on-LAN still works — it targets the **PC's**
MAC (`PC_MAC` in `main.cpp`). Change that only if you move the deck to a different PC.

Backups of whatever was on a board before flashing are kept in `firmware\backups\`
(restore command is printed when the backup is made).
