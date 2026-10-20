#!/usr/bin/env python3
"""
NaMoha Stream Deck - put the deck firmware on a (new) ESP32-S3.

Double-click "Flash New Deck.bat" in the project folder, or run:
    %USERPROFILE%\\.platformio\\penv\\Scripts\\python.exe tools\\flash_new_deck.py
        [--port COM4] [--no-backup] [--yes]

What it does:
  1. closes the companion app (it keeps the COM port open)
  2. finds the board's COM port
  3. checks it is an ESP32-S3 and reads its flash / PSRAM size
  4. backs up whatever firmware is on it now (firmware\\backups\\)
  5. builds and uploads the firmware (adjusted to the board variant)
  6. confirms the deck boots, reports its version, WiFi and IP
  7. starts the companion app again
"""

import argparse
import configparser
import os
import re
import struct
import subprocess
import sys
import time
from datetime import datetime

import serial
import serial.tools.list_ports

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW_DIR = os.path.join(ROOT, "firmware")
FW_INI = os.path.join(FW_DIR, "platformio.ini")
BACKUP_DIR = os.path.join(FW_DIR, "backups")
PIO_HOME = os.path.join(os.path.expanduser("~"), ".platformio")
PIO = os.path.join(PIO_HOME, "penv", "Scripts", "platformio.exe")
ESPTOOL = os.path.join(PIO_HOME, "packages", "tool-esptoolpy", "esptool.py")
APP_PROC = "NaMoha Stream deck"

# USB vendor IDs of the serial chips found on ESP32-S3 boards
USB_IDS = {0x303A: "ESP32-S3 native USB", 0x1A86: "CH34x USB-UART",
           0x10C4: "CP210x USB-UART", 0x0403: "FTDI USB-UART"}

BOOT_HELP = ("  -> Hold the BOOT button, tap RESET (EN/RST), release BOOT,\n"
             "     then press Enter to try again. Also try another USB cable\n"
             "     (some cables are charge-only) or the board's other USB port.")


def step(n, text):
    print(f"\n[{n}/7] {text}")


def ask(prompt, default, assume_yes):
    if assume_yes:
        return default
    answer = input(f"{prompt} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not answer else answer.startswith("y")


def esptool(port, *args, baud="460800", capture=True):
    cmd = [sys.executable, ESPTOOL, "--port", port, "--baud", baud, *args]
    return subprocess.run(cmd, capture_output=capture, text=True)


# -- 1. companion app ---------------------------------------------------
def close_app():
    ps = ("(Get-Process '%s' -ErrorAction SilentlyContinue | "
          "Select-Object -First 1).Path" % APP_PROC)
    path = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                          capture_output=True, text=True).stdout.strip()
    if path:
        subprocess.run(["taskkill", "/IM", APP_PROC + ".exe", "/F"],
                       capture_output=True)
        time.sleep(1)
        print(f"  closed the companion app ({path})")
    else:
        print("  companion app not running")
    return path or None


# -- 2. port ------------------------------------------------------------
def pick_port(requested, assume_yes):
    if requested:
        return requested
    while True:
        ports = [p for p in serial.tools.list_ports.comports()
                 if p.vid in USB_IDS]
        if len(ports) == 1:
            p = ports[0]
            print(f"  found {p.device}  ({USB_IDS[p.vid]}: {p.description})")
            return p.device
        if len(ports) > 1:
            for i, p in enumerate(ports, 1):
                print(f"  {i}. {p.device}  ({USB_IDS[p.vid]}: {p.description})")
            if assume_yes:
                sys.exit("  several boards found - run again with --port COMx")
            choice = input("  Which one? number: ").strip()
            if choice.isdigit() and 1 <= int(choice) <= len(ports):
                return ports[int(choice) - 1].device
            continue
        print("  no ESP32 board found on USB.")
        print(BOOT_HELP)
        if assume_yes:
            sys.exit(1)
        input()


# -- 3. chip ------------------------------------------------------------
def read_chip(port, assume_yes):
    while True:
        r = esptool(port, "flash_id")
        out = r.stdout + r.stderr
        if r.returncode == 0:
            break
        if "Access is denied" in out or "PermissionError" in out:
            print(f"  {port} is busy - close Arduino IDE / serial monitors.")
        else:
            print("  could not talk to the board's bootloader.")
        print(BOOT_HELP)
        if assume_yes:
            sys.exit(1)
        input()

    def find(pattern):
        m = re.search(pattern, out)
        return m.group(1).strip() if m else ""

    info = {
        "chip": find(r"Chip is (.+)"),
        "features": find(r"Features: (.+)"),
        "mac": find(r"MAC: ([0-9a-f:]+)"),
        "flash": find(r"Detected flash size: (\S+)"),
        "flash_type": find(r"Flash type set in eFuse: (\w+)"),
    }
    psram = re.search(r"Embedded PSRAM (\d+)MB", info["features"])
    info["psram_mb"] = int(psram.group(1)) if psram else 0
    return info


def board_options(info):
    """platformio board options that match this module variant."""
    if info["flash_type"] == "octal":
        memory = "opi_opi"
    elif info["psram_mb"] >= 8:
        memory = "qio_opi"           # S3R8: octal PSRAM in the package
    else:
        memory = "qio_qspi"          # S3R2 (quad PSRAM) or no PSRAM
    return {"board_build.flash_size": info["flash"] or "4MB",
            "board_build.arduino.memory_type": memory}


