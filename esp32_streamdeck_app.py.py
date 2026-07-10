import os
import sys
import json
import time
import copy
import queue
import threading
import subprocess
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import serial
import serial.tools.list_ports


BAUD_RATE = 115200
RECONNECT_DELAY = 2
KEY_COUNT = 9
GRID_COLS = 3
APP_VERSION = "2.0"

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
COLOR_BG        = "#0d1117"
COLOR_BG_ALT    = "#010409"
COLOR_CARD      = "#161b22"
COLOR_BORDER    = "#30363d"
COLOR_TEXT      = "#e6edf3"
COLOR_SUBTEXT   = "#8b949e"
COLOR_ACCENT    = "#00e5a0"
COLOR_ACCENT_2  = "#58a6ff"
COLOR_DANGER    = "#f85149"
COLOR_WARN      = "#d29922"

FONT_FAMILY = "Segoe UI"

TYPE_ICONS = {"path": "📁", "url": "🔗", "command": "⚡"}
TYPE_PLACEHOLDER = {
    "path": r"C:\Program Files\App\app.exe",
    "url": "https://example.com or steam://open/main",
    "command": r'"C:\path\to.exe" --flag',
}


def get_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()
CONFIG_FILE = os.path.join(BASE_DIR, "streamdeck_config.json")


