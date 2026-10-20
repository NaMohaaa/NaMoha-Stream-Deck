#!/usr/bin/env python3
"""
NaMoha Stream Deck - Companion App v4.0
=======================================
Desktop companion for a 9-key ESP32-S3 macro pad.

The device sends "KEY1".."KEY9" (and "KEYn:LONG") lines over USB serial;
this app maps each key to an action.

New in 4.0
----------
* System tray - close to tray, background operation
* OBS Studio integration (WebSocket v5): record/stream/replay/scenes/mute
* Multi-action buttons - one key runs a sequence of steps with waits
* Long-press and double-press actions per key
* Drag one key card onto another to swap them; per-key icon picker
* Per-app auto profiles - active window switches the profile
* Firmware tools - version check, restart, OTA update over WiFi
* Theme system - Dark, AMOLED, Hacker, Purple, Light, Custom
* Safe mode - physical keys only flash/log, nothing executes

Dependencies: pyserial; optional: pystray+Pillow (tray),
websocket-client (OBS).
"""

import os
import sys
import json
import time
import copy
import math
import queue
import ctypes
import random
import shutil
import socket
import struct
import base64
import hashlib
import binascii
import winreg
import threading
import subprocess
import webbrowser
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk, filedialog, messagebox, colorchooser

try:
    import serial
    import serial.tools.list_ports
    SERIAL_OK = True
except ImportError:
    SERIAL_OK = False

try:
    import pystray
    from PIL import Image, ImageDraw
    TRAY_OK = True
except ImportError:
    TRAY_OK = False

try:
    import websocket  # websocket-client
    WEBSOCKET_OK = True
except ImportError:
    WEBSOCKET_OK = False

APP_NAME = "NaMoha Stream Deck"
APP_VERSION = "4.1"
KEY_COUNT = 9
GRID_COLS = 3
CREATE_NO_WINDOW = 0x08000000
DOUBLE_PRESS_MS = 400          # window to wait for a second press

# ---------------------------------------------------------------------------
# Themes
# ---------------------------------------------------------------------------
THEMES = {
    "Dark": {
        "bg": "#0d1117", "bg_alt": "#010409", "card": "#161b22",
        "border": "#30363d", "border_hi": "#4c566a", "btn": "#21262d",
        "btn_hover": "#30363d", "text": "#e6edf3", "subtext": "#8b949e",
        "accent": "#00e5a0", "accent_fg": "#00120b", "accent_hover": "#33ffbb",
        "accent2": "#58a6ff", "danger": "#f85149", "warn": "#d29922",
        "particles": ["#1d7a61", "#1b5f8a", "#2f8f74", "#3b3f75"],
        "lines": ["#20544a", "#1a423c", "#15332f", "#112824"],
        "stars": ["#1c2a3f", "#27405f", "#3c639b", "#58a6ff", "#9ecbff"],
        "matrix": ["#0f4d33", "#15855a", "#00e5a0"],
    },
    "AMOLED Black": {
        "bg": "#000000", "bg_alt": "#000000", "card": "#0a0a0a",
        "border": "#222222", "border_hi": "#3c3c3c", "btn": "#161616",
        "btn_hover": "#262626", "text": "#f2f2f2", "subtext": "#8a8a8a",
        "accent": "#00e5a0", "accent_fg": "#00120b", "accent_hover": "#33ffbb",
        "accent2": "#4da3ff", "danger": "#ff4d4d", "warn": "#e0a020",
        "particles": ["#114d3d", "#123b57", "#1d5c4a", "#26264c"],
        "lines": ["#123328", "#0e2820", "#0a1e18", "#071512"],
        "stars": ["#141d2c", "#1d3048", "#2e4d78", "#4da3ff", "#8fc4ff"],
        "matrix": ["#0a3d28", "#0f6a46", "#00e5a0"],
    },
    "Hacker Green": {
        "bg": "#020a02", "bg_alt": "#000500", "card": "#06140a",
        "border": "#0f3a1c", "border_hi": "#1d6b34", "btn": "#0a2412",
        "btn_hover": "#124a22", "text": "#4dff6f", "subtext": "#1f9e3f",
        "accent": "#00ff41", "accent_fg": "#001505", "accent_hover": "#66ff8f",
        "accent2": "#22cc55", "danger": "#ff3333", "warn": "#c9c92a",
        "particles": ["#0c521e", "#0f6a26", "#0a3d17", "#12812d"],
        "lines": ["#0b3d18", "#082f12", "#06230d", "#041a09"],
        "stars": ["#0a2f12", "#0f4a1c", "#17762c", "#22cc55", "#66ff8f"],
        "matrix": ["#0a521c", "#12a338", "#00ff41"],
    },
    "Purple Pink": {
        "bg": "#16101f", "bg_alt": "#0d0813", "card": "#211730",
        "border": "#3b2b52", "border_hi": "#5c4580", "btn": "#2c1f40",
        "btn_hover": "#3d2c59", "text": "#f0e6fa", "subtext": "#9b8ab3",
        "accent": "#ff5fa2", "accent_fg": "#23000f", "accent_hover": "#ff8abc",
        "accent2": "#bc8cff", "danger": "#ff5252", "warn": "#e0b040",
        "particles": ["#6b2f57", "#4a2f7a", "#803a68", "#3a3a8a"],
        "lines": ["#4a2342", "#3a1c34", "#2c1527", "#20101d"],
        "stars": ["#2c2040", "#443060", "#6a4a94", "#bc8cff", "#ddc2ff"],
        "matrix": ["#5c2447", "#94356f", "#ff5fa2"],
    },
    "Light": {
        "bg": "#f2f4f8", "bg_alt": "#ffffff", "card": "#ffffff",
        "border": "#d0d7de", "border_hi": "#9aa4b2", "btn": "#e4e9ef",
        "btn_hover": "#d0d7de", "text": "#1f2328", "subtext": "#59636e",
        "accent": "#00a374", "accent_fg": "#ffffff", "accent_hover": "#00c98f",
        "accent2": "#0969da", "danger": "#d1242f", "warn": "#9a6700",
        "particles": ["#9fd8c5", "#a8c8ea", "#8fd0ba", "#b8b8e8"],
        "lines": ["#c2e3d6", "#cfe9df", "#dbf0e8", "#e8f6f0"],
        "stars": ["#d8e2ee", "#bcd0e8", "#94b8e0", "#5a94d8", "#2a74c8"],
        "matrix": ["#a8dcc6", "#5cc49a", "#00a374"],
    },
}
THEME_ORDER = ["Dark", "AMOLED Black", "Hacker Green", "Purple Pink",
               "Light", "Custom"]
CUSTOM_BASE = "Dark"   # custom theme starts from Dark and overrides colors

FONT_FAMILY = "Segoe UI"

KEY_COLORS = ["#00e5a0", "#58a6ff", "#bc8cff", "#ff7eb6", "#ffa657",
              "#f2cc60", "#f85149", "#39d2c0", "#7ee787"]

# module-level palette globals - set by apply_theme() before UI is built
COLOR_BG = COLOR_BG_ALT = COLOR_CARD = COLOR_BORDER = COLOR_BORDER_HI = ""
COLOR_BTN = COLOR_BTN_HOVER = COLOR_TEXT = COLOR_SUBTEXT = ""
COLOR_ACCENT = COLOR_ACCENT_FG = COLOR_ACCENT_HOVER = COLOR_ACCENT_2 = ""
COLOR_DANGER = COLOR_WARN = ""
PARTICLE_SHADES = LINE_SHADES = STAR_SHADES = MATRIX_SHADES = []


def apply_theme(name, custom_colors=None):
    """Set the module palette globals from a theme definition."""
    theme = dict(THEMES.get(name if name != "Custom" else CUSTOM_BASE,
                            THEMES["Dark"]))
    if name == "Custom" and isinstance(custom_colors, dict):
        for k, v in custom_colors.items():
            if isinstance(v, str) and v.startswith("#") and len(v) == 7:
                theme[k] = v
    globals().update(
        COLOR_BG=theme["bg"], COLOR_BG_ALT=theme["bg_alt"],
        COLOR_CARD=theme["card"], COLOR_BORDER=theme["border"],
        COLOR_BORDER_HI=theme["border_hi"], COLOR_BTN=theme["btn"],
        COLOR_BTN_HOVER=theme["btn_hover"], COLOR_TEXT=theme["text"],
        COLOR_SUBTEXT=theme["subtext"], COLOR_ACCENT=theme["accent"],
        COLOR_ACCENT_FG=theme["accent_fg"],
        COLOR_ACCENT_HOVER=theme["accent_hover"],
        COLOR_ACCENT_2=theme["accent2"], COLOR_DANGER=theme["danger"],
        COLOR_WARN=theme["warn"], PARTICLE_SHADES=theme["particles"],
        LINE_SHADES=theme["lines"], STAR_SHADES=theme["stars"],
        MATRIX_SHADES=theme["matrix"])


apply_theme("Dark")

CUSTOM_COLOR_FIELDS = [("bg", "Background"), ("card", "Cards"),
                       ("accent", "Accent"), ("text", "Text"),
                       ("subtext", "Secondary text"), ("border", "Borders")]


def hex_to_rgb(h):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c))) for c in rgb)


def blend(c1, c2, t):
    """Interpolate two hex colors, t in [0,1]."""
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return rgb_to_hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


# ---------------------------------------------------------------------------
# Action types
# ---------------------------------------------------------------------------
TYPE_ORDER = ["path", "folder", "url", "command", "hotkey", "text",
              "media", "system", "obs", "multi"]

TYPES = {
    "path":    {"label": "App / File",     "icon": "🚀",
                "hint": "Full path to a program or any file. %ENV% variables work."},
    "folder":  {"label": "Folder",         "icon": "📁",
                "hint": "Folder that opens in File Explorer."},
    "url":     {"label": "Website / Link", "icon": "🔗",
                "hint": "https://example.com - app links like steam://open/main work too."},
    "command": {"label": "Shell Command",  "icon": "⚡",
                "hint": "Runs in a shell, e.g.  \"C:\\Tools\\app.exe\" --flag"},
    "hotkey":  {"label": "Hotkey",         "icon": "⌨",
                "hint": "Keys joined with +  e.g.  ctrl+shift+m,  win+d,  f13"},
    "text":    {"label": "Type Text",      "icon": "📝",
                "hint": "Typed into whichever window has focus."},
    "media":   {"label": "Media Control",  "icon": "🎵",
                "hint": "System-wide media key - works with Spotify, YouTube, etc."},
    "system":  {"label": "System Action",  "icon": "⚙",
                "hint": "Windows action such as locking the screen."},
    "obs":     {"label": "OBS Control",    "icon": "🎬",
                "hint": "Needs OBS with WebSocket enabled (Tools > WebSocket Server "
                        "Settings) and connection details set in Settings."},
    "multi":   {"label": "Multi-Action",   "icon": "🧩",
                "hint": "Runs several steps in order. Add a wait after any step."},
}
LABEL_TO_TYPE = {v["label"]: k for k, v in TYPES.items()}

MEDIA_ACTIONS = {
    "Play / Pause": 0xB3, "Next Track": 0xB0, "Previous Track": 0xB1,
    "Stop": 0xB2, "Volume Up": 0xAF, "Volume Down": 0xAE,
    "Mute / Unmute": 0xAD,
}

SYSTEM_ACTIONS = ["Lock Screen", "Show Desktop", "Task Manager",
                  "Screenshot (Snip)", "File Explorer", "Windows Settings",
                  "Empty Recycle Bin", "Sleep", "Sign Out", "Restart",
                  "Shut Down"]

# OBS commands: label -> needs a parameter?
OBS_COMMANDS = {
    "Start Recording":     False,
    "Stop Recording":      False,
    "Toggle Recording":    False,
    "Start Streaming":     False,
    "Stop Streaming":      False,
    "Toggle Streaming":    False,
    "Save Replay Buffer":  False,
    "Switch Scene":        True,    # param = scene name
    "Toggle Mic Mute":     False,
    "Toggle Desktop Mute": False,
}

KEY_ICONS = ["🚀", "🎮", "🎬", "🎥", "📷", "🎵", "🎧", "🎤", "🔊", "🔇",
             "💬", "🌐", "📁", "🔗", "⚡", "⌨", "📝", "🖥", "💻", "🕹",
             "🎯", "🎲", "📺", "💾", "🔧", "⚙", "🔒", "🔑", "🛡", "🔥",
             "⭐", "✨", "❤", "💜", "💙", "💚", "🔴", "🟢", "🔌", "🧩"]


def get_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()


def get_config_path():
    """Portable/dev mode: config next to the exe or script if one exists
    there. Installed mode (frozen exe, no local config): use
    %APPDATA%\\NaMoha StreamDeck so Program Files stays read-only."""
    local = os.path.join(BASE_DIR, "streamdeck_config.json")
    if os.path.exists(local) or not getattr(sys, "frozen", False):
        return local
    appdata = os.path.join(os.environ.get("APPDATA", BASE_DIR),
                           "NaMoha StreamDeck")
    try:
        os.makedirs(appdata, exist_ok=True)
    except OSError:
        return local
    return os.path.join(appdata, "streamdeck_config.json")


CONFIG_FILE = get_config_path()

# ---------------------------------------------------------------------------
# Windows keyboard input (stdlib ctypes)
# ---------------------------------------------------------------------------
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1
ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR))


class _INPUTUNION(ctypes.Union):
    _fields_ = (("ki", KEYBDINPUT), ("padding", ctypes.c_ubyte * 32))


class INPUT(ctypes.Structure):
    _fields_ = (("type", wintypes.DWORD), ("union", _INPUTUNION))


def _send_unicode_event(scan, flags):
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.union.ki = KEYBDINPUT(0, scan, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def type_text(text):
    for ch in text:
        if ch == "\n":
            tap_vk(0x0D)
            continue
        enc = ch.encode("utf-16-le")
        for i in range(0, len(enc), 2):
            scan = int.from_bytes(enc[i:i + 2], "little")
            _send_unicode_event(scan, KEYEVENTF_UNICODE)
            _send_unicode_event(scan, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)
        time.sleep(0.004)


VK_CODES = {
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10,
    "win": 0x5B, "windows": 0x5B, "cmd": 0x5B, "super": 0x5B,
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "tab": 0x09, "space": 0x20, "backspace": 0x08,
    "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pgup": 0x21,
    "pagedown": 0x22, "pgdn": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "printscreen": 0x2C, "prtsc": 0x2C, "capslock": 0x14,
    "numlock": 0x90, "pause": 0x13, "menu": 0x5D, "apps": 0x5D,
}
for _i in range(1, 25):
    VK_CODES[f"f{_i}"] = 0x70 + _i - 1


def _key_down(vk):
    user32.keybd_event(vk, 0, 0, 0)


def _key_up(vk):
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def tap_vk(vk):
    _key_down(vk)
    time.sleep(0.03)
    _key_up(vk)


def press_hotkey(combo):
    parts = [p for p in combo.lower().replace(" ", "").split("+") if p]
    if not parts:
        raise ValueError("Empty hotkey")
    vks = []
    for p in parts:
        if p in VK_CODES:
            vks.append(VK_CODES[p])
        elif len(p) == 1:
            res = user32.VkKeyScanW(ord(p))
            if res == -1:
                raise ValueError(f"Cannot map key: {p}")
            vks.append(res & 0xFF)
        else:
            raise ValueError(f"Unknown key name: {p}")
    for vk in vks:
        _key_down(vk)
        time.sleep(0.02)
    for vk in reversed(vks):
        _key_up(vk)
        time.sleep(0.02)


def run_system_action(label):
    if label == "Lock Screen":
        user32.LockWorkStation()
    elif label == "Show Desktop":
        press_hotkey("win+d")
    elif label == "Task Manager":
        press_hotkey("ctrl+shift+esc")
    elif label == "Screenshot (Snip)":
        press_hotkey("win+shift+s")
    elif label == "File Explorer":
        subprocess.Popen(["explorer.exe"])
    elif label == "Windows Settings":
        os.startfile("ms-settings:")
    elif label == "Empty Recycle Bin":
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)
    elif label == "Sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState",
                          "0,1,0"], creationflags=CREATE_NO_WINDOW)
    elif label == "Sign Out":
        subprocess.Popen(["shutdown", "/l"], creationflags=CREATE_NO_WINDOW)
    elif label == "Restart":
        subprocess.Popen(["shutdown", "/r", "/t", "0"],
                         creationflags=CREATE_NO_WINDOW)
    elif label == "Shut Down":
        subprocess.Popen(["shutdown", "/s", "/t", "0"],
                         creationflags=CREATE_NO_WINDOW)
    else:
        raise ValueError(f"Unknown system action: {label}")