def variant_conf(options):
    """Temp copy of platformio.ini with the variant options; None if the
    project file already matches."""
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    cfg.read(FW_INI, encoding="utf-8")
    env = next(s for s in cfg.sections() if s.startswith("env:"))
    if all(cfg[env].get(k) == v for k, v in options.items()):
        return None
    for k, v in options.items():
        cfg[env][k] = v
    path = os.path.join(FW_DIR, ".pio", "flash_variant.ini")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        cfg.write(f)
    return path


# -- 4. backup ----------------------------------------------------------
def backup(port, info):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    end = 0x400000
    tmp = os.path.join(BACKUP_DIR, "_parttable.tmp")
    if esptool(port, "read_flash", "0x8000", "0xC00", tmp).returncode == 0:
        data = open(tmp, "rb").read()
        ends = []
        for i in range(0, len(data), 32):
            if data[i:i + 2] != b"\xaa\x50":
                break
            off, size = struct.unpack_from("<II", data, i + 4)
            ends.append(off + size)
        if ends:
            end = max(ends)
        os.remove(tmp)
    flash_bytes = int(info["flash"][:-2]) * 1024 * 1024 if info["flash"].endswith("MB") else end
    end = min(end, flash_bytes)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    path = os.path.join(BACKUP_DIR,
                        f"backup_{info['mac'].replace(':', '')}_{stamp}.bin")
    print(f"  reading {end // 1024} KB (takes about {end // 80000 + 5} s)...")
    r = esptool(port, "read_flash", "0x0", hex(end), path, baud="921600")
    if r.returncode != 0:
        print("  backup failed:\n" + (r.stdout + r.stderr)[-600:])
        return None
    print(f"  saved {path}")
    print(f"  restore later with:\n    python \"{ESPTOOL}\" --port {port} "
          f"write_flash 0x0 \"{path}\"")
    return path


# -- 5. build + upload ------------------------------------------------
def upload(port, conf):
    cmd = [PIO, "run", "-d", FW_DIR, "-t", "upload", "--upload-port", port]
    if conf:
        cmd += ["-c", conf]
    return subprocess.run(cmd).returncode == 0


# -- 6. verify -----------------------------------------------------------
def verify(port, timeout=30):
    deadline = time.time() + timeout
    ser = None
    while ser is None and time.time() < deadline:
        try:
            ser = serial.Serial()
            ser.port, ser.baudrate, ser.timeout = port, 115200, 0.5
            ser.dtr = ser.rts = False        # don't reset the board on open
            ser.open()
        except serial.SerialException:
            ser = None
            time.sleep(0.5)
    info = {}
    if ser is None:
        return info
    asked = 0.0
    with ser:
        while time.time() < deadline:
            if time.time() - asked > 2:
                ser.write(b"VERSION?\nIP?\n")
                asked = time.time()
            line = ser.readline().decode(errors="ignore").strip()
            if line.startswith("VERSION:"):
                info["version"] = line[8:]
            elif line.startswith("IP:"):
                info["ip"] = line[3:]
            elif line.startswith("WIFI:"):
                info["wifi"] = line[5:]
            if info.get("version") and info.get("ip", "0.0.0.0") != "0.0.0.0":
                break
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", help="COM port, e.g. COM4 (default: auto-detect)")
    ap.add_argument("--no-backup", action="store_true",
                    help="skip backing up the board's current firmware")
    ap.add_argument("--yes", action="store_true", help="no questions")
    args = ap.parse_args()

    for path, what in ((PIO, "PlatformIO"), (ESPTOOL, "esptool")):
        if not os.path.exists(path):
            sys.exit(f"{what} not found at {path}\n"
                     "Install VS Code + the PlatformIO extension first.")

    print("NaMoha Stream Deck - firmware flasher")
    step(1, "Closing the companion app")
    app_path = close_app()

    step(2, "Finding the board")
    port = pick_port(args.port, args.yes)

    step(3, "Checking the chip")
    info = read_chip(port, args.yes)
    print(f"  {info['chip']} | flash {info['flash']} ({info['flash_type']}) | "
          f"PSRAM {info['psram_mb'] or 'none'}{'MB' if info['psram_mb'] else ''} | MAC {info['mac']}")
    if not info["chip"].startswith("ESP32-S3"):
        sys.exit("  This firmware is for ESP32-S3 boards only (its key pins "
                 "GPIO15-18 and the RGB LED do not exist on this chip).")
    options = board_options(info)
    conf = variant_conf(options)
    if conf:
        print(f"  not an N16R8 - building with {options}")

    step(4, "Backing up the board's current firmware")
    if args.no_backup or not ask("  Back it up first?", True, args.yes):
        print("  skipped")
    else:
        backup(port, info)

    step(5, "Building and uploading the firmware")
    while not upload(port, conf):
        print("  upload failed.")
        print(BOOT_HELP)
        if args.yes:
            sys.exit(1)
        input()

    step(6, "Checking that the deck boots")
    dev = verify(port)
    if dev.get("version"):
        print(f"  firmware {dev['version']} is running")
        if dev.get("ip", "0.0.0.0") != "0.0.0.0":
            print(f"  WiFi connected - IP {dev['ip']} (use it for OTA updates)")
        else:
            print("  WiFi not connected yet - check the WiFi name/password in "
                  "firmware\\src\\main.cpp (2.4 GHz network)")
    else:
        print("  no reply from the deck. Press RESET on the board; if it still "
              "says nothing, open a serial monitor at 115200 to see why.")

    step(7, "Starting the companion app")
    if app_path:
        os.startfile(app_path)
        print(f"  started {app_path}")
    else:
        print("  it was not running - start it from the Start Menu when ready")

    print("\nDone. Press the keys - the matching cards should flash in the app.")


if __name__ == "__main__":
    main()