DEFAULT_CONFIG = {
    "KEY1": {"name": "Discord", "type": "command",
             "value": r'"C:\Users\USERNAME\AppData\Local\Discord\Update.exe" --processStart Discord.exe'},
    "KEY2": {"name": "OBS", "type": "path",
             "value": r"C:\Program Files\obs-studio\bin\64bit\obs64.exe"},
    "KEY3": {"name": "Comet", "type": "path", "value": r"C:\Path\To\Comet.exe"},
    "KEY4": {"name": "SoundCloud", "type": "url", "value": "https://soundcloud.com"},
    "KEY5": {"name": "MovieBoxPro", "type": "url", "value": "https://www.movieboxpro.app"},
    "KEY6": {"name": "Steam", "type": "url", "value": "steam://open/main"},
    "KEY7": {"name": "Battle.net", "type": "path",
             "value": r"C:\Program Files (x86)\Battle.net\Battle.net Launcher.exe"},
    "KEY8": {"name": "Empty", "type": "path", "value": ""},
    "KEY9": {"name": "Empty", "type": "path", "value": ""},
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
class Tooltip:
    """Lightweight hover tooltip for any widget."""

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)

    def show(self, _event=None):
        if self.tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 6
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(
            self.tip, text=self.text, bg="#1c2530", fg=COLOR_TEXT,
            font=(FONT_FAMILY, 9), padx=8, pady=4, relief="solid", borderwidth=1
        ).pack()

    def hide(self, _event=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


def make_button(parent, text, command, kind="default"):
    palette = {
        "default": (COLOR_BORDER, COLOR_TEXT, "#3c4450"),
        "accent": (COLOR_ACCENT, "#00120b", "#33ffbb"),
        "danger": (COLOR_DANGER, "#210000", "#ff6b63"),
    }
    bg, fg, hover = palette.get(kind, palette["default"])
    btn = tk.Button(
        parent, text=text, command=command, bg=bg, fg=fg,
        activebackground=hover, activeforeground=fg, relief="flat",
        font=(FONT_FAMILY, 10), cursor="hand2", padx=14, pady=6, borderwidth=0,
    )
    return btn


class StreamDeckApp:
    def __init__(self, root):
        self.root = root
        self.root.title("ESP32 StreamDeck")
        self.root.geometry("1080x800")
        self.root.minsize(950, 700)

        self.running = True
        self.log_queue = queue.Queue()
        self.config_lock = threading.Lock()
        self.log_visible = True

        self.config = self.load_config()
        self.vars = {}
        self.cards = {}

        self.setup_style()
        self.build_ui()

        self.serial_thread = threading.Thread(target=self.serial_loop, daemon=True)
        self.serial_thread.start()

        self.root.after(100, self.process_log_queue)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------------
    # Styling
    # ------------------------------------------------------------------
    def setup_style(self):
        self.root.configure(bg=COLOR_BG)

        style = ttk.Style()
        style.theme_use("clam")

        style.configure("TCombobox",
                         fieldbackground=COLOR_BG_ALT,
                         background=COLOR_BORDER,
                         foreground=COLOR_TEXT,
                         arrowcolor=COLOR_TEXT,
                         bordercolor=COLOR_BORDER,
                         lightcolor=COLOR_BG_ALT,
                         darkcolor=COLOR_BG_ALT,
                         padding=4)
        style.map("TCombobox",
                  fieldbackground=[("readonly", COLOR_BG_ALT)],
                  foreground=[("readonly", COLOR_TEXT)])

        self.root.option_add("*TCombobox*Listbox*Background", COLOR_BG_ALT)
        self.root.option_add("*TCombobox*Listbox*Foreground", COLOR_TEXT)
        self.root.option_add("*TCombobox*Listbox*selectBackground", COLOR_ACCENT)
        self.root.option_add("*TCombobox*Listbox*selectForeground", "#00120b")
        self.root.option_add("*TCombobox*Listbox*font", (FONT_FAMILY, 9))

    # ------------------------------------------------------------------
    # Config persistence
    # ------------------------------------------------------------------
    def load_config(self):
        if not os.path.exists(CONFIG_FILE):
            self.save_config(DEFAULT_CONFIG)
            return copy.deepcopy(DEFAULT_CONFIG)

        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)

            for key, value in DEFAULT_CONFIG.items():
                if key not in data:
                    data[key] = copy.deepcopy(value)

            return data

        except Exception:
            return copy.deepcopy(DEFAULT_CONFIG)

    def save_config(self, data):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def build_ui(self):
        # ---- Header -----------------------------------------------------
        header = tk.Frame(self.root, bg=COLOR_BG)
        header.pack(fill="x", padx=24, pady=(22, 10))

        left = tk.Frame(header, bg=COLOR_BG)
        left.pack(side="left")

        title_row = tk.Frame(left, bg=COLOR_BG)
        title_row.pack(anchor="w")
        tk.Label(title_row, text="ESP32 StreamDeck", bg=COLOR_BG, fg=COLOR_ACCENT,
                 font=(FONT_FAMILY, 21, "bold")).pack(side="left")
        tk.Label(title_row, text=f"  v{APP_VERSION}", bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 10)).pack(side="left", anchor="s", pady=(0, 3))

        tk.Label(left, text="Companion app for your 9-key macro pad", bg=COLOR_BG,
                 fg=COLOR_SUBTEXT, font=(FONT_FAMILY, 10)).pack(anchor="w", pady=(2, 0))

        right = tk.Frame(header, bg=COLOR_BG)
        right.pack(side="right")
        self.status_dot = tk.Canvas(right, width=12, height=12, bg=COLOR_BG, highlightthickness=0)
        self.status_dot_id = self.status_dot.create_oval(1, 1, 11, 11, fill=COLOR_DANGER, outline="")
        self.status_dot.pack(side="left", padx=(0, 8))
        self.status_var = tk.StringVar(value="Searching for device...")
        tk.Label(right, textvariable=self.status_var, bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 10)).pack(side="left")

        tk.Frame(self.root, bg=COLOR_BORDER, height=1).pack(fill="x", padx=24)

        # ---- Toolbar ------------------------------------------------------
        toolbar = tk.Frame(self.root, bg=COLOR_BG)
        toolbar.pack(fill="x", padx=24, pady=12)

        btns_left = tk.Frame(toolbar, bg=COLOR_BG)
        btns_left.pack(side="left")

        save_btn = make_button(btns_left, "💾 Save", self.save_from_ui, "accent")
        save_btn.pack(side="left", padx=(0, 6))
        Tooltip(save_btn, "Save all key configurations")

        reload_btn = make_button(btns_left, "↻ Reload", self.reload_config)
        reload_btn.pack(side="left", padx=6)
        Tooltip(reload_btn, "Reload configuration from disk")

        import_btn = make_button(btns_left, "⬇ Import", self.import_config)
        import_btn.pack(side="left", padx=6)
        Tooltip(import_btn, "Load config from a JSON file")

        export_btn = make_button(btns_left, "⬆ Export", self.export_config)
        export_btn.pack(side="left", padx=6)
        Tooltip(export_btn, "Save config to a JSON file")

        folder_btn = make_button(btns_left, "📂 Folder", self.open_config_folder)
        folder_btn.pack(side="left", padx=6)
        Tooltip(folder_btn, "Open the folder containing streamdeck_config.json")

        test_all_btn = make_button(btns_left, "🧪 Test All", self.test_all)
        test_all_btn.pack(side="left", padx=6)
        Tooltip(test_all_btn, "Fire every key in sequence")

        btns_right = tk.Frame(toolbar, bg=COLOR_BG)
        btns_right.pack(side="right")

        self.log_toggle_btn = make_button(btns_right, "▾ Hide Log", self.toggle_log)
        self.log_toggle_btn.pack(side="right", padx=(6, 0))

        search_frame = tk.Frame(btns_right, bg=COLOR_BG_ALT, highlightthickness=1,
                                 highlightbackground=COLOR_BORDER)
        search_frame.pack(side="right", padx=(0, 10))
        tk.Label(search_frame, text="🔍", bg=COLOR_BG_ALT, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 10)).pack(side="left", padx=(8, 2))
        self.search_var = tk.StringVar()
        search_entry = tk.Entry(search_frame, textvariable=self.search_var, bg=COLOR_BG_ALT,
                                 fg=COLOR_TEXT, insertbackground=COLOR_TEXT, relief="flat",
                                 font=(FONT_FAMILY, 10), width=16)
        search_entry.pack(side="left", ipady=4, padx=(0, 8))
        search_entry.bind("<KeyRelease>", self.on_search)
        Tooltip(search_entry, "Highlight a key by name")

        # ---- Key grid -------------------------------------------------
        grid_frame = tk.Frame(self.root, bg=COLOR_BG)
        grid_frame.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        rows = (KEY_COUNT + GRID_COLS - 1) // GRID_COLS
        for c in range(GRID_COLS):
            grid_frame.grid_columnconfigure(c, weight=1, uniform="col")
        for r in range(rows):
            grid_frame.grid_rowconfigure(r, weight=1, uniform="row")

        for i in range(1, KEY_COUNT + 1):
            key = f"KEY{i}"
            row = (i - 1) // GRID_COLS
            col = (i - 1) % GRID_COLS
            self.create_key_card(grid_frame, key, row, col)

        # ---- Log panel --------------------------------------------------
        self.log_container = tk.Frame(self.root, bg=COLOR_BG)
        self.log_container.pack(fill="both", padx=24, pady=(0, 18))

        tk.Label(self.log_container, text="ACTIVITY LOG", bg=COLOR_BG, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 9, "bold")).pack(anchor="w", pady=(0, 4))

        self.log_box = tk.Text(
            self.log_container, height=7, bg=COLOR_BG_ALT, fg=COLOR_ACCENT,
            insertbackground=COLOR_TEXT, relief="flat", font=("Consolas", 9),
            highlightthickness=1, highlightbackground=COLOR_BORDER, padx=10, pady=8,
        )
        self.log_box.pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Key card widget
    # ------------------------------------------------------------------
    def create_key_card(self, parent, key, row, col):
        data = self.config.get(key, {"name": "", "type": "path", "value": ""})

        card = tk.Frame(parent, bg=COLOR_CARD, highlightthickness=1.5,
                         highlightbackground=COLOR_BORDER, highlightcolor=COLOR_BORDER)
        card.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")

        header = tk.Frame(card, bg=COLOR_CARD)
        header.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(header, text=key, bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        icon_var = tk.StringVar(value=TYPE_ICONS.get(data.get("type", "path"), "📁"))
        tk.Label(header, textvariable=icon_var, bg=COLOR_CARD, fg=COLOR_ACCENT,
                 font=(FONT_FAMILY, 14)).pack(side="right")

        tk.Label(card, text="NAME", bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(anchor="w", padx=14)
        name_var = tk.StringVar(value=data.get("name", ""))
        name_entry = tk.Entry(card, textvariable=name_var, bg=COLOR_BG_ALT, fg=COLOR_TEXT,
                               insertbackground=COLOR_TEXT, relief="flat",
                               font=(FONT_FAMILY, 12, "bold"), highlightthickness=1,
                               highlightbackground=COLOR_BORDER, highlightcolor=COLOR_ACCENT)
        name_entry.pack(fill="x", padx=14, pady=(2, 8), ipady=3)

        tk.Label(card, text="TYPE", bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(anchor="w", padx=14)
        type_var = tk.StringVar(value=data.get("type", "path"))
        type_combo = ttk.Combobox(card, textvariable=type_var, values=["path", "url", "command"],
                                   state="readonly", font=(FONT_FAMILY, 9))
        type_combo.pack(fill="x", padx=14, pady=(2, 8), ipady=2)

        tk.Label(card, text="VALUE", bg=COLOR_CARD, fg=COLOR_SUBTEXT,
                 font=(FONT_FAMILY, 8, "bold")).pack(anchor="w", padx=14)
        value_var = tk.StringVar(value=data.get("value", ""))
        value_entry = tk.Entry(card, textvariable=value_var, bg=COLOR_BG_ALT, fg=COLOR_TEXT,
                                insertbackground=COLOR_TEXT, relief="flat",
                                font=(FONT_FAMILY, 9), highlightthickness=1,
                                highlightbackground=COLOR_BORDER, highlightcolor=COLOR_ACCENT)
        value_entry.pack(fill="x", padx=14, pady=(2, 10), ipady=3)

        btn_row = tk.Frame(card, bg=COLOR_CARD)
        btn_row.pack(fill="x", padx=14, pady=(0, 14))
        browse_btn = make_button(btn_row, "Browse", lambda: self.browse_exe(key))
        browse_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        Tooltip(browse_btn, "Pick an .exe file")

        test_btn = make_button(btn_row, "Test ▶", lambda: self.execute_action(key), "accent")
        test_btn.pack(side="left", fill="x", expand=True, padx=(4, 0))
        Tooltip(test_btn, "Trigger this action now")

        def on_type_change(_e=None):
            icon_var.set(TYPE_ICONS.get(type_var.get(), "📁"))

        type_combo.bind("<<ComboboxSelected>>", on_type_change)

        self.vars[key] = {"name": name_var, "type": type_var, "value": value_var}
        self.cards[key] = {"frame": card, "icon_var": icon_var, "name_var": name_var}

    # ------------------------------------------------------------------
    # Search / highlight
    # ------------------------------------------------------------------
    def on_search(self, _event=None):
        term = self.search_var.get().strip().lower()
        for card in self.cards.values():
            name = card["name_var"].get().lower()
            match = bool(term) and term in name
            frame = card["frame"]
            if match:
                frame.configure(highlightbackground=COLOR_ACCENT_2, highlightthickness=2)
            else:
                frame.configure(highlightbackground=COLOR_BORDER, highlightthickness=1.5)

    # ------------------------------------------------------------------
    # Log panel toggle
    # ------------------------------------------------------------------
    def toggle_log(self):
        if self.log_visible:
            self.log_container.pack_forget()
            self.log_toggle_btn.config(text="▸ Show Log")
        else:
            self.log_container.pack(fill="both", padx=24, pady=(0, 18))
            self.log_toggle_btn.config(text="▾ Hide Log")
        self.log_visible = not self.log_visible

    # ------------------------------------------------------------------
    # Browse / Save / Reload
    # ------------------------------------------------------------------
    def browse_exe(self, key):
        file_path = filedialog.askopenfilename(
            title="Choose program",
            filetypes=[("Executable files", "*.exe"), ("All files", "*.*")]
        )
        if file_path:
            self.vars[key]["type"].set("path")
            self.vars[key]["value"].set(file_path)
            self.cards[key]["icon_var"].set(TYPE_ICONS["path"])

    def save_from_ui(self):
        new_config = {}
        for i in range(1, KEY_COUNT + 1):
            key = f"KEY{i}"
            new_config[key] = {
                "name": self.vars[key]["name"].get(),
                "type": self.vars[key]["type"].get(),
                "value": self.vars[key]["value"].get(),
            }

        with self.config_lock:
            self.config = new_config

        self.save_config(new_config)
        self.log("Configuration saved.")
        messagebox.showinfo("Saved", "Configuration saved successfully.")

    def reload_config(self):
        with self.config_lock:
            self.config = self.load_config()

        for key, data in self.config.items():
            if key in self.vars:
                self.vars[key]["name"].set(data.get("name", ""))
                self.vars[key]["type"].set(data.get("type", "path"))
                self.vars[key]["value"].set(data.get("value", ""))
                self.cards[key]["icon_var"].set(TYPE_ICONS.get(data.get("type", "path"), "📁"))

        self.log("Configuration reloaded.")

    def open_config_folder(self):
        os.startfile(BASE_DIR)

    def export_config(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
            initialfile="streamdeck_config_export.json",
        )
        if not path:
            return
        with self.config_lock:
            data = copy.deepcopy(self.config)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            self.log(f"Exported config to {path}")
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

        for i in range(1, KEY_COUNT + 1):
            key = f"KEY{i}"
            entry = data.get(key)
            if not entry or key not in self.vars:
                continue
            self.vars[key]["name"].set(entry.get("name", ""))
            self.vars[key]["type"].set(entry.get("type", "path"))
            self.vars[key]["value"].set(entry.get("value", ""))
            self.cards[key]["icon_var"].set(TYPE_ICONS.get(entry.get("type", "path"), "📁"))

        self.log(f"Imported config from {path}")
        messagebox.showinfo("Imported", "Config imported. Click Save to write it to disk.")

    # ------------------------------------------------------------------
    # Logging / status
    # ------------------------------------------------------------------
    def log(self, text):
        timestamp = time.strftime("%H:%M:%S")
        self.log_queue.put(f"[{timestamp}] {text}")

    def set_status(self, text):
        self.status_var.set(text)
        lower = text.lower()
        if "connected" in lower:
            color = COLOR_ACCENT
        elif "trying" in lower:
            color = COLOR_WARN
        else:
            color = COLOR_DANGER
        self.status_dot.itemconfig(self.status_dot_id, fill=color)

    def flash_card(self, key):
        card = self.cards.get(key)
        if not card:
            return
        frame = card["frame"]
        frame.configure(highlightbackground=COLOR_ACCENT, highlightthickness=2.5)
        self.root.after(
            450,
            lambda: frame.configure(highlightbackground=COLOR_BORDER, highlightthickness=1.5),
        )

    def process_log_queue(self):
        while not self.log_queue.empty():
            msg = self.log_queue.get()

            if msg.startswith("STATUS:"):
                self.set_status(msg.replace("STATUS:", "").strip())
            elif msg.startswith("FLASH:"):
                self.flash_card(msg.replace("FLASH:", "").strip())
            else:
                self.log_box.insert("end", msg + "\n")
                self.log_box.see("end")

        if self.running:
            self.root.after(100, self.process_log_queue)

    # ------------------------------------------------------------------
    # Serial handling (unchanged behaviour, same protocol)
    # ------------------------------------------------------------------
    def find_esp32_ports(self):
        ports = serial.tools.list_ports.comports()
        matches = []

        keywords = ["esp32", "usb serial", "usb jtag", "cp210", "ch340", "acm", "usb"]

        for port in ports:
            desc = (port.description or "").lower()
            hwid = (port.hwid or "").lower()
            if any(k in desc or k in hwid for k in keywords):
                matches.append(port.device)

        return matches

    def serial_loop(self):
        while self.running:
            ports = self.find_esp32_ports()

            if not ports:
                self.log_queue.put("STATUS: ESP32 not found")
                self.log("ESP32 not found. Retrying...")
                time.sleep(RECONNECT_DELAY)
                continue

            for port in ports:
                if not self.running:
                    break

                try:
                    self.log_queue.put(f"STATUS: Trying {port}")
                    self.log(f"Trying {port}...")

                    with serial.Serial(port, BAUD_RATE, timeout=1) as ser:
                        self.log_queue.put(f"STATUS: Connected on {port}")
                        self.log(f"Connected to ESP32 on {port}")

                        time.sleep(2)

                        while self.running:
                            line = ser.readline().decode(errors="ignore").strip()
                            if line.startswith("KEY"):
                                self.log(f"Received: {line}")
                                self.execute_action(line)

                except serial.SerialException as e:
                    if "Access is denied" in str(e) or "PermissionError" in str(e):
                        self.log(f"Access denied on {port}. Close Arduino Serial Monitor / VS Code monitor.")
                    else:
                        self.log(f"Serial error on {port}: {e}")

                    self.log_queue.put("STATUS: Serial disconnected")
                    time.sleep(RECONNECT_DELAY)

                except Exception as e:
                    self.log(f"Unexpected error on {port}: {e}")
                    self.log_queue.put("STATUS: Error")
                    time.sleep(RECONNECT_DELAY)

    def execute_action(self, key):
        with self.config_lock:
            action = self.config.get(key, {}).copy()

        if not action:
            self.log(f"Unknown key: {key}")
            return

        name = action.get("name", "")
        action_type = action.get("type", "")
        value = action.get("value", "").strip()

        self.log(f"{key} -> {name} | {action_type}")
        self.log_queue.put(f"FLASH:{key}")

        if not value:
            self.log("Empty action. Skipped.")
            return

        try:
            if action_type == "path":
                if os.path.exists(value):
                    os.startfile(value)
                else:
                    self.log(f"File path does not exist: {value}")

            elif action_type == "url":
                webbrowser.open(value)

            elif action_type == "command":
                subprocess.Popen(value, shell=True)

            else:
                self.log(f"Unknown action type: {action_type}")

        except Exception as e:
            self.log(f"Failed to execute {key}: {e}")

    def test_all(self):
        def run():
            for i in range(1, KEY_COUNT + 1):
                self.execute_action(f"KEY{i}")
                time.sleep(0.6)

        threading.Thread(target=run, daemon=True).start()

    def on_close(self):
        self.running = False
        self.root.destroy()


def main():
    root = tk.Tk()
    app = StreamDeckApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()