def get_foreground_process():
    """Name of the exe that owns the foreground window, e.g. 'obs64.exe'."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,
                                  False, pid.value)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf,
                                               ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(handle)
    return ""


def _powershell_json(script, timeout=25):
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=timeout,
            creationflags=CREATE_NO_WINDOW).stdout.strip()
        return json.loads(out) if out else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def detect_wake_adapter():
    """This PC's network adapter for Wake-on-LAN - the connected wired one
    if there is one. Returns {name, desc, mac 'AA:BB:..', wired} or None."""
    data = _powershell_json(
        "Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | "
        "Select-Object Name, InterfaceDescription, MacAddress, "
        "PhysicalMediaType | ConvertTo-Json -Compress")
    if not data:
        return None
    if isinstance(data, dict):
        data = [data]
    wired = [a for a in data if "802.3" in str(a.get("PhysicalMediaType"))]
    pick = (wired or data)[0]
    mac = str(pick.get("MacAddress") or "").replace("-", ":").upper()
    if len(mac) != 17:
        return None
    return {"name": pick.get("Name") or "",
            "desc": pick.get("InterfaceDescription") or "",
            "mac": mac, "wired": bool(wired)}


def wake_readiness(adapter):
    """Windows-side Wake-on-LAN checks for the adapter -> list of warnings.
    (BIOS settings can't be checked from Windows.)"""
    name = adapter["name"].replace("'", "''")
    info = _powershell_json(
        f"$p = Get-NetAdapterAdvancedProperty -Name '{name}' "
        "-RegistryKeyword '*WakeOnMagicPacket' -ErrorAction SilentlyContinue; "
        "$f = (Get-ItemProperty 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\"
        "Session Manager\\Power' -ErrorAction SilentlyContinue).HiberbootEnabled; "
        "[pscustomobject]@{ magic = ($p.RegistryValue -join ''); fast = $f; "
        "armed = ((powercfg /devicequery wake_armed) -join '|') } | "
        "ConvertTo-Json -Compress") or {}
    warnings = []
    if not adapter["wired"]:
        warnings.append("no Ethernet cable connected - most PCs can only be "
                        "turned on over a wired connection")
    if str(info.get("magic", "")) == "0":
        warnings.append("'Wake on Magic Packet' is disabled for this network "
                        "adapter (Device Manager > adapter > Advanced)")
    armed = info.get("armed")
    if armed is not None and adapter["desc"] and adapter["desc"] not in str(armed):
        warnings.append("this network adapter is not allowed to wake the PC "
                        "(Device Manager > adapter > Power Management)")
    if info.get("fast") == 1:
        warnings.append("Windows Fast Startup is on - if power-on fails, turn "
                        "it off (Power Options > Choose what the power buttons do)")
    return warnings


# ---------------------------------------------------------------------------
# Autostart with Windows (registry)
# ---------------------------------------------------------------------------
AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "ESP32StreamDeck"


def get_autostart_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" "{os.path.abspath(__file__)}"'


def is_autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as k:
            winreg.QueryValueEx(k, APP_REG_NAME)
        return True
    except OSError:
        return False


def set_autostart(enabled):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0,
                            winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, APP_REG_NAME, 0, winreg.REG_SZ,
                                  get_autostart_command())
            else:
                try:
                    winreg.DeleteValue(k, APP_REG_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# Config model (v4)
# ---------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    "port": "auto",
    "baud": 115200,
    "reconnect_delay": 2,
    "animation": "Particles",
    "animation_speed": 1.0,
    "auto_save": True,
    "always_on_top": False,
    "log_autoscroll": True,
    "theme": "Dark",
    "custom_colors": {},
    "tray_on_close": True,
    "start_minimized": False,
    "obs_enabled": False,
    "obs_host": "localhost",
    "obs_port": 4455,
    "obs_password": "",
    "obs_mic": "Mic/Aux",
    "obs_desktop": "Desktop Audio",
    "auto_profiles_enabled": False,
    "auto_profile_rules": [],   # [{"process": "obs64.exe", "profile": "OBS"}]
    "wake_this_pc": True,       # KEY8 power-on wakes the PC the deck is on
}


def normalize_step(s):
    e = {"type": "path", "value": "", "param": "", "wait_ms": 0,
         "admin": False}
    if isinstance(s, dict):
        for f in list(e):
            if f in s:
                e[f] = s[f]
    if e["type"] not in TYPES or e["type"] == "multi":
        e["type"] = "path"
    try:
        e["wait_ms"] = max(0, int(e["wait_ms"]))
    except (TypeError, ValueError):
        e["wait_ms"] = 0
    e["value"] = str(e["value"])
    e["param"] = str(e["param"])
    e["admin"] = bool(e["admin"])
    return e


def normalize_subaction(a):
    """Long-press / double-press action: None means 'not configured'."""
    if not isinstance(a, dict):
        return None
    e = {"type": "path", "value": "", "param": "", "delay_ms": 0,
         "admin": False, "steps": []}
    for f in list(e):
        if f in a:
            e[f] = a[f]
    if e["type"] not in TYPES:
        return None
    try:
        e["delay_ms"] = max(0, int(e["delay_ms"]))
    except (TypeError, ValueError):
        e["delay_ms"] = 0
    e["value"] = str(e["value"])
    e["param"] = str(e["param"])
    e["admin"] = bool(e["admin"])
    e["steps"] = [normalize_step(s) for s in e.get("steps") or []]
    if not e["value"] and not e["steps"]:
        return None
    return e


def normalize_key(entry, idx=1):
    e = {"name": "", "icon": "", "type": "path", "value": "", "param": "",
         "enabled": True, "color": KEY_COLORS[(idx - 1) % len(KEY_COLORS)],
         "delay_ms": 0, "admin": False, "steps": [], "long": None,
         "double": None}
    if isinstance(entry, dict):
        for f in list(e):
            if f in entry:
                e[f] = entry[f]
    if e["type"] not in TYPES:
        e["type"] = "path"
    try:
        e["delay_ms"] = max(0, int(e["delay_ms"]))
    except (TypeError, ValueError):
        e["delay_ms"] = 0
    e["enabled"] = bool(e["enabled"])
    e["admin"] = bool(e["admin"])
    for f in ("name", "icon", "value", "param"):
        if not isinstance(e[f], str):
            e[f] = str(e[f])
    e["steps"] = [normalize_step(s) for s in e.get("steps") or []]
    e["long"] = normalize_subaction(e.get("long"))
    e["double"] = normalize_subaction(e.get("double"))
    return e


def normalize_profile(p):
    if not isinstance(p, dict):
        p = {}
    return {f"KEY{i}": normalize_key(p.get(f"KEY{i}", {}), i)
            for i in range(1, KEY_COUNT + 1)}


def blank_profile():
    return normalize_profile({})


def factory_profile():
    base = {
        1: ("Discord", "command",
            r'"%LOCALAPPDATA%\Discord\Update.exe" --processStart Discord.exe'),
        2: ("OBS", "path", r"C:\Program Files\obs-studio\bin\64bit\obs64.exe"),
        3: ("Comet", "path", r"C:\Path\To\Comet.exe"),
        4: ("SoundCloud", "url", "https://soundcloud.com"),
        5: ("MovieBoxPro", "url", "https://www.movieboxpro.app"),
        6: ("Steam", "url", "steam://open/main"),
        7: ("Battle.net", "path",
            r"C:\Program Files (x86)\Battle.net\Battle.net Launcher.exe"),
        8: ("PC Power", "system", "Shut Down"),
        9: ("", "path", ""),
    }
    prof = {}
    for i in range(1, KEY_COUNT + 1):
        name, t, v = base[i]
        prof[f"KEY{i}"] = normalize_key({"name": name, "type": t, "value": v}, i)
    return prof


def factory_config():
    return {"version": 4, "active_profile": "Default",
            "settings": dict(DEFAULT_SETTINGS),
            "profiles": {"Default": factory_profile()}}


def action_is_configured(a):
    if not a:
        return False
    if a.get("type") == "multi":
        return bool(a.get("steps"))
    return bool((a.get("value") or "").strip())


# ---------------------------------------------------------------------------
# Small UI helpers
# ---------------------------------------------------------------------------
class Tooltip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")

    def show(self, _event=None):
        if self.tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 6
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg=COLOR_CARD, fg=COLOR_TEXT,
                 font=(FONT_FAMILY, 9), padx=8, pady=4,
                 relief="solid", borderwidth=1).pack()

    def hide(self, _event=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


def make_button(parent, text, command, kind="default", small=False):
    palette = {
        "default": (COLOR_BTN, COLOR_TEXT, COLOR_BTN_HOVER),
        "accent":  (COLOR_ACCENT, COLOR_ACCENT_FG, COLOR_ACCENT_HOVER),
        "danger":  ("#b62324", "#ffffff", COLOR_DANGER),
        "ghost":   (COLOR_BG, COLOR_SUBTEXT, COLOR_BTN),
    }
    bg, fg, hover = palette.get(kind, palette["default"])
    btn = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                    activebackground=hover, activeforeground=fg,
                    relief="flat", font=(FONT_FAMILY, 9 if small else 10),
                    cursor="hand2", padx=10 if small else 14,
                    pady=4 if small else 6, borderwidth=0)
    btn.bind("<Enter>", lambda _e: btn.configure(bg=hover), add="+")
    btn.bind("<Leave>", lambda _e: btn.configure(bg=bg), add="+")
    return btn


def dark_entry(parent, var, size=10, bold=False, width=None):
    return tk.Entry(parent, textvariable=var, bg=COLOR_BG_ALT, fg=COLOR_TEXT,
                    insertbackground=COLOR_ACCENT, relief="flat",
                    font=(FONT_FAMILY, size, "bold" if bold else "normal"),
                    highlightthickness=1, highlightbackground=COLOR_BORDER,
                    highlightcolor=COLOR_ACCENT,
                    **({"width": width} if width else {}))


def dark_check(parent, text, var, command=None, bg=None):
    bg = bg or COLOR_CARD
    return tk.Checkbutton(parent, text=text, variable=var, command=command,
                          bg=bg, fg=COLOR_TEXT, activebackground=bg,
                          activeforeground=COLOR_TEXT,
                          selectcolor=COLOR_BG_ALT, font=(FONT_FAMILY, 9),
                          anchor="w", cursor="hand2", highlightthickness=0)


def dark_spinbox(parent, var, frm, to, increment=1, width=7, bg=None):
    return tk.Spinbox(parent, from_=frm, to=to, increment=increment,
                      textvariable=var, width=width, bg=COLOR_BG_ALT,
                      fg=COLOR_TEXT, buttonbackground=COLOR_BTN,
                      insertbackground=COLOR_ACCENT, relief="flat",
                      font=(FONT_FAMILY, 9), highlightthickness=1,
                      highlightbackground=COLOR_BORDER,
                      highlightcolor=COLOR_ACCENT)


# ---------------------------------------------------------------------------
# Animated background engine
# ---------------------------------------------------------------------------
class BackgroundFX:
    MODES = ["Off", "Particles", "Starfield", "Waves", "Matrix Rain"]

    def __init__(self, canvas):
        self.canvas = canvas
        self.mode = "Particles"
        self.speed = 1.0
        self.t = 0.0
        self.dots = []
        self.lines = []
        self.waves = []
        self._size = (0, 0)

    def set_mode(self, mode):
        self.mode = mode if mode in self.MODES else "Off"
        self.rebuild()

    def resize(self):
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w < 40 or h < 40:
            return
        if abs(w - self._size[0]) > 50 or abs(h - self._size[1]) > 50:
            self._size = (w, h)
            self.rebuild()

    def clear(self):
        self.canvas.delete("fx")
        self.dots, self.lines, self.waves = [], [], []

    def rebuild(self):
        self.clear()
        w, h = self._size
        if w < 40 or self.mode == "Off":
            return
        c = self.canvas
        if self.mode == "Particles":
            for _ in range(46):
                x, y = random.uniform(0, w), random.uniform(0, h)
                vx, vy = random.uniform(-0.55, 0.55), random.uniform(-0.45, 0.45)
                r = random.uniform(1.4, 3.2)
                item = c.create_oval(x - r, y - r, x + r, y + r,
                                     fill=random.choice(PARTICLE_SHADES),
                                     outline="", tags="fx")
                self.dots.append([x, y, vx, vy, r, item])
            for _ in range(70):
                item = c.create_line(0, 0, 0, 0, fill=LINE_SHADES[0],
                                     state="hidden", tags="fx")
                self.lines.append(item)
        elif self.mode == "Starfield":
            for _ in range(90):
                x, y = random.uniform(0, w), random.uniform(0, h)
                phase = random.uniform(0, math.tau)
                tw = random.uniform(0.6, 2.2)
                drift = random.uniform(0.05, 0.35)
                r = random.uniform(0.8, 1.9)
                item = c.create_oval(x - r, y - r, x + r, y + r,
                                     fill=STAR_SHADES[0], outline="", tags="fx")
                self.dots.append([x, y, phase, tw, drift, r, item])
        elif self.mode == "Waves":
            specs = [(0.70, 20, 0.011, 0.9), (0.78, 26, 0.008, -0.7),
                     (0.86, 18, 0.014, 1.2), (0.93, 12, 0.017, -1.0)]
            for i, (base_y, amp, k, spd) in enumerate(specs):
                item = c.create_line(0, 0, 0, 0,
                                     fill=LINE_SHADES[i % len(LINE_SHADES)],
                                     width=2, smooth=True, tags="fx")
                self.waves.append({"item": item, "base": base_y, "amp": amp,
                                   "k": k, "spd": spd})
        elif self.mode == "Matrix Rain":
            for cx in range(14, w, 26):
                y = random.uniform(-h, h)
                length = random.uniform(30, 90)
                vel = random.uniform(2.0, 6.0)
                shade = MATRIX_SHADES[min(2, int((vel - 2.0) / 1.5))]
                item = c.create_line(cx, y - length, cx, y, fill=shade,
                                     width=2, tags="fx")
                self.dots.append([cx, y, length, vel, item])
        c.tag_lower("fx")

    def tick(self):
        if self.mode == "Off":
            return
        w, h = self._size
        if w < 40:
            return
        c = self.canvas
        sp = self.speed
        self.t += 0.03 * sp

        if self.mode == "Particles":
            for d in self.dots:
                d[0] = (d[0] + d[2] * sp) % w
                d[1] = (d[1] + d[3] * sp) % h
                r = d[4]
                c.coords(d[5], d[0] - r, d[1] - r, d[0] + r, d[1] + r)
            li, maxd = 0, 125
            maxd2 = maxd * maxd
            n = len(self.dots)
            for i in range(n):
                xi, yi = self.dots[i][0], self.dots[i][1]
                for j in range(i + 1, n):
                    dx = xi - self.dots[j][0]
                    dy = yi - self.dots[j][1]
                    if abs(dx) > maxd or abs(dy) > maxd:
                        continue
                    d2 = dx * dx + dy * dy
                    if d2 < maxd2 and li < len(self.lines):
                        item = self.lines[li]
                        li += 1
                        shade = LINE_SHADES[min(int(d2 / maxd2 * len(LINE_SHADES)),
                                                len(LINE_SHADES) - 1)]
                        c.coords(item, xi, yi,
                                 self.dots[j][0], self.dots[j][1])
                        c.itemconfigure(item, state="normal", fill=shade)
            for k in range(li, len(self.lines)):
                c.itemconfigure(self.lines[k], state="hidden")

        elif self.mode == "Starfield":
            n_sh = len(STAR_SHADES) - 1
            for d in self.dots:
                d[0] = (d[0] + d[4] * sp) % w
                r = d[5]
                c.coords(d[6], d[0] - r, d[1] - r, d[0] + r, d[1] + r)
                idx = int((math.sin(self.t * d[3] + d[2]) + 1) / 2 * n_sh)
                c.itemconfigure(d[6], fill=STAR_SHADES[idx])

        elif self.mode == "Waves":
            for wv in self.waves:
                pts = []
                base_y = h * wv["base"]
                for x in range(0, w + 26, 26):
                    y = base_y + wv["amp"] * math.sin(wv["k"] * x
                                                      + self.t * wv["spd"] * 2)
                    pts.extend((x, y))
                c.coords(wv["item"], *pts)

        elif self.mode == "Matrix Rain":
            for d in self.dots:
                d[1] += d[3] * sp * 2.2
                if d[1] - d[2] > h:
                    d[1] = random.uniform(-300, -20)
                    d[2] = random.uniform(30, 90)
                    d[3] = random.uniform(2.0, 6.0)
                    c.itemconfigure(d[4], fill=MATRIX_SHADES[
                        min(2, int((d[3] - 2.0) / 1.5))])
                c.coords(d[4], d[0], d[1] - d[2], d[0], d[1])

    def ripple(self, x, y, color):
        item = self.canvas.create_oval(x, y, x, y, outline=color, width=3,
                                       tags="fx")

        def step(i=0):
            try:
                if i >= 14:
                    self.canvas.delete(item)
                    return
                r = 8 + i * 6
                self.canvas.coords(item, x - r, y - r, x + r, y + r)
                self.canvas.itemconfigure(item, width=max(1.0, 3 - i * 0.15))
                self.canvas.after(24, lambda: step(i + 1))
            except tk.TclError:
                pass

        step()


# ---------------------------------------------------------------------------
# OBS Studio WebSocket v5 client
# ---------------------------------------------------------------------------
class OBSClient:
    """Minimal obs-websocket v5 client (OBS 28+, Tools > WebSocket Server)."""

    def __init__(self, app):
        self.app = app
        self.ws = None
        self.identified = False
        self.lock = threading.Lock()
        self._req_n = 0
        self._stop = False
        self.record_active = False
        self.record_timecode = ""
        self.stream_active = False
        self.last_error = ""
        threading.Thread(target=self._manager, daemon=True).start()

    # -- connection management -------------------------------------------
    def enabled(self):
        return bool(self.app.settings.get("obs_enabled")) and WEBSOCKET_OK

    def close(self):
        self.identified = False
        if self.ws is not None:
            try:
                self.ws.close()
            except Exception:
                pass
            self.ws = None

    def stop(self):
        self._stop = True
        self.close()

    def _manager(self):
        was_connected = False
        while not self._stop:
            if self.enabled() and not self.identified:
                try:
                    self._connect()
                    self.app.log("OBS connected.", "ok")
                    was_connected = True
                except Exception as e:
                    self.last_error = str(e)
                    self.close()
            elif not self.enabled() and self.identified:
                self.close()
                was_connected = False
            if self.identified:
                try:
                    st = self.request("GetRecordStatus")
                    self.record_active = bool(st.get("outputActive"))
                    self.record_timecode = (st.get("outputTimecode") or "")[:8]
                    ss = self.request("GetStreamStatus")
                    self.stream_active = bool(ss.get("outputActive"))
                except Exception:
                    self.close()
                    self.record_active = False
                    self.stream_active = False
                    if was_connected:
                        self.app.log("OBS connection lost.", "warn")
                        was_connected = False
                self.app.ui_queue.put(("obs_status", None, None))
            time.sleep(3)

    def _connect(self):
        host = self.app.settings.get("obs_host", "localhost") or "localhost"
        port = int(self.app.settings.get("obs_port", 4455) or 4455)
        password = self.app.settings.get("obs_password", "")
        ws = websocket.WebSocket()
        ws.settimeout(4)
        ws.connect(f"ws://{host}:{port}")
        hello = json.loads(ws.recv())
        identify = {"op": 1, "d": {"rpcVersion": 1, "eventSubscriptions": 0}}
        auth = hello.get("d", {}).get("authentication")
        if auth:
            if not password:
                ws.close()
                raise RuntimeError("OBS WebSocket requires a password")
            secret = base64.b64encode(hashlib.sha256(
                (password + auth["salt"]).encode()).digest()).decode()
            response = base64.b64encode(hashlib.sha256(
                (secret + auth["challenge"]).encode()).digest()).decode()
            identify["d"]["authentication"] = response
        ws.send(json.dumps(identify))
        reply = json.loads(ws.recv())
        if reply.get("op") != 2:
            ws.close()
            raise RuntimeError("OBS identify failed (wrong password?)")
        self.ws = ws
        self.identified = True

    # -- requests -----------------------------------------------------------
    def request(self, req_type, data=None):
        with self.lock:
            if not self.identified or self.ws is None:
                raise RuntimeError("not connected to OBS")
            self._req_n += 1
            rid = f"r{self._req_n}"
            payload = {"op": 6, "d": {"requestType": req_type,
                                      "requestId": rid}}
            if data:
                payload["d"]["requestData"] = data
            self.ws.send(json.dumps(payload))
            deadline = time.time() + 5
            while time.time() < deadline:
                msg = json.loads(self.ws.recv())
                if msg.get("op") == 7 and msg["d"].get("requestId") == rid:
                    status = msg["d"].get("requestStatus", {})
                    if not status.get("result"):
                        raise RuntimeError(status.get("comment")
                                           or f"{req_type} failed")
                    return msg["d"].get("responseData", {}) or {}
            raise RuntimeError(f"OBS timeout on {req_type}")

    def execute(self, command, param=""):
        if not WEBSOCKET_OK:
            raise RuntimeError("websocket-client not installed")
        if not self.app.settings.get("obs_enabled"):
            raise RuntimeError("OBS integration is disabled in Settings")
        if not self.identified:
            self._connect()
        s = self.app.settings
        if command == "Start Recording":
            self.request("StartRecord")
        elif command == "Stop Recording":
            self.request("StopRecord")
        elif command == "Toggle Recording":
            self.request("ToggleRecord")
        elif command == "Start Streaming":
            self.request("StartStream")
        elif command == "Stop Streaming":
            self.request("StopStream")
        elif command == "Toggle Streaming":
            self.request("ToggleStream")
        elif command == "Save Replay Buffer":
            self.request("SaveReplayBuffer")
        elif command == "Switch Scene":
            if not param:
                raise RuntimeError("no scene name set")
            self.request("SetCurrentProgramScene", {"sceneName": param})
        elif command == "Toggle Mic Mute":
            self.request("ToggleInputMute",
                         {"inputName": s.get("obs_mic", "Mic/Aux")})
        elif command == "Toggle Desktop Mute":
            self.request("ToggleInputMute",
                         {"inputName": s.get("obs_desktop", "Desktop Audio")})
        else:
            raise RuntimeError(f"unknown OBS command: {command}")

    def get_scenes(self):
        data = self.request("GetSceneList")
        return [s["sceneName"] for s in data.get("scenes", [])]


# ---------------------------------------------------------------------------
# OTA firmware update (espota protocol - ArduinoOTA on the device)
# ---------------------------------------------------------------------------
def ota_update(ip, firmware_path, log_cb, progress_cb):
    """Send a compiled .bin to the ESP32 over WiFi. Raises on failure."""
    with open(firmware_path, "rb") as f:
        content = f.read()
    if len(content) < 1024:
        raise RuntimeError("that file is too small to be a firmware .bin")
    md5 = hashlib.md5(content).hexdigest()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 0))
    srv.listen(1)
    srv.settimeout(12)
    local_port = srv.getsockname()[1]

    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.settimeout(12)
    try:
        invite = f"0 {local_port} {len(content)} {md5}\n"
        log_cb(f"Inviting device at {ip} (size {len(content)} bytes)…")
        udp.sendto(invite.encode(), (ip, 3232))
        data, _addr = udp.recvfrom(128)
        resp = data.decode(errors="ignore").strip()
        if resp != "OK":
            raise RuntimeError(f"device refused the update: {resp}")

        log_cb("Device accepted - sending firmware…")
        conn, _ = srv.accept()
        conn.settimeout(12)
        sent = 0
        while sent < len(content):
            chunk = content[sent:sent + 1024]
            conn.sendall(chunk)
            sent += len(chunk)
            try:
                conn.recv(32)          # device acks with byte counts
            except socket.timeout:
                pass
            progress_cb(sent / len(content))

        log_cb("Waiting for the device to verify…")
        conn.settimeout(30)
        ok = False
        try:
            while True:
                d = conn.recv(64)
                if not d:
                    break
                if b"OK" in d:
                    ok = True
                    break
        except socket.timeout:
            pass
        conn.close()
        if not ok:
            raise RuntimeError("device did not confirm the update "
                               "(it may still have applied it)")
        log_cb("Update confirmed - device is rebooting.")
    finally:
        udp.close()
        srv.close()


# ---------------------------------------------------------------------------
# Simple dark text prompt
# ---------------------------------------------------------------------------
class TextPrompt(tk.Toplevel):
    def __init__(self, parent, title, prompt, initial=""):
        super().__init__(parent)
        self.result = None
        self.configure(bg=COLOR_BG)
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)

        body = tk.Frame(self, bg=COLOR_BG)
        body.pack(padx=24, pady=18)
        tk.Label(body, text=prompt, bg=COLOR_BG, fg=COLOR_TEXT,
                 font=(FONT_FAMILY, 10)).pack(anchor="w")
        self.var = tk.StringVar(value=initial)
        entry = dark_entry(body, self.var, 11)
        entry.pack(fill="x", ipady=4, pady=(8, 14))
        entry.focus_set()
        entry.icursor("end")

        btns = tk.Frame(body, bg=COLOR_BG)
        btns.pack(fill="x")
        make_button(btns, "OK", self._ok, "accent", small=True).pack(side="right")
        make_button(btns, "Cancel", self._cancel, "ghost",
                    small=True).pack(side="right", padx=(0, 8))
        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self._cancel())

        self.update_idletasks()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 2)}")
        self.grab_set()

    def _ok(self):
        self.result = self.var.get().strip()
        self.destroy()

    def _cancel(self):
        self.destroy()


def ask_text(parent, title, prompt, initial=""):
    dlg = TextPrompt(parent, title, prompt, initial)
    parent.wait_window(dlg)
    return dlg.result


# ---------------------------------------------------------------------------
# Icon picker popup
# ---------------------------------------------------------------------------
class IconPicker(tk.Toplevel):
    def __init__(self, parent, var):
        super().__init__(parent)
        self.var = var
        self.configure(bg=COLOR_BG)
        self.title("Pick an icon")
        self.resizable(False, False)
        self.transient(parent)

        body = tk.Frame(self, bg=COLOR_BG)
        body.pack(padx=14, pady=12)
        grid = tk.Frame(body, bg=COLOR_BG)
        grid.pack()
        for i, ic in enumerate(KEY_ICONS):
            b = tk.Button(grid, text=ic, command=lambda c=ic: self._pick(c),
                          bg=COLOR_CARD, fg=COLOR_TEXT, relief="flat",
                          font=(FONT_FAMILY, 13), width=2, cursor="hand2",
                          activebackground=COLOR_BTN_HOVER)
            b.grid(row=i // 8, column=i % 8, padx=2, pady=2)
        bottom = tk.Frame(body, bg=COLOR_BG)
        bottom.pack(fill="x", pady=(10, 0))
        make_button(bottom, "No icon (use type icon)",
                    lambda: self._pick(""), "ghost",
                    small=True).pack(side="left")
        make_button(bottom, "Close", self.destroy, small=True).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())

        self.update_idletasks()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        self.geometry(f"+{px + 60}+{py + 60}")
        self.grab_set()

    def _pick(self, icon):
        self.var.set(icon)
        self.destroy()


# ---------------------------------------------------------------------------
# Reusable action editor form (used by key editor tabs and step dialog)
# ---------------------------------------------------------------------------
class ActionForm(tk.Frame):
    def __init__(self, parent, app, action=None, allow_none=False,
                 allow_multi=True, bg=None):
        self.bg = bg or COLOR_BG
        super().__init__(parent, bg=self.bg)
        self.app = app
        self.allow_none = allow_none
        self.allow_multi = allow_multi
        self.text_box = None
        self.param_var = tk.StringVar(value=(action or {}).get("param", ""))
        self.value_var = tk.StringVar(value=(action or {}).get("value", ""))
        self.delay_var = tk.StringVar(
            value=str((action or {}).get("delay_ms", 0)))
        self.admin_var = tk.BooleanVar(value=bool((action or {}).get("admin")))
        self.steps = [normalize_step(s)
                      for s in ((action or {}).get("steps") or [])]

        self.type_labels = []
        if allow_none:
            self.type_labels.append("— Not set —")
        for t in TYPE_ORDER:
            if t == "multi" and not allow_multi:
                continue
            self.type_labels.append(TYPES[t]["label"])
        if action is None:
            initial = "— Not set —" if allow_none else TYPES["path"]["label"]
        else:
            initial = TYPES.get(action.get("type", "path"),
                                TYPES["path"])["label"]
        self.type_label_var = tk.StringVar(value=initial)

        tk.Label(self, text="ACTION TYPE", bg=self.bg, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(anchor="w")
        self.type_combo = ttk.Combobox(self, textvariable=self.type_label_var,
                                       values=self.type_labels,
                                       state="readonly", font=(FONT_FAMILY, 10))
        self.type_combo.pack(fill="x", ipady=3, pady=(2, 8))
        self.type_combo.bind("<<ComboboxSelected>>", self._on_type_change)

        self.value_frame = tk.Frame(self, bg=self.bg)
        self.value_frame.pack(fill="x")
        self.hint_lbl = tk.Label(self, text="", bg=self.bg, fg=COLOR_SUBTEXT,
                                 font=(FONT_FAMILY, 8), anchor="w",
                                 justify="left", wraplength=430)
        self.hint_lbl.pack(fill="x", pady=(3, 4))

        self.opts = tk.Frame(self, bg=self.bg)
        self.opts.pack(fill="x", pady=(2, 0))
        tk.Label(self.opts, text="Delay before action (ms)", bg=self.bg,
                 fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 9)).pack(side="left")
        dark_spinbox(self.opts, self.delay_var, 0, 10000, 100,
                     bg=self.bg).pack(side="left", padx=(6, 0))
        self.admin_check = dark_check(self.opts, "Run as administrator",
                                      self.admin_var, bg=self.bg)
        self._build_value_area()

    def current_type(self):
        lbl = self.type_label_var.get()
        if lbl == "— Not set —":
            return None
        return LABEL_TO_TYPE.get(lbl, "path")

    def _on_type_change(self, _event=None):
        if self.text_box is not None:
            try:
                self.value_var.set(self.text_box.get("1.0", "end-1c"))
            except tk.TclError:
                pass
        self._build_value_area()

    def _build_value_area(self):
        for w in self.value_frame.winfo_children():
            w.destroy()
        self.text_box = None
        self.admin_check.pack_forget()
        t = self.current_type()
        if t is None:
            self.hint_lbl.configure(
                text="No action - this press type does nothing.")
            return
        row = tk.Frame(self.value_frame, bg=self.bg)
        row.pack(fill="x")

        if t == "text":
            self.text_box = tk.Text(row, height=3, width=44, bg=COLOR_BG_ALT,
                                    fg=COLOR_TEXT,
                                    insertbackground=COLOR_ACCENT,
                                    relief="flat", font=(FONT_FAMILY, 10),
                                    highlightthickness=1, wrap="word",
                                    highlightbackground=COLOR_BORDER,
                                    highlightcolor=COLOR_ACCENT)
            self.text_box.pack(fill="x")
            self.text_box.insert("1.0", self.value_var.get())
        elif t in ("media", "system"):
            vals = list(MEDIA_ACTIONS) if t == "media" else list(SYSTEM_ACTIONS)
            if self.value_var.get() not in vals:
                self.value_var.set(vals[0])
            ttk.Combobox(row, textvariable=self.value_var, values=vals,
                         state="readonly",
                         font=(FONT_FAMILY, 10)).pack(fill="x", ipady=3)
        elif t == "obs":
            vals = list(OBS_COMMANDS)
            if self.value_var.get() not in vals:
                self.value_var.set(vals[0])
            cb = ttk.Combobox(row, textvariable=self.value_var, values=vals,
                              state="readonly", font=(FONT_FAMILY, 10))
            cb.pack(fill="x", ipady=3)
            cb.bind("<<ComboboxSelected>>",
                    lambda _e: self._build_obs_param())
            self.obs_param_row = tk.Frame(self.value_frame, bg=self.bg)
            self.obs_param_row.pack(fill="x", pady=(6, 0))
            self._build_obs_param()
        elif t == "multi":
            self._build_steps_area()
        else:
            ent = dark_entry(row, self.value_var, 10)
            ent.pack(side="left", fill="x", expand=True, ipady=4)
            if t == "path":
                make_button(row, "Browse…", self._browse_file,
                            small=True).pack(side="left", padx=(6, 0))
            elif t == "folder":
                make_button(row, "Browse…", self._browse_folder,
                            small=True).pack(side="left", padx=(6, 0))
            if t in ("path", "command"):
                self.admin_check.pack(side="left", padx=(18, 0))

        self.hint_lbl.configure(text=TYPES[t]["hint"])

    def _build_obs_param(self):
        for w in self.obs_param_row.winfo_children():
            w.destroy()
        if OBS_COMMANDS.get(self.value_var.get()):
            tk.Label(self.obs_param_row, text="Scene:", bg=self.bg,
                     fg=COLOR_SUBTEXT,
                     font=(FONT_FAMILY, 9)).pack(side="left")
            self.scene_combo = ttk.Combobox(
                self.obs_param_row, textvariable=self.param_var,
                font=(FONT_FAMILY, 10))
            self.scene_combo.pack(side="left", fill="x", expand=True,
                                  padx=(6, 0), ipady=2)
            make_button(self.obs_param_row, "↻ Fetch", self._fetch_scenes,
                        small=True).pack(side="left", padx=(6, 0))

    def _fetch_scenes(self):
        def work():
            try:
                scenes = self.app.obs.get_scenes()
                self.app.root.after(0, lambda: self.scene_combo.configure(
                    values=scenes))
                self.app.log(f"Fetched {len(scenes)} OBS scenes.", "ok")
            except Exception as e:
                self.app.log(f"Could not fetch scenes: {e}", "error")
        threading.Thread(target=work, daemon=True).start()

    # -- multi-action steps ------------------------------------------------
    def _build_steps_area(self):
        area = tk.Frame(self.value_frame, bg=self.bg)
        area.pack(fill="x")
        self.steps_list = tk.Listbox(area, height=6, bg=COLOR_BG_ALT,
                                     fg=COLOR_TEXT, relief="flat",
                                     font=(FONT_FAMILY, 9),
                                     highlightthickness=1,
                                     highlightbackground=COLOR_BORDER,
                                     selectbackground=COLOR_ACCENT,
                                     selectforeground=COLOR_ACCENT_FG,
                                     activestyle="none")
        self.steps_list.pack(side="left", fill="both", expand=True)
        btns = tk.Frame(area, bg=self.bg)
        btns.pack(side="left", fill="y", padx=(6, 0))
        for label, cmd in (("＋ Add", self._step_add), ("✎ Edit", self._step_edit),
                           ("🗑", self._step_remove), ("▲", self._step_up),
                           ("▼", self._step_down)):
            make_button(btns, label, cmd, small=True).pack(fill="x", pady=1)
        self.steps_list.bind("<Double-Button-1>", lambda _e: self._step_edit())
        self._refresh_steps()

    def _refresh_steps(self):
        self.steps_list.delete(0, "end")
        for i, s in enumerate(self.steps):
            t = TYPES.get(s["type"], TYPES["path"])
            val = (s.get("value") or "").replace("\n", " ")
            if len(val) > 34:
                val = val[:32] + "…"
            line = f"{i + 1}. {t['icon']} {t['label']}: {val}"
            if s.get("param"):
                line += f" [{s['param']}]"
            if s.get("wait_ms"):
                line += f"  ⏱ +{s['wait_ms']}ms"
            self.steps_list.insert("end", line)

    def _sel(self):
        sel = self.steps_list.curselection()
        return sel[0] if sel else None

    def _step_add(self):
        dlg = StepDialog(self.winfo_toplevel(), self.app, None)
        self.wait_window(dlg)
        if dlg.result:
            self.steps.append(dlg.result)
            self._refresh_steps()

    def _step_edit(self):
        i = self._sel()
        if i is None:
            return
        dlg = StepDialog(self.winfo_toplevel(), self.app, self.steps[i])
        self.wait_window(dlg)
        if dlg.result:
            self.steps[i] = dlg.result
            self._refresh_steps()
            self.steps_list.selection_set(i)

    def _step_remove(self):
        i = self._sel()
        if i is not None:
            del self.steps[i]
            self._refresh_steps()

    def _step_up(self):
        i = self._sel()
        if i and i > 0:
            self.steps[i - 1], self.steps[i] = self.steps[i], self.steps[i - 1]
            self._refresh_steps()
            self.steps_list.selection_set(i - 1)

    def _step_down(self):
        i = self._sel()
        if i is not None and i < len(self.steps) - 1:
            self.steps[i + 1], self.steps[i] = self.steps[i], self.steps[i + 1]
            self._refresh_steps()
            self.steps_list.selection_set(i + 1)

    # -- browse helpers ------------------------------------------------------
    def _browse_file(self):
        path = filedialog.askopenfilename(
            parent=self, title="Choose program or file",
            filetypes=[("Executable files", "*.exe"), ("All files", "*.*")])
        if path:
            self.value_var.set(path.replace("/", "\\"))

    def _browse_folder(self):
        path = filedialog.askdirectory(parent=self, title="Choose folder")
        if path:
            self.value_var.set(path.replace("/", "\\"))

    # -- result ---------------------------------------------------------------
    def get(self):
        """Return the action dict, or None when 'Not set' / empty optional."""
        t = self.current_type()
        if t is None:
            return None
        if t == "text" and self.text_box is not None:
            value = self.text_box.get("1.0", "end-1c")
        else:
            value = self.value_var.get()
        try:
            delay = max(0, int(float(self.delay_var.get() or 0)))
        except ValueError:
            delay = 0
        action = {"type": t, "value": value, "param": self.param_var.get(),
                  "delay_ms": delay, "admin": bool(self.admin_var.get()),
                  "steps": [dict(s) for s in self.steps]}
        if self.allow_none and not action_is_configured(action):
            return None
        return action


class StepDialog(tk.Toplevel):
    """Edit a single step of a multi-action."""

    def __init__(self, parent, app, step):
        super().__init__(parent)
        self.result = None
        self.configure(bg=COLOR_BG)
        self.title("Multi-action step")
        self.resizable(False, False)
        self.transient(parent)

        body = tk.Frame(self, bg=COLOR_BG)
        body.pack(fill="both", expand=True, padx=22, pady=16)
        self.form = ActionForm(body, app, step or {"type": "path"},
                               allow_none=False, allow_multi=False)
        self.form.pack(fill="x")

        wrow = tk.Frame(body, bg=COLOR_BG)
        wrow.pack(fill="x", pady=(8, 12))
        tk.Label(wrow, text="Wait after this step (ms)", bg=COLOR_BG,
                 fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 9)).pack(side="left")
        self.wait_var = tk.StringVar(value=str((step or {}).get("wait_ms", 0)))
        dark_spinbox(wrow, self.wait_var, 0, 30000, 250,
                     bg=COLOR_BG).pack(side="left", padx=(6, 0))

        btns = tk.Frame(body, bg=COLOR_BG)
        btns.pack(fill="x")
        make_button(btns, "OK", self._ok, "accent", small=True).pack(side="right")
        make_button(btns, "Cancel", self.destroy, "ghost",
                    small=True).pack(side="right", padx=(0, 8))
        self.bind("<Escape>", lambda _e: self.destroy())

        self.update_idletasks()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        self.geometry(f"+{px + 80}+{py + 80}")
        self.grab_set()

    def _ok(self):
        action = self.form.get()
        if action is None:
            self.destroy()
            return
        try:
            wait = max(0, int(float(self.wait_var.get() or 0)))
        except ValueError:
            wait = 0
        self.result = normalize_step({**action, "wait_ms": wait})
        self.destroy()


# ---------------------------------------------------------------------------
# Per-key editor dialog (Press / Long press / Double press)
# ---------------------------------------------------------------------------
class KeyEditor(tk.Toplevel):
    def __init__(self, app, key, data):
        super().__init__(app.root)
        self.app = app
        self.key = key
        self.result = None

        self.configure(bg=COLOR_BG)
        self.title(f"Configure {key}")
        self.resizable(False, False)
        self.transient(app.root)

        self.name_var = tk.StringVar(value=data.get("name", ""))
        self.icon_var = tk.StringVar(value=data.get("icon", ""))
        self.enabled_var = tk.BooleanVar(value=data.get("enabled", True))
        self.color_var = tk.StringVar(value=data.get("color", KEY_COLORS[0]))

        body = tk.Frame(self, bg=COLOR_BG)
        body.pack(fill="both", expand=True, padx=26, pady=18)

        head = tk.Frame(body, bg=COLOR_BG)
        head.pack(fill="x", pady=(0, 10))
        tk.Label(head, text=key.replace("KEY", "KEY "), bg=COLOR_BG,
                 fg=COLOR_ACCENT,
                 font=(FONT_FAMILY, 16, "bold")).pack(side="left")
        self.icon_lbl = tk.Label(head, textvariable=self.icon_var, bg=COLOR_BG,
                                 fg=COLOR_TEXT, font=(FONT_FAMILY, 16))
        self.icon_lbl.pack(side="right")

        top = tk.Frame(body, bg=COLOR_BG)
        top.pack(fill="x", pady=(0, 8))
        left = tk.Frame(top, bg=COLOR_BG)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text="NAME", bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(anchor="w")
        name_entry = dark_entry(left, self.name_var, 11, bold=True)
        name_entry.pack(fill="x", ipady=4, pady=(2, 0))
        name_entry.focus_set()
        right = tk.Frame(top, bg=COLOR_BG)
        right.pack(side="left", padx=(10, 0))
        tk.Label(right, text="ICON", bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(anchor="w")
        make_button(right, "😀 Pick…",
                    lambda: IconPicker(self, self.icon_var),
                    small=True).pack(pady=(2, 0))

        crow = tk.Frame(body, bg=COLOR_BG)
        crow.pack(fill="x", pady=(0, 8))
        tk.Label(crow, text="COLOR", bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(anchor="w")
        swatch_row = tk.Frame(crow, bg=COLOR_BG)
        swatch_row.pack(fill="x", pady=(4, 0))
        self.swatches = []
        for colr in KEY_COLORS:
            sw = tk.Canvas(swatch_row, width=24, height=24, bg=COLOR_BG,
                           highlightthickness=0, cursor="hand2")
            sw.create_rectangle(3, 3, 21, 21, fill=colr, outline=COLOR_BORDER,
                                width=1, tags="chip")
            sw.pack(side="left", padx=(0, 5))
            sw.bind("<Button-1>", lambda _e, cc=colr: self._pick_color(cc))
            self.swatches.append((sw, colr))
        dark_check(swatch_row, "Key enabled", self.enabled_var,
                   bg=COLOR_BG).pack(side="right")
        self._draw_swatch_selection()

        # press-type tabs
        self.tabs = ttk.Notebook(body)
        self.tabs.pack(fill="x", pady=(6, 10))
        press_tab = tk.Frame(self.tabs, bg=COLOR_BG)
        long_tab = tk.Frame(self.tabs, bg=COLOR_BG)
        double_tab = tk.Frame(self.tabs, bg=COLOR_BG)
        self.tabs.add(press_tab, text=" Press ")
        self.tabs.add(long_tab, text=" Long press ")
        self.tabs.add(double_tab, text=" Double press ")

        press_action = {k: data.get(k) for k in
                        ("type", "value", "param", "delay_ms", "admin", "steps")}
        self.press_form = ActionForm(press_tab, app, press_action)
        self.press_form.pack(fill="x", padx=10, pady=10)
        self.long_form = ActionForm(long_tab, app, data.get("long"),
                                    allow_none=True)
        self.long_form.pack(fill="x", padx=10, pady=(10, 2))
        tk.Label(long_tab, text="Hold the key ~0.6 s. Needs firmware v2.1+.",
                 bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8)).pack(anchor="w", padx=10, pady=(0, 8))
        self.double_form = ActionForm(double_tab, app, data.get("double"),
                                      allow_none=True)
        self.double_form.pack(fill="x", padx=10, pady=(10, 2))
        tk.Label(double_tab,
                 text="Two quick presses. The single-press action then waits "
                      f"{DOUBLE_PRESS_MS} ms before firing.",
                 bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8)).pack(anchor="w", padx=10, pady=(0, 8))

        btns = tk.Frame(body, bg=COLOR_BG)
        btns.pack(fill="x", pady=(2, 0))
        make_button(btns, "▶ Test", self._test).pack(side="left")
        make_button(btns, "Save", self._save, "accent").pack(side="right")
        make_button(btns, "Cancel", self._cancel, "ghost").pack(
            side="right", padx=(0, 8))
        self.bind("<Escape>", lambda _e: self._cancel())

        self.update_idletasks()
        px, py = app.root.winfo_rootx(), app.root.winfo_rooty()
        pw, ph = app.root.winfo_width(), app.root.winfo_height()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 2)}")
        self.grab_set()

    def _pick_color(self, color):
        self.color_var.set(color)
        self._draw_swatch_selection()

    def _draw_swatch_selection(self):
        sel = self.color_var.get()
        for sw, colr in self.swatches:
            sw.itemconfigure("chip",
                             outline=COLOR_TEXT if colr == sel else COLOR_BORDER,
                             width=2 if colr == sel else 1)

    def _current_form(self):
        idx = self.tabs.index(self.tabs.select())
        return (self.press_form, self.long_form, self.double_form)[idx]

    def _test(self):
        action = self._current_form().get()
        if not action_is_configured(action):
            self.app.log("Nothing to test on this tab.", "warn")
            return
        self.app.log(f"Testing {self.key} (unsaved preview)…", "info")
        threading.Thread(target=self.app.run_action_now,
                         args=(action, f"{self.key} preview"),
                         daemon=True).start()

    def _save(self):
        press = self.press_form.get() or {"type": "path", "value": "",
                                          "param": "", "delay_ms": 0,
                                          "admin": False, "steps": []}
        self.result = {
            "name": self.name_var.get().strip(),
            "icon": self.icon_var.get().strip(),
            "color": self.color_var.get(),
            "enabled": bool(self.enabled_var.get()),
            **press,
            "long": self.long_form.get(),
            "double": self.double_form.get(),
        }
        self.destroy()

    def _cancel(self):
        self.destroy()


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
class StreamDeckApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1140x860")
        self.root.minsize(1000, 760)

        self.running = True
        self.dirty = False
        self.safe_mode = False
        self.clip_key = None
        self.ui_queue = queue.Queue()
        self.serial_tx = queue.Queue()
        self.config_lock = threading.Lock()
        self._save_job = None
        self._toast_job = None
        self._reconnect_request = False
        self._pending_press = {}          # key -> after-id (double-press wait)
        self._drag = None                 # drag & drop state
        self.device_version = "unknown"
        self.device_ip = ""
        self.device_wake_mac = ""         # PC the deck wakes with KEY8
        self.local_wake = None            # this PC's network adapter
        self.log_history = []             # [(text, level)] kept across rebuilds
        self.tray_icon = None

        self.config = self.load_config()
        self.settings = self.config["settings"]
        self.cards = {}

        apply_theme(self.settings.get("theme", "Dark"),
                    self.settings.get("custom_colors"))
        self.setup_style()
        self.build_ui()
        self.apply_settings_effects()

        self.obs = OBSClient(self)
        self.serial_thread = threading.Thread(target=self.serial_loop,
                                              daemon=True)
        self.serial_thread.start()
        threading.Thread(target=self.foreground_watcher, daemon=True).start()
        threading.Thread(target=self.detect_local_wake, daemon=True).start()
        self.start_tray()

        self.root.after(80, self.process_queue)
        self.root.after(33, self.animate)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Control-s>", lambda _e: self.save_now())

        self.log(f"{APP_NAME} v{APP_VERSION} started.", "ok")
        self.log(f"Config: {CONFIG_FILE}", "info")
        if not TRAY_OK:
            self.log("Tray support needs:  pip install pystray pillow", "warn")
        if not WEBSOCKET_OK:
            self.log("OBS support needs:  pip install websocket-client", "warn")

        if self.settings.get("start_minimized") and TRAY_OK:
            self.root.withdraw()

    # ------------------------------------------------------------------
    # Styling / theme
    # ------------------------------------------------------------------
    def setup_style(self):
        self.root.configure(bg=COLOR_BG)
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("TCombobox", fieldbackground=COLOR_BG_ALT,
                        background=COLOR_BTN, foreground=COLOR_TEXT,
                        arrowcolor=COLOR_TEXT, bordercolor=COLOR_BORDER,
                        lightcolor=COLOR_BG_ALT, darkcolor=COLOR_BG_ALT,
                        padding=4)
        style.map("TCombobox",
                  fieldbackground=[("readonly", COLOR_BG_ALT)],
                  foreground=[("readonly", COLOR_TEXT)])
        style.configure("TNotebook", background=COLOR_BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=COLOR_BG,
                        foreground=COLOR_SUBTEXT, padding=(20, 9),
                        font=(FONT_FAMILY, 10), borderwidth=0)
        style.map("TNotebook.Tab",
                  background=[("selected", COLOR_CARD)],
                  foreground=[("selected", COLOR_ACCENT)])
        style.configure("Vertical.TScrollbar", background=COLOR_BTN,
                        troughcolor=COLOR_BG, bordercolor=COLOR_BG,
                        arrowcolor=COLOR_SUBTEXT)
        style.configure("Horizontal.TProgressbar", background=COLOR_ACCENT,
                        troughcolor=COLOR_BG_ALT, bordercolor=COLOR_BORDER,
                        lightcolor=COLOR_ACCENT, darkcolor=COLOR_ACCENT)

        self.root.option_add("*TCombobox*Listbox*Background", COLOR_BG_ALT)
        self.root.option_add("*TCombobox*Listbox*Foreground", COLOR_TEXT)
        self.root.option_add("*TCombobox*Listbox*selectBackground", COLOR_ACCENT)
        self.root.option_add("*TCombobox*Listbox*selectForeground",
                             COLOR_ACCENT_FG)
        self.root.option_add("*TCombobox*Listbox*font", (FONT_FAMILY, 9))

        icon = tk.PhotoImage(width=32, height=32)
        icon.put(COLOR_BG_ALT if COLOR_BG_ALT != "#ffffff" else "#222222",
                 to=(0, 0, 32, 32))
        k = 0
        for r in range(3):
            for c in range(3):
                x0, y0 = 4 + c * 9, 4 + r * 9
                icon.put(KEY_COLORS[k % len(KEY_COLORS)],
                         to=(x0, y0, x0 + 7, y0 + 7))
                k += 1
        self._icon_img = icon
        self.root.iconphoto(True, icon)

    def rebuild_ui(self):
        """Re-theme in place: tear the UI down and build it again."""
        apply_theme(self.settings.get("theme", "Dark"),
                    self.settings.get("custom_colors"))
        for w in self.root.winfo_children():
            w.destroy()
        self.cards = {}
        self.setup_style()
        self.build_ui()
        self.apply_settings_effects()
        for text, level in self.log_history:
            self._render_log_line(text, level)
        self._update_profile_label()
        self._update_safe_badge()

    # ------------------------------------------------------------------
    # Config persistence
    # ------------------------------------------------------------------
    def load_config(self):
        raw = None
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
            except Exception:
                raw = None
        if raw is None:
            return factory_config()

        if "profiles" not in raw:      # legacy v2 flat format
            raw = {"version": 4, "active_profile": "Default", "settings": {},
                   "profiles": {"Default": raw}}

        settings = dict(DEFAULT_SETTINGS)
        if isinstance(raw.get("settings"), dict):
            for key in settings:
                if key in raw["settings"]:
                    settings[key] = raw["settings"][key]
        if not isinstance(settings.get("auto_profile_rules"), list):
            settings["auto_profile_rules"] = []
        if not isinstance(settings.get("custom_colors"), dict):
            settings["custom_colors"] = {}

        profiles = {}
        if isinstance(raw.get("profiles"), dict):
            for name, prof in raw["profiles"].items():
                profiles[str(name)] = normalize_profile(prof)
        if not profiles:
            profiles = {"Default": factory_profile()}

        active = raw.get("active_profile")
        if active not in profiles:
            active = next(iter(profiles))

        return {"version": 4, "active_profile": active,
                "settings": settings, "profiles": profiles}

    def save_config_file(self):
        with self.config_lock:
            data = copy.deepcopy(self.config)
        try:
            if os.path.exists(CONFIG_FILE):
                try:
                    shutil.copy2(CONFIG_FILE, CONFIG_FILE + ".bak")
                except OSError:
                    pass
            tmp = CONFIG_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            os.replace(tmp, CONFIG_FILE)
            self.dirty = False
            self._update_title()
        except Exception as e:
            self.log(f"Could not save config: {e}", "error")

    def schedule_save(self):
        if self._save_job:
            try:
                self.root.after_cancel(self._save_job)
            except ValueError:
                pass
        self._save_job = self.root.after(500, self.save_config_file)

    def save_now(self):
        self.save_config_file()
        self.show_toast("Configuration saved ✓")
        self.log("Configuration saved.", "ok")

    def after_key_edit(self):
        if self.settings.get("auto_save", True):
            self.schedule_save()
            self.show_toast("Saved ✓")
        else:
            self.dirty = True
            self._update_title()

    def _update_title(self):
        self.root.title(APP_NAME + (" •" if self.dirty else ""))

    # ------------------------------------------------------------------
    # System tray
    # ------------------------------------------------------------------
    def start_tray(self):
        if not TRAY_OK:
            return
        img = Image.new("RGBA", (64, 64), (1, 4, 9, 255))
        draw = ImageDraw.Draw(img)
        k = 0
        for r in range(3):
            for c in range(3):
                x0, y0 = 7 + c * 18, 7 + r * 18
                draw.rounded_rectangle([x0, y0, x0 + 14, y0 + 14], radius=3,
                                       fill=KEY_COLORS[k % len(KEY_COLORS)])
                k += 1

        def q(action):
            return lambda *_a: self.ui_queue.put(("tray", action, None))

        menu = pystray.Menu(
            pystray.MenuItem("Open NaMoha Stream Deck", q("show"),
                             default=True),
            pystray.MenuItem("Safe mode", q("safe_mode"),
                             checked=lambda _i: self.safe_mode),
            pystray.MenuItem("Reconnect device", q("reconnect")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit", q("quit")),
        )
        self.tray_icon = pystray.Icon("namoha_streamdeck", img, APP_NAME, menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def handle_tray(self, action):
        if action == "show":
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        elif action == "safe_mode":
            self.toggle_safe_mode()
        elif action == "reconnect":
            self.force_reconnect()
        elif action == "quit":
            self.quit_app()

    # ------------------------------------------------------------------
    # UI skeleton
    # ------------------------------------------------------------------
    def build_ui(self):
        header = tk.Frame(self.root, bg=COLOR_BG)
        header.pack(fill="x", padx=24, pady=(16, 8))

        left = tk.Frame(header, bg=COLOR_BG)
        left.pack(side="left")
        row = tk.Frame(left, bg=COLOR_BG)
        row.pack(anchor="w")
        tk.Label(row, text="NaMoha Stream Deck", bg=COLOR_BG, fg=COLOR_ACCENT,
                 font=(FONT_FAMILY, 20, "bold")).pack(side="left")
        tk.Label(row, text=f"  v{APP_VERSION}", bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 10)).pack(side="left", anchor="s",
                                              pady=(0, 3))
        tk.Label(left, text="Companion app for your 9-key ESP32 macro pad",
                 bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 10)).pack(anchor="w", pady=(2, 0))

        right = tk.Frame(header, bg=COLOR_BG)
        right.pack(side="right")
        self.safe_btn = make_button(right, "🛡 Safe mode: OFF",
                                    self.toggle_safe_mode, "ghost", small=True)
        self.safe_btn.pack(side="right", padx=(12, 0))
        Tooltip(self.safe_btn, "Physical key presses only flash and log - "
                               "no actions are executed")
        self.status_dot = tk.Canvas(right, width=12, height=12, bg=COLOR_BG,
                                    highlightthickness=0)
        self.status_dot_id = self.status_dot.create_oval(
            1, 1, 11, 11, fill=COLOR_DANGER, outline="")
        self.status_dot.pack(side="left", padx=(0, 8))
        self.status_var = tk.StringVar(value="Searching for device…")
        tk.Label(right, textvariable=self.status_var, bg=COLOR_BG,
                 fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 10)).pack(side="left")

        tk.Frame(self.root, bg=COLOR_BORDER, height=1).pack(fill="x", padx=24)

        # status bar
        tk.Frame(self.root, bg=COLOR_BORDER, height=1).pack(side="bottom",
                                                            fill="x")
        bar = tk.Frame(self.root, bg=COLOR_BG_ALT)
        bar.pack(side="bottom", fill="x")
        self.sb_dot = tk.Canvas(bar, width=10, height=10, bg=COLOR_BG_ALT,
                                highlightthickness=0)
        self.sb_dot_id = self.sb_dot.create_oval(1, 1, 9, 9,
                                                 fill=COLOR_DANGER, outline="")
        self.sb_dot.pack(side="left", padx=(14, 6), pady=6)
        tk.Label(bar, textvariable=self.status_var, bg=COLOR_BG_ALT,
                 fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 9)).pack(side="left")
        self.safe_badge = tk.Label(bar, text="", bg=COLOR_BG_ALT,
                                   fg=COLOR_WARN, font=(FONT_FAMILY, 9, "bold"))
        self.safe_badge.pack(side="left", padx=(14, 0))
        self.obs_badge = tk.Label(bar, text="", bg=COLOR_BG_ALT,
                                  fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 9))
        self.obs_badge.pack(side="left", padx=(14, 0))

        tk.Label(bar, text=f"v{APP_VERSION}", bg=COLOR_BG_ALT,
                 fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 9)).pack(side="right",
                                                               padx=(8, 14))
        self.profile_lbl = tk.Label(bar, text="", bg=COLOR_BG_ALT,
                                    fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 9))
        self.profile_lbl.pack(side="right")
        self.toast_lbl = tk.Label(bar, text="", bg=COLOR_BG_ALT,
                                  fg=COLOR_ACCENT,
                                  font=(FONT_FAMILY, 9, "bold"))
        self.toast_lbl.pack(side="right", padx=(0, 18))

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=18, pady=(8, 8))
        self.keys_tab = tk.Frame(self.notebook, bg=COLOR_BG)
        self.settings_tab = tk.Frame(self.notebook, bg=COLOR_BG)
        self.log_tab = tk.Frame(self.notebook, bg=COLOR_BG)
        self.notebook.add(self.keys_tab, text="  Keys  ")
        self.notebook.add(self.settings_tab, text="  Settings  ")
        self.notebook.add(self.log_tab, text="  Activity Log  ")

        self.build_keys_tab()
        self.build_settings_tab()
        self.build_log_tab()
        self._update_profile_label()

    def toggle_safe_mode(self):
        self.safe_mode = not self.safe_mode
        self._update_safe_badge()
        self.log("Safe mode " + ("ENABLED - device keys will only flash."
                                 if self.safe_mode else "disabled."),
                 "warn" if self.safe_mode else "ok")
        if self.tray_icon:
            try:
                self.tray_icon.update_menu()
            except Exception:
                pass

    def _update_safe_badge(self):
        if self.safe_mode:
            self.safe_btn.configure(text="🛡 Safe mode: ON", fg=COLOR_WARN)
            self.safe_badge.configure(text="🛡 SAFE MODE")
        else:
            self.safe_btn.configure(text="🛡 Safe mode: OFF", fg=COLOR_SUBTEXT)
            self.safe_badge.configure(text="")

    # ------------------------------------------------------------------
    # Keys tab
    # ------------------------------------------------------------------
    def build_keys_tab(self):
        bar = tk.Frame(self.keys_tab, bg=COLOR_BG)
        bar.pack(fill="x", padx=6, pady=(12, 6))

        tk.Label(bar, text="PROFILE", bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(side="left", padx=(2, 8))
        self.profile_var = tk.StringVar(value=self.config["active_profile"])
        self.profile_combo = ttk.Combobox(bar, textvariable=self.profile_var,
                                          state="readonly", width=18,
                                          font=(FONT_FAMILY, 10))
        self.profile_combo.pack(side="left", ipady=2)
        self.profile_combo.bind("<<ComboboxSelected>>", self.on_profile_change)
        self.refresh_profile_combo()

        for label, cmd, tip in (("＋", self.new_profile, "New profile"),
                                ("✎", self.rename_profile, "Rename profile"),
                                ("🗑", self.delete_profile, "Delete profile")):
            b = make_button(bar, label, cmd, "ghost", small=True)
            b.pack(side="left", padx=2)
            Tooltip(b, tip)

        save_btn = make_button(bar, "💾 Save", self.save_now, "accent")
        save_btn.pack(side="right", padx=(6, 2))
        Tooltip(save_btn, "Save configuration to disk (Ctrl+S)")
        test_btn = make_button(bar, "🧪 Test All", self.test_all)
        test_btn.pack(side="right", padx=6)
        Tooltip(test_btn, "Fire every enabled key in sequence")
        tk.Label(bar, text="Tip: drag the ⠿ handle onto another key to swap",
                 bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8)).pack(side="right", padx=10)

        self.grid_canvas = tk.Canvas(self.keys_tab, bg=COLOR_BG,
                                     highlightthickness=0)
        self.grid_canvas.pack(fill="both", expand=True, padx=6, pady=(2, 8))
        self.fx = BackgroundFX(self.grid_canvas)

        for i in range(1, KEY_COUNT + 1):
            self.create_key_card(f"KEY{i}")
        self.grid_canvas.bind("<Configure>", self._layout_grid)

    def create_key_card(self, key):
        c = self.grid_canvas
        card = tk.Frame(c, bg=COLOR_CARD, highlightthickness=1,
                        highlightbackground=COLOR_BORDER,
                        highlightcolor=COLOR_BORDER)
        stripe = tk.Frame(card, width=4, bg=COLOR_ACCENT)
        stripe.place(x=0, y=0, relheight=1.0, width=4)

        head = tk.Frame(card, bg=COLOR_CARD)
        head.pack(fill="x", padx=(16, 12), pady=(10, 0))
        grip = tk.Label(head, text="⠿", bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                        font=(FONT_FAMILY, 10), cursor="fleur")
        grip.pack(side="left", padx=(0, 6))
        Tooltip(grip, "Drag onto another key to swap")
        num_lbl = tk.Label(head, text=key.replace("KEY", "KEY "),
                           bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                           font=(FONT_FAMILY, 9, "bold"))
        num_lbl.pack(side="left")
        extra_lbl = tk.Label(head, text="", bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                             font=(FONT_FAMILY, 8))
        extra_lbl.pack(side="left", padx=(8, 0))
        icon_lbl = tk.Label(head, text="🚀", bg=COLOR_CARD, fg=COLOR_ACCENT,
                            font=(FONT_FAMILY, 13))
        icon_lbl.pack(side="right")

        btns = tk.Frame(card, bg=COLOR_CARD)
        btns.pack(side="bottom", fill="x", padx=(16, 12), pady=(0, 11))
        edit_btn = make_button(btns, "Edit",
                               lambda k=key: self.open_editor(k), small=True)
        edit_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        test_btn = make_button(btns, "Test ▶",
                               lambda k=key: self.execute_action(k, "test"),
                               "accent", small=True)
        test_btn.pack(side="left", fill="x", expand=True, padx=(4, 0))

        name_lbl = tk.Label(card, text="", bg=COLOR_CARD, fg=COLOR_TEXT,
                            font=(FONT_FAMILY, 13, "bold"), anchor="w")
        name_lbl.pack(fill="x", padx=(16, 12), pady=(4, 0))
        sum_lbl = tk.Label(card, text="", bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                           font=(FONT_FAMILY, 9), anchor="nw", justify="left")
        sum_lbl.pack(fill="x", padx=(16, 12), pady=(2, 0))

        win_id = c.create_window(0, 0, window=card, anchor="nw",
                                 width=250, height=150)
        self.cards[key] = {"frame": card, "stripe": stripe, "icon": icon_lbl,
                           "name": name_lbl, "summary": sum_lbl,
                           "extra": extra_lbl, "win_id": win_id, "rect": None}

        self._bind_card_hover(card)
        for w in (card, head, num_lbl, name_lbl, sum_lbl):
            w.bind("<Double-Button-1>", lambda _e, k=key: self.open_editor(k))
            w.bind("<Button-3>", lambda e, k=key: self.show_card_menu(k, e))
        grip.bind("<ButtonPress-1>", lambda e, k=key: self._drag_start(k, e))
        grip.bind("<B1-Motion>", self._drag_motion)
        grip.bind("<ButtonRelease-1>", self._drag_end)
        self.refresh_card(key)

    # -- drag & drop swap ---------------------------------------------------
    def _canvas_pointer(self):
        return (self.grid_canvas.winfo_pointerx() - self.grid_canvas.winfo_rootx(),
                self.grid_canvas.winfo_pointery() - self.grid_canvas.winfo_rooty())

    def _key_at_pointer(self):
        x, y = self._canvas_pointer()
        for key, cd in self.cards.items():
            r = cd.get("rect")
            if r and r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]:
                return key
        return None

    def _drag_start(self, key, _event):
        with self.config_lock:
            color = self.config["profiles"][self.config["active_profile"]] \
                        [key].get("color", COLOR_ACCENT)
        rect = self.cards[key]["rect"] or (0, 0, 220, 130)
        item = self.grid_canvas.create_rectangle(
            0, 0, rect[2], rect[3], outline=color, width=2, dash=(5, 3))
        self._drag = {"key": key, "item": item, "w": rect[2], "h": rect[3]}
        self._drag_motion(None)

    def _drag_motion(self, _event):
        if not self._drag:
            return
        x, y = self._canvas_pointer()
        w, h = self._drag["w"], self._drag["h"]
        self.grid_canvas.coords(self._drag["item"],
                                x - w / 2, y - h / 2, x + w / 2, y + h / 2)

    def _drag_end(self, _event):
        if not self._drag:
            return
        src = self._drag["key"]
        self.grid_canvas.delete(self._drag["item"])
        target = self._key_at_pointer()
        self._drag = None
        if target and target != src:
            with self.config_lock:
                prof = self.config["profiles"][self.config["active_profile"]]
                prof[src], prof[target] = (
                    normalize_key(prof[target], int(src[3:])),
                    normalize_key(prof[src], int(target[3:])))
            self.refresh_card(src)
            self.refresh_card(target)
            self.after_key_edit()
            self.log(f"Swapped {src} ↔ {target}", "info")
            self._do_flash(target)

    # -- hover / layout ------------------------------------------------------
    def _bind_card_hover(self, card):
        def enter(_e):
            card.configure(highlightbackground=COLOR_BORDER_HI)

        def leave(_e):
            try:
                x, y = card.winfo_pointerxy()
                w = card.winfo_containing(x, y)
            except (tk.TclError, KeyError):
                w = None
            while w is not None:
                if w is card:
                    return
                w = w.master
            card.configure(highlightbackground=COLOR_BORDER)

        card.bind("<Enter>", enter)
        card.bind("<Leave>", leave)

    def _layout_grid(self, _event=None):
        c = self.grid_canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w < 60 or h < 60:
            return
        gap = 14
        cols = GRID_COLS
        rows = (KEY_COUNT + cols - 1) // cols
        cw = max((w - gap * (cols + 1)) / cols, 230)
        ch = max((h - gap * (rows + 1)) / rows, 148)
        for i in range(1, KEY_COUNT + 1):
            key = f"KEY{i}"
            r, cidx = divmod(i - 1, cols)
            x = gap + cidx * (cw + gap)
            y = gap + r * (ch + gap)
            cd = self.cards[key]
            c.coords(cd["win_id"], x, y)
            c.itemconfigure(cd["win_id"], width=int(cw), height=int(ch))
            cd["rect"] = (x, y, cw, ch)
            cd["summary"].configure(wraplength=max(120, int(cw) - 44))
        self.fx.resize()

    def action_summary(self, a):
        meta = TYPES.get(a["type"], TYPES["path"])
        if a["type"] == "multi":
            n = len(a.get("steps") or [])
            return f"{meta['label']}  ·  {n} step{'s' if n != 1 else ''}"
        value = (a.get("value") or "").strip().replace("\n", " ")
        if len(value) > 42:
            value = value[:40] + "…"
        out = f"{meta['label']}  ·  {value}"
        if a.get("param"):
            out += f"  [{a['param']}]"
        return out

    def refresh_card(self, key):
        with self.config_lock:
            a = copy.deepcopy(
                self.config["profiles"][self.config["active_profile"]][key])
        meta = TYPES.get(a["type"], TYPES["path"])
        cd = self.cards[key]
        enabled = a.get("enabled", True)
        color = a.get("color") or COLOR_ACCENT
        name = (a.get("name") or "").strip()
        configured = action_is_configured(a)

        cd["stripe"].configure(bg=color if (configured and enabled)
                               else COLOR_BORDER)
        cd["icon"].configure(text=a.get("icon") or meta["icon"],
                             fg=color if (configured and enabled)
                             else COLOR_SUBTEXT)
        cd["name"].configure(text=name or "Empty",
                             fg=COLOR_TEXT if (configured and enabled)
                             else COLOR_SUBTEXT)
        extras = []
        if a.get("long"):
            extras.append("LONG")
        if a.get("double"):
            extras.append("2×")
        cd["extra"].configure(text=" · ".join(extras))

        if not configured:
            summary = "Not configured — double-click to set up"
        else:
            summary = self.action_summary(a)
            if a.get("delay_ms"):
                summary += f"  ·  ⏱ {a['delay_ms']} ms"
        if not enabled:
            summary = "Disabled  ·  " + summary
        cd["summary"].configure(text=summary)

    def refresh_all_cards(self):
        for i in range(1, KEY_COUNT + 1):
            self.refresh_card(f"KEY{i}")

    # -- card interactions -----------------------------------------------
    def open_editor(self, key):
        with self.config_lock:
            data = copy.deepcopy(
                self.config["profiles"][self.config["active_profile"]][key])
        dlg = KeyEditor(self, key, data)
        self.root.wait_window(dlg)
        if dlg.result:
            with self.config_lock:
                self.config["profiles"][self.config["active_profile"]][key] = \
                    normalize_key(dlg.result, int(key[3:]))
            self.refresh_card(key)
            self.after_key_edit()
            self.log(f"{key} updated → {dlg.result.get('name') or 'unnamed'}",
                     "info")

    def show_card_menu(self, key, event):
        m = tk.Menu(self.root, tearoff=0, bg=COLOR_CARD, fg=COLOR_TEXT,
                    activebackground=COLOR_ACCENT,
                    activeforeground=COLOR_ACCENT_FG, relief="flat", bd=0,
                    font=(FONT_FAMILY, 9))
        m.add_command(label=f"Edit {key}…", command=lambda: self.open_editor(key))
        m.add_command(label="Test", command=lambda: self.execute_action(key, "test"))
        m.add_separator()
        m.add_command(label="Copy", command=lambda: self.copy_key(key))
        m.add_command(label="Paste", command=lambda: self.paste_key(key),
                      state="normal" if self.clip_key else "disabled")
        m.add_separator()
        m.add_command(label="Clear key", command=lambda: self.clear_key(key))
        m.tk_popup(event.x_root, event.y_root)

    def copy_key(self, key):
        with self.config_lock:
            self.clip_key = copy.deepcopy(
                self.config["profiles"][self.config["active_profile"]][key])
        self.show_toast(f"{key} copied")

    def paste_key(self, key):
        if not self.clip_key:
            return
        with self.config_lock:
            self.config["profiles"][self.config["active_profile"]][key] = \
                normalize_key(copy.deepcopy(self.clip_key), int(key[3:]))
        self.refresh_card(key)
        self.after_key_edit()

    def clear_key(self, key):
        with self.config_lock:
            old_color = self.config["profiles"][self.config["active_profile"]] \
                            [key]["color"]
            self.config["profiles"][self.config["active_profile"]][key] = \
                normalize_key({"color": old_color}, int(key[3:]))
        self.refresh_card(key)
        self.after_key_edit()
        self.log(f"{key} cleared.", "info")

    # ------------------------------------------------------------------
    # Press animation
    # ------------------------------------------------------------------
    def _do_flash(self, key):
        cd = self.cards.get(key)
        if not cd:
            return
        with self.config_lock:
            color = self.config["profiles"][self.config["active_profile"]] \
                        .get(key, {}).get("color", COLOR_ACCENT)
        frame = cd["frame"]
        curve = [0.55, 0.9, 1.0, 1.0, 0.85, 0.65, 0.45, 0.28, 0.14, 0.0]
        seq = [blend(COLOR_BORDER, color, t) for t in curve]

        def step(i=0):
            try:
                if i < len(seq):
                    frame.configure(highlightbackground=seq[i],
                                    highlightthickness=2 if i < 6 else 1)
                    self.root.after(45, lambda: step(i + 1))
                else:
                    frame.configure(highlightbackground=COLOR_BORDER,
                                    highlightthickness=1)
            except tk.TclError:
                pass

        step()
        if cd["rect"]:
            x, y, w, h = cd["rect"]
            self.fx.ripple(x + w / 2, y + h / 2, color)

    # ------------------------------------------------------------------
    # Profiles
    # ------------------------------------------------------------------
    def refresh_profile_combo(self):
        with self.config_lock:
            names = list(self.config["profiles"])
            active = self.config["active_profile"]
        self.profile_combo["values"] = names
        self.profile_var.set(active)

    def _update_profile_label(self):
        self.profile_lbl.configure(
            text=f"Profile: {self.config['active_profile']}   ·   ")

    def switch_profile(self, name, save=True, announce=True):
        with self.config_lock:
            if name not in self.config["profiles"]:
                return
            if self.config["active_profile"] == name:
                return
            self.config["active_profile"] = name
        self.profile_var.set(name)
        self.refresh_all_cards()
        self._update_profile_label()
        if save:
            self.schedule_save()
        if announce:
            self.log(f"Switched to profile '{name}'.", "info")

    def on_profile_change(self, _event=None):
        self.switch_profile(self.profile_var.get())

    def new_profile(self):
        name = ask_text(self.root, "New profile", "Name for the new profile:")
        if not name:
            return
        with self.config_lock:
            exists = name in self.config["profiles"]
            if not exists:
                self.config["profiles"][name] = blank_profile()
                self.config["active_profile"] = name
        if exists:
            messagebox.showwarning("Profile exists",
                                   f"A profile named '{name}' already exists.")
            return
        self.refresh_profile_combo()
        self.refresh_all_cards()
        self._update_profile_label()
        self.schedule_save()
        self.log(f"Created profile '{name}'.", "ok")

    def rename_profile(self):
        old = self.config["active_profile"]
        name = ask_text(self.root, "Rename profile", "New name:", initial=old)
        if not name or name == old:
            return
        with self.config_lock:
            exists = name in self.config["profiles"]
            if not exists:
                self.config["profiles"] = {
                    (name if k == old else k): v
                    for k, v in self.config["profiles"].items()}
                self.config["active_profile"] = name
        if exists:
            messagebox.showwarning("Profile exists",
                                   f"A profile named '{name}' already exists.")
            return
        self.refresh_profile_combo()
        self._update_profile_label()
        self.schedule_save()
        self.log(f"Renamed profile '{old}' → '{name}'.", "info")

    def delete_profile(self):
        with self.config_lock:
            count = len(self.config["profiles"])
            active = self.config["active_profile"]
        if count <= 1:
            messagebox.showwarning("Cannot delete",
                                   "At least one profile must exist.")
            return
        if not messagebox.askyesno("Delete profile",
                                   f"Delete profile '{active}' and all its keys?"):
            return
        with self.config_lock:
            del self.config["profiles"][active]
            self.config["active_profile"] = next(iter(self.config["profiles"]))
        self.refresh_profile_combo()
        self.refresh_all_cards()
        self._update_profile_label()
        self.schedule_save()
        self.log(f"Deleted profile '{active}'.", "warn")

    # ------------------------------------------------------------------
    # Settings tab
    # ------------------------------------------------------------------
    def _make_section(self, parent, title, subtitle=None):
        outer = tk.Frame(parent, bg=COLOR_CARD, highlightthickness=1,
                         highlightbackground=COLOR_BORDER)
        tk.Label(outer, text=title, bg=COLOR_CARD, fg=COLOR_ACCENT,
                 font=(FONT_FAMILY, 11, "bold")).pack(anchor="w", padx=18,
                                                      pady=(14, 0))
        if subtitle:
            tk.Label(outer, text=subtitle, bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                     font=(FONT_FAMILY, 8)).pack(anchor="w", padx=18,
                                                 pady=(1, 0))
        body = tk.Frame(outer, bg=COLOR_CARD)
        body.pack(fill="both", expand=True, padx=18, pady=(10, 16))
        return outer, body

    def _settings_label(self, parent, text, pady=(8, 2)):
        tk.Label(parent, text=text, bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(anchor="w", pady=pady)

    def build_settings_tab(self):
        holder = tk.Frame(self.settings_tab, bg=COLOR_BG)
        holder.pack(fill="both", expand=True)
        canvas = tk.Canvas(holder, bg=COLOR_BG, highlightthickness=0)
        scroll = ttk.Scrollbar(holder, orient="vertical",
                               command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        wrap = tk.Frame(canvas, bg=COLOR_BG)
        wrap_id = canvas.create_window(0, 0, window=wrap, anchor="nw")

        def on_wrap_configure(_e=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas_configure(e):
            canvas.itemconfigure(wrap_id, width=e.width)

        wrap.bind("<Configure>", on_wrap_configure)
        canvas.bind("<Configure>", on_canvas_configure)
        canvas.bind("<Enter>", lambda _e: canvas.bind_all(
            "<MouseWheel>", lambda ev: canvas.yview_scroll(
                -1 if ev.delta > 0 else 1, "units")))
        canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))

        wrap.grid_columnconfigure(0, weight=1, uniform="s")
        wrap.grid_columnconfigure(1, weight=1, uniform="s")
        pad = {"padx": 8, "pady": 8}

        # ---- Connection --------------------------------------------------
        sec, body = self._make_section(wrap, "🔌  Connection",
                                       "How the app talks to your ESP32")
        sec.grid(row=0, column=0, sticky="nsew", **pad)

        self._settings_label(body, "SERIAL PORT", pady=(0, 2))
        prow = tk.Frame(body, bg=COLOR_CARD)
        prow.pack(fill="x")
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(prow, textvariable=self.port_var,
                                       state="readonly", font=(FONT_FAMILY, 9))
        self.port_combo.pack(side="left", fill="x", expand=True, ipady=2)
        self.port_combo.bind("<<ComboboxSelected>>", self.on_port_selected)
        make_button(prow, "↻", self.refresh_ports, "ghost",
                    small=True).pack(side="left", padx=(6, 0))
        self.refresh_ports()

        self._settings_label(body, "BAUD RATE")
        self.baud_var = tk.StringVar(value=str(self.settings.get("baud", 115200)))
        baud_combo = ttk.Combobox(body, textvariable=self.baud_var,
                                  state="readonly",
                                  values=["9600", "19200", "38400", "57600",
                                          "115200", "230400"],
                                  font=(FONT_FAMILY, 9))
        baud_combo.pack(fill="x", ipady=2)
        baud_combo.bind("<<ComboboxSelected>>", self.on_baud_selected)

        self._settings_label(body, "RECONNECT DELAY (SECONDS)")
        drow = tk.Frame(body, bg=COLOR_CARD)
        drow.pack(fill="x")
        self.delay_var = tk.StringVar(
            value=str(self.settings.get("reconnect_delay", 2)))
        dark_spinbox(drow, self.delay_var, 1, 15).pack(side="left")
        self.delay_var.trace_add("write", self.on_delay_changed)
        make_button(drow, "Reconnect now", self.force_reconnect,
                    small=True).pack(side="left", padx=(12, 0))

        # ---- Appearance ---------------------------------------------------
        sec, body = self._make_section(wrap, "✨  Appearance",
                                       "Theme and animated background")
        sec.grid(row=0, column=1, sticky="nsew", **pad)

        self._settings_label(body, "THEME", pady=(0, 2))
        self.theme_var = tk.StringVar(value=self.settings.get("theme", "Dark"))
        theme_combo = ttk.Combobox(body, textvariable=self.theme_var,
                                   state="readonly", values=THEME_ORDER,
                                   font=(FONT_FAMILY, 9))
        theme_combo.pack(fill="x", ipady=2)
        theme_combo.bind("<<ComboboxSelected>>", self.on_theme_selected)

        crow = tk.Frame(body, bg=COLOR_CARD)
        crow.pack(fill="x", pady=(6, 0))
        tk.Label(crow, text="Custom:", bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8)).pack(side="left", padx=(0, 6))
        custom = dict(THEMES[CUSTOM_BASE])
        custom.update(self.settings.get("custom_colors") or {})
        for field, label in CUSTOM_COLOR_FIELDS:
            sw = tk.Canvas(crow, width=20, height=20, bg=COLOR_CARD,
                           highlightthickness=0, cursor="hand2")
            sw.create_rectangle(2, 2, 18, 18, fill=custom.get(field, "#888888"),
                                outline=COLOR_BORDER, tags="chip")
            sw.pack(side="left", padx=2)
            Tooltip(sw, f"Custom theme: {label}")
            sw.bind("<Button-1>",
                    lambda _e, f=field, w=sw: self.pick_custom_color(f, w))

        self._settings_label(body, "BACKGROUND ANIMATION")
        self.anim_var = tk.StringVar(value=self.settings.get("animation",
                                                             "Particles"))
        anim_combo = ttk.Combobox(body, textvariable=self.anim_var,
                                  state="readonly", values=BackgroundFX.MODES,
                                  font=(FONT_FAMILY, 9))
        anim_combo.pack(fill="x", ipady=2)
        anim_combo.bind("<<ComboboxSelected>>", self.on_anim_selected)

        self._settings_label(body, "ANIMATION SPEED")
        self.speed_scale = tk.Scale(body, from_=0.2, to=3.0, resolution=0.1,
                                    orient="horizontal",
                                    command=self.on_speed_change,
                                    bg=COLOR_CARD, fg=COLOR_TEXT,
                                    troughcolor=COLOR_BG_ALT,
                                    highlightthickness=0,
                                    activebackground=COLOR_ACCENT,
                                    font=(FONT_FAMILY, 8), bd=0)
        self.speed_scale.set(float(self.settings.get("animation_speed", 1.0)))
        self.speed_scale.pack(fill="x")

        # ---- Behavior -------------------------------------------------------
        sec, body = self._make_section(wrap, "🎛  Behavior", "App behavior")
        sec.grid(row=1, column=0, sticky="nsew", **pad)

        self.autosave_var = tk.BooleanVar(
            value=bool(self.settings.get("auto_save", True)))
        dark_check(body, "Auto-save after every change", self.autosave_var,
                   command=lambda: self.set_setting(
                       "auto_save", bool(self.autosave_var.get()))
                   ).pack(anchor="w", pady=2)
        self.topmost_var = tk.BooleanVar(
            value=bool(self.settings.get("always_on_top", False)))
        dark_check(body, "Keep window always on top", self.topmost_var,
                   command=self.on_topmost_toggle).pack(anchor="w", pady=2)
        self.autostart_var = tk.BooleanVar(value=is_autostart_enabled())
        dark_check(body, "Start with Windows", self.autostart_var,
                   command=self.on_autostart_toggle).pack(anchor="w", pady=2)
        self.tray_var = tk.BooleanVar(
            value=bool(self.settings.get("tray_on_close", True)))
        dark_check(body, "Close button hides to system tray", self.tray_var,
                   command=lambda: self.set_setting(
                       "tray_on_close", bool(self.tray_var.get()))
                   ).pack(anchor="w", pady=2)
        self.startmin_var = tk.BooleanVar(
            value=bool(self.settings.get("start_minimized", False)))
        dark_check(body, "Start minimized to tray", self.startmin_var,
                   command=lambda: self.set_setting(
                       "start_minimized", bool(self.startmin_var.get()))
                   ).pack(anchor="w", pady=2)
        if not TRAY_OK:
            tk.Label(body, text="Tray needs:  pip install pystray pillow",
                     bg=COLOR_CARD, fg=COLOR_WARN,
                     font=(FONT_FAMILY, 8)).pack(anchor="w", pady=(4, 0))

        # ---- OBS Studio ------------------------------------------------------
        sec, body = self._make_section(
            wrap, "🎬  OBS Studio",
            "OBS 28+: enable Tools > WebSocket Server Settings")
        sec.grid(row=1, column=1, sticky="nsew", **pad)

        self.obs_enabled_var = tk.BooleanVar(
            value=bool(self.settings.get("obs_enabled", False)))
        dark_check(body, "Enable OBS integration", self.obs_enabled_var,
                   command=lambda: self.set_setting(
                       "obs_enabled", bool(self.obs_enabled_var.get()))
                   ).pack(anchor="w", pady=(0, 6))

        grid = tk.Frame(body, bg=COLOR_CARD)
        grid.pack(fill="x")
        grid.grid_columnconfigure(1, weight=1)
        self.obs_vars = {}
        for r, (key, label, secret) in enumerate((
                ("obs_host", "Host", False), ("obs_port", "Port", False),
                ("obs_password", "Password", True),
                ("obs_mic", "Mic input name", False),
                ("obs_desktop", "Desktop input name", False))):
            tk.Label(grid, text=label, bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                     font=(FONT_FAMILY, 8)).grid(row=r, column=0, sticky="w",
                                                 pady=2)
            var = tk.StringVar(value=str(self.settings.get(key, "")))
            ent = dark_entry(grid, var, 9)
            if secret:
                ent.configure(show="•")
            ent.grid(row=r, column=1, sticky="ew", padx=(8, 0), pady=2,
                     ipady=2)
            var.trace_add("write",
                          lambda *_a, k=key, v=var: self.on_obs_field(k, v))
            self.obs_vars[key] = var
        brow = tk.Frame(body, bg=COLOR_CARD)
        brow.pack(fill="x", pady=(8, 0))
        make_button(brow, "Test connection", self.test_obs,
                    small=True).pack(side="left")
        if not WEBSOCKET_OK:
            tk.Label(body, text="Needs:  pip install websocket-client",
                     bg=COLOR_CARD, fg=COLOR_WARN,
                     font=(FONT_FAMILY, 8)).pack(anchor="w", pady=(6, 0))

        # ---- Auto profiles -----------------------------------------------
        sec, body = self._make_section(
            wrap, "🪄  Auto Profiles",
            "Switch profile automatically by the active window")
        sec.grid(row=2, column=0, sticky="nsew", **pad)

        self.autoprof_var = tk.BooleanVar(
            value=bool(self.settings.get("auto_profiles_enabled", False)))
        dark_check(body, "Enable per-app auto profiles", self.autoprof_var,
                   command=lambda: self.set_setting(
                       "auto_profiles_enabled", bool(self.autoprof_var.get()))
                   ).pack(anchor="w", pady=(0, 4))
        self.fg_app_lbl = tk.Label(body, text="Active app: —", bg=COLOR_CARD,
                                   fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 8))
        self.fg_app_lbl.pack(anchor="w", pady=(0, 4))

        lrow = tk.Frame(body, bg=COLOR_CARD)
        lrow.pack(fill="x")
        self.rules_list = tk.Listbox(lrow, height=5, bg=COLOR_BG_ALT,
                                     fg=COLOR_TEXT, relief="flat",
                                     font=(FONT_FAMILY, 9),
                                     highlightthickness=1,
                                     highlightbackground=COLOR_BORDER,
                                     selectbackground=COLOR_ACCENT,
                                     selectforeground=COLOR_ACCENT_FG,
                                     activestyle="none")
        self.rules_list.pack(side="left", fill="both", expand=True)
        rbtns = tk.Frame(lrow, bg=COLOR_CARD)
        rbtns.pack(side="left", fill="y", padx=(6, 0))
        make_button(rbtns, "＋ Add", self.add_rule, small=True).pack(fill="x",
                                                                    pady=1)
        make_button(rbtns, "🗑", self.remove_rule, small=True).pack(fill="x",
                                                                   pady=1)
        self.refresh_rules_list()

        # ---- Device / firmware ---------------------------------------------
        sec, body = self._make_section(wrap, "🧠  Device & Firmware",
                                       "Requires firmware v2.1+ on the deck")
        sec.grid(row=2, column=1, sticky="nsew", **pad)

        self.fw_version_lbl = tk.Label(body, text="Firmware: unknown",
                                       bg=COLOR_CARD, fg=COLOR_TEXT,
                                       font=(FONT_FAMILY, 9))
        self.fw_version_lbl.pack(anchor="w", pady=1)
        self.fw_ip_lbl = tk.Label(body, text="Device IP: unknown",
                                  bg=COLOR_CARD, fg=COLOR_TEXT,
                                  font=(FONT_FAMILY, 9))
        self.fw_ip_lbl.pack(anchor="w", pady=1)
        self.wake_lbl = tk.Label(body, text=self._wake_text(), bg=COLOR_CARD,
                                 fg=COLOR_TEXT, font=(FONT_FAMILY, 9),
                                 justify="left", anchor="w")
        self.wake_lbl.pack(anchor="w", pady=1)
        self.wake_var = tk.BooleanVar(
            value=bool(self.settings.get("wake_this_pc", True)))
        dark_check(body, "KEY8 turns on the PC the deck is plugged into",
                   self.wake_var, command=self.on_wake_toggle
                   ).pack(anchor="w", pady=(4, 0))

        grid = tk.Frame(body, bg=COLOR_CARD)
        grid.pack(fill="x", pady=(8, 0))
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        make_button(grid, "🔎 Check version", self.check_firmware,
                    small=True).grid(row=0, column=0, sticky="ew",
                                     padx=(0, 4), pady=2)
        make_button(grid, "🔁 Restart device", self.restart_device,
                    small=True).grid(row=0, column=1, sticky="ew",
                                     padx=(4, 0), pady=2)
        make_button(grid, "⬆ Update firmware (OTA)…", self.update_firmware,
                    small=True).grid(row=1, column=0, columnspan=2,
                                     sticky="ew", pady=2)

        # ---- Configuration ---------------------------------------------------
        sec, body = self._make_section(wrap, "🗂  Configuration",
                                       "Back up, restore or reset your setup")
        sec.grid(row=3, column=0, columnspan=2, sticky="nsew", **pad)

        tk.Label(body, text=CONFIG_FILE, bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                 font=("Consolas", 8), anchor="w").pack(fill="x", pady=(0, 8))
        grid = tk.Frame(body, bg=COLOR_CARD)
        grid.pack(fill="x")
        for i in range(4):
            grid.grid_columnconfigure(i, weight=1)
        make_button(grid, "⬇ Import…", self.import_config, small=True).grid(
            row=0, column=0, sticky="ew", padx=2)
        make_button(grid, "⬆ Export…", self.export_config, small=True).grid(
            row=0, column=1, sticky="ew", padx=2)
        make_button(grid, "📂 Open Folder", self.open_config_folder,
                    small=True).grid(row=0, column=2, sticky="ew", padx=2)
        make_button(grid, "⚠ Reset All", self.reset_all, "danger",
                    small=True).grid(row=0, column=3, sticky="ew", padx=2)

    # -- generic setting write-through -------------------------------------
    def set_setting(self, key, value):
        self.settings[key] = value
        self.schedule_save()

    # -- connection handlers -------------------------------------------------
    def refresh_ports(self):
        values = ["Auto"]
        if SERIAL_OK:
            try:
                for p in serial.tools.list_ports.comports():
                    values.append(f"{p.device} — {p.description}")
            except Exception:
                pass
        self.port_combo["values"] = values
        cur = str(self.settings.get("port", "auto"))
        if cur.lower() == "auto":
            self.port_var.set("Auto")
        else:
            for v in values[1:]:
                if v.startswith(cur):
                    self.port_var.set(v)
                    break
            else:
                self.port_var.set(cur)

    def on_port_selected(self, _event=None):
        v = self.port_var.get()
        self.settings["port"] = "auto" if v == "Auto" else v.split(" — ")[0]
        self._reconnect_request = True
        self.schedule_save()
        self.log(f"Serial port set to {self.settings['port']}.", "info")

    def on_baud_selected(self, _event=None):
        try:
            self.settings["baud"] = int(self.baud_var.get())
        except ValueError:
            return
        self._reconnect_request = True
        self.schedule_save()

    def on_delay_changed(self, *_args):
        try:
            val = int(self.delay_var.get())
        except ValueError:
            return
        self.settings["reconnect_delay"] = max(1, min(15, val))
        self.schedule_save()

    def force_reconnect(self):
        self._reconnect_request = True
        self.log("Reconnect requested.", "info")

    # -- appearance handlers ---------------------------------------------------
    def on_theme_selected(self, _event=None):
        self.settings["theme"] = self.theme_var.get()
        self.schedule_save()
        self.root.after(10, self.rebuild_ui)

    def pick_custom_color(self, field, swatch):
        current = (self.settings.get("custom_colors") or {}).get(field)
        rgb, hexval = colorchooser.askcolor(color=current, parent=self.root)
        if not hexval:
            return
        colors = dict(self.settings.get("custom_colors") or {})
        colors[field] = hexval
        self.settings["custom_colors"] = colors
        swatch.itemconfigure("chip", fill=hexval)
        self.schedule_save()
        if self.settings.get("theme") == "Custom":
            self.root.after(10, self.rebuild_ui)

    def on_anim_selected(self, _event=None):
        self.settings["animation"] = self.anim_var.get()
        self.fx.set_mode(self.settings["animation"])
        self.schedule_save()

    def on_speed_change(self, value):
        try:
            spd = float(value)
        except ValueError:
            return
        self.settings["animation_speed"] = spd
        self.fx.speed = spd
        self.schedule_save()

    def on_topmost_toggle(self):
        self.settings["always_on_top"] = bool(self.topmost_var.get())
        self.root.attributes("-topmost", self.settings["always_on_top"])
        self.schedule_save()

    def on_autostart_toggle(self):
        want = bool(self.autostart_var.get())
        if set_autostart(want):
            self.log("Autostart " + ("enabled." if want else "disabled."), "ok")
        else:
            self.autostart_var.set(not want)
            self.log("Could not change the autostart registry entry.", "error")

    def apply_settings_effects(self):
        self.root.attributes("-topmost",
                             bool(self.settings.get("always_on_top", False)))
        self.fx.speed = float(self.settings.get("animation_speed", 1.0))
        self.fx.set_mode(self.settings.get("animation", "Particles"))

    # -- OBS handlers ------------------------------------------------------------
    def on_obs_field(self, key, var):
        val = var.get()
        if key == "obs_port":
            try:
                val = int(val)
            except ValueError:
                return
        self.settings[key] = val
        self.schedule_save()

    def test_obs(self):
        def work():
            try:
                self.obs.close()
                self.obs._connect()
                ver = self.obs.request("GetVersion")
                self.log("OBS connected - version "
                         f"{ver.get('obsVersion', '?')} / websocket "
                         f"{ver.get('obsWebSocketVersion', '?')}", "ok")
                self.show_toast("OBS OK ✓")
            except Exception as e:
                self.log(f"OBS connection failed: {e}", "error")
        threading.Thread(target=work, daemon=True).start()

    # -- auto profile handlers -----------------------------------------------
    def refresh_rules_list(self):
        self.rules_list.delete(0, "end")
        for r in self.settings.get("auto_profile_rules", []):
            self.rules_list.insert(
                "end", f"{r.get('process', '?')}  →  {r.get('profile', '?')}")

    def add_rule(self):
        proc = ask_text(self.root, "Auto profile rule",
                        "Process name (e.g. obs64.exe).\n"
                        f"Current active app: {get_foreground_process() or '?'}")
        if not proc:
            return
        with self.config_lock:
            profiles = list(self.config["profiles"])
        dlg = tk.Toplevel(self.root)
        dlg.configure(bg=COLOR_BG)
        dlg.title("Choose profile")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        tk.Label(dlg, text=f"Profile to activate for {proc}:", bg=COLOR_BG,
                 fg=COLOR_TEXT, font=(FONT_FAMILY, 10)).pack(padx=20,
                                                             pady=(16, 6))
        pvar = tk.StringVar(value=profiles[0])
        ttk.Combobox(dlg, textvariable=pvar, values=profiles,
                     state="readonly", font=(FONT_FAMILY, 10)).pack(
            fill="x", padx=20, ipady=2)

        def ok():
            rules = list(self.settings.get("auto_profile_rules", []))
            rules.append({"process": proc.strip().lower(),
                          "profile": pvar.get()})
            self.settings["auto_profile_rules"] = rules
            self.refresh_rules_list()
            self.schedule_save()
            dlg.destroy()

        make_button(dlg, "Add rule", ok, "accent",
                    small=True).pack(pady=(12, 16))
        dlg.update_idletasks()
        px, py = self.root.winfo_rootx(), self.root.winfo_rooty()
        dlg.geometry(f"+{px + 200}+{py + 200}")
        dlg.grab_set()

    def remove_rule(self):
        sel = self.rules_list.curselection()
        if not sel:
            return
        rules = list(self.settings.get("auto_profile_rules", []))
        if sel[0] < len(rules):
            del rules[sel[0]]
            self.settings["auto_profile_rules"] = rules
            self.refresh_rules_list()
            self.schedule_save()

    # -- device / firmware handlers -----------------------------------------
    def serial_send(self, line):
        self.serial_tx.put(line)

    def check_firmware(self):
        self.serial_send("VERSION?")
        self.serial_send("IP?")
        self.serial_send("MAC?")
        self.log("Asked the device for its firmware version…", "info")

    # -- KEY8 power-on target: the PC the deck is plugged into ---------------
    def detect_local_wake(self):
        adapter = detect_wake_adapter()
        if not adapter:
            self.log("Could not find this PC's network adapter - the KEY8 "
                     "power-on target was not changed.", "warn")
            return
        self.local_wake = adapter
        self.log(f"This PC's network adapter: {adapter['desc'] or adapter['name']}"
                 f" ({adapter['mac']})", "info")
        for warning in wake_readiness(adapter):
            self.log(f"Power-on check: {warning}", "warn")
        self.ui_queue.put(("device_info", None, None))
        self.push_wake_target()

    def push_wake_target(self):
        """Tell the deck to wake this PC. Returns True if a command was sent."""
        if self.local_wake and self.settings.get("wake_this_pc", True):
            self.serial_send("SETMAC:" + self.local_wake["mac"])
            return True
        return False

    def on_wake_toggle(self):
        self.set_setting("wake_this_pc", bool(self.wake_var.get()))
        self.push_wake_target()

    def _wake_text(self):
        here = self.local_wake["mac"] if self.local_wake else "detecting…"
        if not self.device_wake_mac:
            deck = "unknown (needs deck firmware v2.2+)"
        elif self.local_wake and self.device_wake_mac == self.local_wake["mac"]:
            deck = f"{self.device_wake_mac}  ✓ this PC"
        else:
            deck = f"{self.device_wake_mac}  (another PC)"
        return f"This PC: {here}\nKEY8 power-on wakes: {deck}"

    def restart_device(self):
        self.serial_send("REBOOT")
        self.log("Restart command sent to the device.", "info")

    def update_firmware(self):
        if not self.device_ip:
            messagebox.showinfo(
                "Device IP unknown",
                "Click 'Check version' first (needs firmware v2.1+ and the "
                "device connected over USB), or make sure the deck is on WiFi.")
            return
        path = filedialog.askopenfilename(
            title="Choose firmware .bin",
            filetypes=[("Firmware binary", "*.bin"), ("All files", "*.*")])
        if not path:
            return
        if not messagebox.askyesno(
                "Update firmware",
                f"Send\n{os.path.basename(path)}\nto the deck at "
                f"{self.device_ip} over WiFi?\n\nDo not unplug the device "
                "during the update."):
            return

        dlg = tk.Toplevel(self.root)
        dlg.configure(bg=COLOR_BG)
        dlg.title("Firmware update")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        status = tk.Label(dlg, text="Starting…", bg=COLOR_BG, fg=COLOR_TEXT,
                          font=(FONT_FAMILY, 10), width=48, anchor="w")
        status.pack(padx=20, pady=(16, 6))
        bar = ttk.Progressbar(dlg, length=360, maximum=100)
        bar.pack(padx=20, pady=(0, 16))
        dlg.update_idletasks()
        px, py = self.root.winfo_rootx(), self.root.winfo_rooty()
        dlg.geometry(f"+{px + 240}+{py + 240}")

        def log_cb(text):
            self.root.after(0, lambda: status.configure(text=text))
            self.log(f"OTA: {text}", "info")

        def progress_cb(frac):
            self.root.after(0, lambda: bar.configure(value=frac * 100))

        def work():
            try:
                ota_update(self.device_ip, path, log_cb, progress_cb)
                self.log("Firmware update finished - device rebooting.", "ok")
                self.root.after(0, lambda: status.configure(
                    text="Done! Device is rebooting."))
            except Exception as e:
                self.log(f"Firmware update failed: {e}", "error")
                self.root.after(0, lambda: status.configure(
                    text=f"Failed: {e}"))
            self.root.after(4000, dlg.destroy)

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------
    # Import / export / reset
    # ------------------------------------------------------------------
    def open_config_folder(self):
        os.startfile(BASE_DIR)

    def export_config(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("JSON files", "*.json")],
            initialfile="streamdeck_config_export.json")
        if not path:
            return
        with self.config_lock:
            data = copy.deepcopy(self.config)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            self.log(f"Exported config to {path}", "ok")
            self.show_toast("Exported ✓")
        except Exception as e:
            messagebox.showerror("Export failed", str(e))

    def import_config(self):
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            messagebox.showerror("Import failed", str(e))
            return
        with self.config_lock:
            if "profiles" in data:
                for name, prof in data.get("profiles", {}).items():
                    self.config["profiles"][str(name)] = normalize_profile(prof)
                active = data.get("active_profile")
                if active in self.config["profiles"]:
                    self.config["active_profile"] = active
            else:
                self.config["profiles"][self.config["active_profile"]] = \
                    normalize_profile(data)
        self.refresh_profile_combo()
        self.refresh_all_cards()
        self._update_profile_label()
        self.schedule_save()
        self.log(f"Imported config from {path}", "ok")

    def reset_all(self):
        if not messagebox.askyesno(
                "Reset everything",
                "Reset ALL profiles, keys and settings to factory defaults?\n"
                "A backup is kept as streamdeck_config.json.bak"):
            return
        with self.config_lock:
            self.config = factory_config()
            self.settings = self.config["settings"]
        self.save_config_file()
        self.rebuild_ui()
        self.log("Configuration reset to factory defaults.", "warn")

    # ------------------------------------------------------------------
    # Log tab
    # ------------------------------------------------------------------
    def build_log_tab(self):
        bar = tk.Frame(self.log_tab, bg=COLOR_BG)
        bar.pack(fill="x", padx=6, pady=(12, 6))
        make_button(bar, "Clear", self.clear_log, small=True).pack(side="left")
        make_button(bar, "Copy All", self.copy_log, small=True).pack(
            side="left", padx=6)
        self.autoscroll_var = tk.BooleanVar(
            value=bool(self.settings.get("log_autoscroll", True)))
        dark_check(bar, "Auto-scroll", self.autoscroll_var,
                   command=lambda: self.set_setting(
                       "log_autoscroll", bool(self.autoscroll_var.get())),
                   bg=COLOR_BG).pack(side="right")

        wrap = tk.Frame(self.log_tab, bg=COLOR_BG)
        wrap.pack(fill="both", expand=True, padx=6, pady=(0, 10))
        self.log_box = tk.Text(wrap, bg=COLOR_BG_ALT, fg=COLOR_TEXT,
                               insertbackground=COLOR_TEXT, relief="flat",
                               font=("Consolas", 9), highlightthickness=1,
                               highlightbackground=COLOR_BORDER, padx=10,
                               pady=8, state="disabled", wrap="word")
        scroll = ttk.Scrollbar(wrap, orient="vertical",
                               command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log_box.pack(side="left", fill="both", expand=True)

        self.log_box.tag_configure("time", foreground=COLOR_SUBTEXT)
        self.log_box.tag_configure("info", foreground=COLOR_TEXT)
        self.log_box.tag_configure("ok", foreground=COLOR_ACCENT)
        self.log_box.tag_configure("warn", foreground=COLOR_WARN)
        self.log_box.tag_configure("error", foreground=COLOR_DANGER)

    def clear_log(self):
        self.log_history = []
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def copy_log(self):
        text = self.log_box.get("1.0", "end-1c")
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.show_toast("Log copied ✓")

    def _render_log_line(self, text, level):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{time.strftime('%H:%M:%S')}] ", "time")
        self.log_box.insert("end", text + "\n",
                            level if level in ("info", "ok", "warn", "error")
                            else "info")
        if float(self.log_box.index("end-1c").split(".")[0]) > 800:
            self.log_box.delete("1.0", "200.0")
        if self.autoscroll_var.get():
            self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # ------------------------------------------------------------------
    # Cross-thread event pump / status / toast
    # ------------------------------------------------------------------
    def log(self, text, level="info"):
        self.ui_queue.put(("log", text, level))

    def emit_status(self, text, state):
        self.ui_queue.put(("status", text, state))

    def process_queue(self):
        try:
            while True:
                kind, a, b = self.ui_queue.get_nowait()
                try:
                    if kind == "log":
                        self.log_history.append((a, b))
                        if len(self.log_history) > 400:
                            self.log_history = self.log_history[-300:]
                        self._render_log_line(a, b)
                    elif kind == "status":
                        self._set_status(a, b)
                    elif kind == "flash":
                        self._do_flash(a)
                    elif kind == "device_key":
                        self.handle_device_key(a, b)
                    elif kind == "tray":
                        self.handle_tray(a)
                    elif kind == "obs_status":
                        self._update_obs_badge()
                    elif kind == "auto_profile":
                        self.switch_profile(a, save=False)
                        self.show_toast(f"Auto profile: {a}")
                    elif kind == "fg_app":
                        self.fg_app_lbl.configure(
                            text=f"Active app: {a or '—'}")
                    elif kind == "device_info":
                        self.fw_version_lbl.configure(
                            text=f"Firmware: {self.device_version}")
                        self.fw_ip_lbl.configure(
                            text=f"Device IP: {self.device_ip or 'unknown'}")
                        self.wake_lbl.configure(text=self._wake_text())
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self.running:
            self.root.after(80, self.process_queue)

    def _set_status(self, text, state):
        self.status_var.set(text)
        color = {"ok": COLOR_ACCENT, "warn": COLOR_WARN}.get(state, COLOR_DANGER)
        self.status_dot.itemconfig(self.status_dot_id, fill=color)
        self.sb_dot.itemconfig(self.sb_dot_id, fill=color)

    def _update_obs_badge(self):
        if not self.settings.get("obs_enabled"):
            self.obs_badge.configure(text="")
            return
        if not self.obs.identified:
            self.obs_badge.configure(text="OBS: offline", fg=COLOR_SUBTEXT)
            return
        parts = ["OBS ✓"]
        if self.obs.record_active:
            parts.append(f"🔴 REC {self.obs.record_timecode}")
        if self.obs.stream_active:
            parts.append("📡 LIVE")
        self.obs_badge.configure(
            text="   ".join(parts),
            fg=COLOR_DANGER if (self.obs.record_active
                                or self.obs.stream_active) else COLOR_SUBTEXT)

    def show_toast(self, text):
        self.toast_lbl.configure(text=text)
        if self._toast_job:
            try:
                self.root.after_cancel(self._toast_job)
            except ValueError:
                pass
        self._toast_job = self.root.after(
            2600, lambda: self.toast_lbl.configure(text=""))

    def animate(self):
        if not self.running:
            return
        try:
            if (self.root.state() == "normal"
                    and self.notebook.index(self.notebook.select()) == 0):
                self.fx.tick()
        except tk.TclError:
            return
        self.root.after(33, self.animate)

    # ------------------------------------------------------------------
    # Background watchers
    # ------------------------------------------------------------------
    def foreground_watcher(self):
        last_proc = ""
        while self.running:
            time.sleep(2)
            try:
                proc = get_foreground_process()
            except Exception:
                proc = ""
            if proc != last_proc:
                last_proc = proc
                self.ui_queue.put(("fg_app", proc, None))
                if self.settings.get("auto_profiles_enabled") and proc:
                    for rule in self.settings.get("auto_profile_rules", []):
                        if rule.get("process", "").lower() == proc:
                            target = rule.get("profile")
                            with self.config_lock:
                                known = target in self.config["profiles"]
                                current = self.config["active_profile"]
                            if known and target != current:
                                self.ui_queue.put(("auto_profile", target,
                                                   None))
                            break

    # ------------------------------------------------------------------
    # Serial handling
    # ------------------------------------------------------------------
    def find_esp32_ports(self):
        keywords = ["esp32", "usb serial", "usb jtag", "cp210", "ch340",
                    "acm", "usb"]
        matches = []
        try:
            for port in serial.tools.list_ports.comports():
                desc = (port.description or "").lower()
                hwid = (port.hwid or "").lower()
                if any(k in desc or k in hwid for k in keywords):
                    matches.append(port.device)
        except Exception:
            pass
        return matches

    def _handle_serial_line(self, line):
        up = line.upper()
        if up.startswith("KEY"):
            parts = up.split(":")
            key = parts[0].strip()
            kind = "long" if len(parts) > 1 and parts[1].strip() == "LONG" \
                else "press"
            self.log(f"Device: {line}", "info")
            self.ui_queue.put(("device_key", key, kind))
        elif up.startswith("VERSION:"):
            self.device_version = line.split(":", 1)[1].strip()
            self.log(f"Device firmware: {self.device_version}", "ok")
            self.ui_queue.put(("device_info", None, None))
        elif up.startswith("IP:"):
            self.device_ip = line.split(":", 1)[1].strip()
            self.ui_queue.put(("device_info", None, None))
        elif up.startswith("MAC:"):
            mac = up.split(":", 1)[1].strip()
            if mac == "ERR":
                self.log("The deck rejected the power-on target.", "error")
                return
            self.device_wake_mac = mac
            mine = bool(self.local_wake) and mac == self.local_wake["mac"]
            self.log(f"KEY8 power-on target: {mac}"
                     + (" (this PC)" if mine else ""), "ok" if mine else "info")
            self.ui_queue.put(("device_info", None, None))
        else:
            self.log(f"Device: {line}", "info")

    def serial_loop(self):
        if not SERIAL_OK:
            self.emit_status("pyserial missing — pip install pyserial", "err")
            self.log("pyserial is not installed. Run:  pip install pyserial",
                     "error")
            return

        announced_missing = False
        while self.running:
            port_pref = str(self.settings.get("port", "auto"))
            baud = int(self.settings.get("baud", 115200) or 115200)
            delay = max(1, int(self.settings.get("reconnect_delay", 2) or 2))
            self._reconnect_request = False

            ports = (self.find_esp32_ports() if port_pref.lower() == "auto"
                     else [port_pref])
            if not ports:
                if not announced_missing:
                    self.log("No ESP32-like device found. Waiting…", "warn")
                    announced_missing = True
                self.emit_status("Device not found — scanning…", "err")
                time.sleep(delay)
                continue

            connected = False
            for port in ports:
                if not self.running:
                    return
                try:
                    self.emit_status(f"Connecting to {port}…", "warn")
                    with serial.Serial(port, baud, timeout=1) as ser:
                        connected = True
                        announced_missing = False
                        self.emit_status(f"Connected · {port} @ {baud}", "ok")
                        self.log(f"Connected to {port} @ {baud} baud.", "ok")
                        time.sleep(1.5)
                        try:
                            ser.reset_input_buffer()
                        except Exception:
                            pass
                        self.serial_send("VERSION?")
                        self.serial_send("IP?")
                        if not self.push_wake_target():
                            self.serial_send("MAC?")
                        while self.running and not self._reconnect_request:
                            try:
                                while True:
                                    out = self.serial_tx.get_nowait()
                                    ser.write((out + "\n").encode())
                            except queue.Empty:
                                pass
                            line = ser.readline().decode(errors="ignore").strip()
                            if line:
                                self._handle_serial_line(line)
                    if self._reconnect_request:
                        self.log("Reconnecting…", "warn")
                    break
                except serial.SerialException as e:
                    msg = str(e)
                    if "Access is denied" in msg or "PermissionError" in msg:
                        self.log(f"{port} is busy — close Arduino Serial "
                                 "Monitor or any other app using it.", "error")
                    else:
                        self.log(f"Serial error on {port}: {e}", "error")
                    self.emit_status("Disconnected", "err")
                except Exception as e:
                    self.log(f"Unexpected serial error on {port}: {e}", "error")
                    self.emit_status("Error", "err")

            if not self.running:
                return
            if connected:
                self.emit_status("Disconnected — reconnecting…", "err")
            time.sleep(delay)

    # ------------------------------------------------------------------
    # Action execution
    # ------------------------------------------------------------------
    def handle_device_key(self, key, kind):
        with self.config_lock:
            entry = copy.deepcopy(
                self.config["profiles"][self.config["active_profile"]]
                .get(key))
        if entry is None:
            self.log(f"Unknown key: {key}", "warn")
            return
        if self.safe_mode:
            self._do_flash(key)
            self.log(f"SAFE MODE: {key} ({kind}) — action suppressed.", "warn")
            return
        if kind == "long":
            self.execute_action(key, "device", "long")
            return
        if entry.get("double"):
            pending = self._pending_press.pop(key, None)
            if pending:
                try:
                    self.root.after_cancel(pending)
                except ValueError:
                    pass
                self.execute_action(key, "device", "double")
            else:
                self._pending_press[key] = self.root.after(
                    DOUBLE_PRESS_MS, lambda: self._fire_pending(key))
        else:
            self.execute_action(key, "device", "press")

    def _fire_pending(self, key):
        self._pending_press.pop(key, None)
        self.execute_action(key, "device", "press")

    def execute_action(self, key, source="device", variant="press"):
        with self.config_lock:
            entry = copy.deepcopy(
                self.config["profiles"][self.config["active_profile"]]
                .get(key))
        if entry is None:
            self.log(f"Unknown key: {key}", "warn")
            return
        name = entry.get("name") or "unnamed"
        if not entry.get("enabled", True):
            self.log(f"{key} ({name}) is disabled — ignored.", "warn")
            return

        if variant in ("long", "double") and entry.get(variant):
            action = entry[variant]
        else:
            action = {k: entry.get(k) for k in
                      ("type", "value", "param", "delay_ms", "admin", "steps")}
        self.ui_queue.put(("flash", key, None))
        label = key if variant == "press" else f"{key} ({variant})"
        self.log(f"{label} → {name}", "info")
        threading.Thread(target=self.run_action_now, args=(action, label),
                         daemon=True).start()

    def run_action_now(self, action, label):
        """Execute an action dict on a worker thread."""
        try:
            delay = int(action.get("delay_ms", 0) or 0)
            if delay > 0:
                time.sleep(min(delay, 60000) / 1000)
            if action.get("type") == "multi":
                steps = action.get("steps") or []
                if not steps:
                    self.log(f"{label}: multi-action has no steps.", "warn")
                    return
                for i, step in enumerate(steps, 1):
                    self._dispatch(step, f"{label} step {i}")
                    wait = int(step.get("wait_ms", 0) or 0)
                    if wait > 0:
                        time.sleep(min(wait, 60000) / 1000)
                self.log(f"{label}: finished {len(steps)} steps.", "ok")
            else:
                self._dispatch(action, label)
        except Exception as e:
            self.log(f"{label} failed: {e}", "error")

    def _dispatch(self, action, label):
        t = action.get("type", "path")
        raw_value = action.get("value") or ""
        v = raw_value.strip()
        param = (action.get("param") or "").strip()
        if t in ("path", "folder", "command"):
            v = os.path.expandvars(v)
        if not v:
            self.log(f"{label}: nothing configured — skipped.", "warn")
            return

        if t == "path":
            if not os.path.exists(v):
                self.log(f"{label}: path not found: {v}", "error")
                return
            # launch with the file's own folder as working directory -
            # apps like OBS refuse to start without it
            workdir = os.path.dirname(v) or None
            verb = "runas" if action.get("admin") else "open"
            ret = ctypes.windll.shell32.ShellExecuteW(None, verb, v, None,
                                                      workdir, 1)
            if ret <= 32:
                self.log(f"{label}: Windows refused to launch it "
                         f"(ShellExecute code {ret}).", "error")
                return
            self.log(f"{label}: launched {os.path.basename(v)}", "ok")
        elif t == "folder":
            if os.path.isdir(v):
                os.startfile(v)
                self.log(f"{label}: opened folder {v}", "ok")
            else:
                self.log(f"{label}: folder not found: {v}", "error")
        elif t == "url":
            if v.lower().startswith(("http://", "https://")):
                webbrowser.open(v)
            elif "://" in v or v.lower().startswith(("mailto:", "ms-settings")):
                os.startfile(v)
            else:
                webbrowser.open("https://" + v)
            self.log(f"{label}: opened {v}", "ok")
        elif t == "command":
            if action.get("admin"):
                ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe",
                                                    "/c " + v, None, 1)
            else:
                subprocess.Popen(v, shell=True)
            self.log(f"{label}: command started.", "ok")
        elif t == "hotkey":
            press_hotkey(v)
            self.log(f"{label}: pressed {v}", "ok")
        elif t == "text":
            type_text(raw_value)
            self.log(f"{label}: typed {len(raw_value)} characters.", "ok")
        elif t == "media":
            vk = MEDIA_ACTIONS.get(v)
            if vk is None:
                self.log(f"{label}: unknown media action '{v}'", "error")
                return
            tap_vk(vk)
            self.log(f"{label}: {v}", "ok")
        elif t == "system":
            run_system_action(v)
            self.log(f"{label}: {v}", "ok")
        elif t == "obs":
            self.obs.execute(v, param)
            self.log(f"{label}: OBS {v}" + (f" [{param}]" if param else ""),
                     "ok")
        else:
            self.log(f"{label}: unknown action type '{t}'", "error")

    def test_all(self):
        def run():
            for i in range(1, KEY_COUNT + 1):
                if not self.running:
                    return
                self.execute_action(f"KEY{i}", source="test")
                time.sleep(0.7)
        self.log("Testing all keys…", "info")
        threading.Thread(target=run, daemon=True).start()

    # ------------------------------------------------------------------
    # Close / quit
    # ------------------------------------------------------------------
    def on_close(self):
        if self.settings.get("tray_on_close", True) and TRAY_OK \
                and self.tray_icon:
            self.root.withdraw()
            self.log("Still running in the system tray. "
                     "Right-click the tray icon to exit.", "info")
            return
        self.quit_app()

    def quit_app(self):
        if self.dirty and not self.settings.get("auto_save", True):
            self.save_config_file()
        self.running = False
        try:
            self.obs.stop()
        except Exception:
            pass
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    StreamDeckApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
