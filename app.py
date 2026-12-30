"""mexxz bugger — Modern QR ADB Connect, Hotspot Auto-Detect, Virtual Apps, Files, Controls & Shell."""

from __future__ import annotations

import ipaddress
import json
import math
import os
import posixpath
import queue
import random
import re
import shutil
import socket
import string
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
import qrcode
from PIL import Image, ImageDraw
from zeroconf import ServiceBrowser, ServiceListener, Zeroconf

try:
    import pystray
except Exception:
    pystray = None

# ---------------------------------------------------------------------------
# Constants & Theme
# ---------------------------------------------------------------------------

APP_NAME = "mexxz bugger"
APP_VERSION = "v2.3.0"
GITHUB_REPO = "mexxz-01/mexxz-bugger"
DEFAULT_DEX_DIR = Path(r"Z:\Android_Dex_Windows")
PAIRING_SERVICE_TYPE = "_adb-tls-pairing._tcp.local."
CONNECT_SERVICE_TYPE = "_adb-tls-connect._tcp.local."
BRIDGE_PORT = 3899
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

ACCENT_THEMES = {
    "Cyan": ("#06b6d4", "#22d3ee", "#0891b2"),
    "Emerald": ("#10b981", "#34d399", "#059669"),
    "Violet": ("#8b5cf6", "#a78bfa", "#7c3aed"),
    "Amber": ("#f59e0b", "#fbbf24", "#d97706"),
    "Rose": ("#f43f5e", "#fb7185", "#e11d48"),
}

BG = "#070b14"
SIDEBAR = "#0b101d"
CARD = "#0f1625"
CARD_ALT = "#162033"
BORDER = "#1e293b"
FG = "#f8fafc"
MUTED = "#94a3b8"
ACCENT = "#06b6d4"
ACCENT_BRIGHT = "#22d3ee"
ACCENT_DARK = "#0891b2"
SUCCESS = "#10b981"
WARN = "#f59e0b"
DANGER = "#ef4444"

DEFAULT_PROFILE = {
    "codec": "h264",
    "bitrate": "8M",
    "max_fps": "60",
    "audio": "output",
    "uhid_input": False,
    "screen_off": False,
    "stay_awake": True,
    "always_on_top": False,
    "borderless": False,
}

DISPLAY_PRESETS = {
    "Phone (1080×2400)": "1080x2400/320",
    "Compact (720×1600)": "720x1600/240",
    "Tablet (1600×2560)": "1600x2560/280",
    "DeX Desktop (1920×1080)": "1920x1080/240",
}

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")


def random_token(length: int) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))


def app_data_dir() -> Path:
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    try:
        t = base / ".write_test"
        t.write_text("ok", encoding="utf-8")
        t.unlink(missing_ok=True)
        return base
    except Exception:
        fb = Path.home() / ".mexxz_bugger"
        fb.mkdir(parents=True, exist_ok=True)
        return fb


def find_tool(exe_name: str) -> str | None:
    base_dirs: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            base_dirs.append(Path(meipass) / "adb-windows")
    root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    base_dirs.extend([
        root / "adb-windows",
        root / "Build_copy" / "adb-windows",
        root,
        DEFAULT_DEX_DIR / "Build_copy" / "adb-windows",
        DEFAULT_DEX_DIR,
    ])
    for folder in base_dirs:
        cand = folder / exe_name
        if cand.is_file():
            return str(cand)
    return shutil.which(exe_name)


def find_android_dex_exe() -> str | None:
    root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    for cand in (root / "Android_Dex.exe", DEFAULT_DEX_DIR / "Android_Dex.exe"):
        if cand.is_file():
            return str(cand)
    return None


def find_companion_apk() -> str | None:
    cands: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cands.append(Path(meipass) / "mexxz_bugger_companion.apk")
        cands.append(Path(sys.executable).resolve().parent / "mexxz_bugger_companion.apk")
    here = Path(__file__).resolve().parent
    cands.extend([
        here / "mexxz_bugger_companion.apk",
        here.parent / "mexxz_bugger_android" / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk",
    ])
    for cand in cands:
        if cand.is_file():
            return str(cand)
    return None


def pick_ipv4(info) -> str | None:
    if not info:
        return None
    for addr in info.parsed_addresses():
        try:
            ip = ipaddress.ip_address(addr)
            if ip.version == 4 and not ip.is_loopback:
                return str(ip)
        except ValueError:
            continue
    return None


def get_windows_gateways() -> list[str]:
    """Fast IPv4 default gateway detection via ipconfig (no PowerShell cold start)."""
    try:
        proc = subprocess.run(
            ["ipconfig"],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=CREATE_NO_WINDOW,
        )
        gws = re.findall(r"Default Gateway[\s\.]*:\s*(\d+\.\d+\.\d+\.\d+)", proc.stdout or "")
        return list(dict.fromkeys(gw for gw in gws if gw != "0.0.0.0"))
    except Exception:
        return []


def get_laptop_hotspot_clients() -> list[str]:
    """Detect phones connected to Windows Mobile Hotspot (192.168.137.x) via arp -a."""
    try:
        proc = subprocess.run(
            ["arp", "-a"],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=CREATE_NO_WINDOW,
        )
        ips = re.findall(r"\b(192\.168\.137\.(\d{1,3}))\b", proc.stdout or "")
        clients = []
        for full_ip, last_octet in ips:
            oct_n = int(last_octet)
            if 2 <= oct_n <= 254:
                clients.append(full_ip)
        return list(dict.fromkeys(clients))
    except Exception:
        return []


def tcp_port_open(ip: str, port: int, timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except Exception:
        return False


def find_icon_path() -> str | None:
    cands: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cands.append(Path(meipass) / "mexxz_bugger_icon.png")
        cands.append(Path(sys.executable).resolve().parent / "mexxz_bugger_icon.png")
    cands.append(Path(__file__).resolve().parent / "mexxz_bugger_icon.png")
    for cand in cands:
        if cand.is_file():
            return str(cand)
    return None


def make_brand_icon(size: int = 64) -> Image.Image:
    icon_path = find_icon_path()
    if icon_path:
        try:
            with Image.open(icon_path) as im:
                return im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        except Exception:
            pass
    img = Image.new("RGBA", (size, size), (9, 13, 22, 255))
    d = ImageDraw.Draw(img)
    pad = max(2, size // 12)
    d.rounded_rectangle([pad, pad, size - pad, size - pad], radius=size // 5, fill=(17, 24, 39, 255), outline=(6, 182, 212, 255), width=max(2, size // 18))
    u = size // 8
    d.rectangle([2 * u, 2 * u, 3 * u + u // 2, 3 * u + u // 2], fill=(34, 211, 238, 255))
    d.rectangle([4 * u + u // 2, 2 * u, 6 * u, 3 * u + u // 2], fill=(34, 211, 238, 255))
    d.rectangle([2 * u, 4 * u + u // 2, 3 * u + u // 2, 6 * u], fill=(34, 211, 238, 255))
    d.rectangle([4 * u + u // 2, 4 * u + u // 2, 5 * u + u // 4, 5 * u + u // 4], fill=(248, 250, 252, 255))
    d.rectangle([5 * u + u // 4, 5 * u + u // 4, 6 * u, 6 * u], fill=(16, 185, 129, 255))
    return img


def make_qr_pil(payload: str, size: int = 210) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#090d16", back_color="#ffffff").convert("RGB")
    return img.resize((size, size), Image.Resampling.NEAREST)


# ---------------------------------------------------------------------------
# Zeroconf Listener
# ---------------------------------------------------------------------------

class AdbMdnsListener(ServiceListener):
    def __init__(self, on_service):
        self._on_service = on_service

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        self._handle(zc, type_, name)

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        self._handle(zc, type_, name)

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def _handle(self, zc: Zeroconf, type_: str, name: str) -> None:
        try:
            info = zc.get_service_info(type_, name, timeout=3000)
        except Exception:
            info = None
        if not info or not info.port:
            return
        ip = pick_ipv4(info)
        if ip:
            self._on_service(type_, name, ip, info.port)


# ---------------------------------------------------------------------------
# Main Application
# ---------------------------------------------------------------------------

class MexxzBuggerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1180x770")
        self.minsize(1000, 670)
        self.configure(fg_color=BG)
        try:
            ico_cand = Path(__file__).resolve().parent / "mexxz_bugger.ico"
            if getattr(sys, "frozen", False):
                mp = getattr(sys, "_MEIPASS", None)
                if mp and (Path(mp) / "mexxz_bugger.ico").is_file():
                    ico_cand = Path(mp) / "mexxz_bugger.ico"
            if ico_cand.is_file():
                self.iconbitmap(str(ico_cand))
        except Exception:
            pass

        self.adb_path = find_tool("adb.exe")
        self.scrcpy_path = find_tool("scrcpy.exe")
        self.dex_exe_path = find_android_dex_exe()
        self.companion_apk_path = find_companion_apk()

        self.cache_path = app_data_dir() / "mexxz_cache.json"
        self.cache = self._load_cache()

        self.service_name = ""
        self.password = ""
        self.qr_payload = ""
        self.qr_ctk_img: ctk.CTkImage | None = None
        self.mini_qr_win: ctk.CTkToplevel | None = None
        self.mini_qr_label: ctk.CTkLabel | None = None

        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.lock = threading.Lock()
        self.paired_targets: set[str] = set()
        self.pairing_in_flight: set[str] = set()
        self.auto_mirrored: set[str] = set()
        self.known_devices: dict[str, dict[str, str]] = {}
        self.prev_cpu_sample: dict[str, tuple[int, int]] = {}
        self.overheat_warned: set[str] = set()
        self.active_mirrors: dict[str, subprocess.Popen] = {}
        self.watchdog_targets: set[str] = set()
        self.installed_apps: list[str] = []
        self.app_labels: dict[str, str] = {}
        self.notifications: list[tuple[str, str, str, str]] = []
        self.last_pc_clipboard = ""
        self.bridge_server: socket.socket | None = None
        self.bridge_clients: list[socket.socket] = []
        self.current_remote_dir = "/sdcard"
        self.file_entries: list[tuple[bool, str, str, str, str]] = []
        self.file_filter_var = ctk.StringVar()
        self.file_filter_var.trace_add("write", lambda *_: self._apply_file_filter())
        self.clone_user_var = ctk.StringVar(value="0")
        self.embedded_proc: subprocess.Popen | None = None
        self.embedded_hwnd: int = 0
        self.last_gateways: set[str] = set()
        self.last_hotspot_clients: set[str] = set()
        self.last_hotspot_probe: dict[str, float] = {}
        self.waiting_for_pair = False
        self.last_paired_ip: str | None = None
        self.last_pair_time = 0.0
        self.stop_event = threading.Event()
        self.exiting = False
        self.log_expanded = False

        self.zeroconf: Zeroconf | None = None
        self.browsers: list[ServiceBrowser] = []
        self.tray_icon = None

        g = self.cache.get("global", {})
        saved_theme = g.get("theme", "Cyan")
        if saved_theme not in ACCENT_THEMES:
            saved_theme = "Cyan"
        self.theme_var = ctk.StringVar(value=saved_theme)
        self._set_accent_globals(saved_theme)
        self.accent_buttons: list[ctk.CTkButton] = []
        self.accent_checkboxes: list[ctk.CTkCheckBox] = []
        self.accent_sliders: list[ctk.CTkSlider] = []
        self.current_page_key = "connect"

        self.auto_mirror_var = ctk.BooleanVar(value=g.get("auto_mirror", True))
        self.auto_companion_var = ctk.BooleanVar(value=g.get("auto_companion", True))
        self.auto_reconnect_var = ctk.BooleanVar(value=g.get("auto_reconnect", True))
        self.hotspot_auto_var = ctk.BooleanVar(value=g.get("hotspot_auto", True))
        self.clip_sync_var = ctk.BooleanVar(value=g.get("clip_sync", True))
        self.broadcast_all_var = ctk.BooleanVar(value=g.get("broadcast_all", False))
        self.watchdog_var = ctk.BooleanVar(value=g.get("watchdog", False))
        self.hide_to_tray_var = ctk.BooleanVar(value=g.get("hide_to_tray", True))

        prof = {**DEFAULT_PROFILE, **g.get("profile", {})}
        self.codec_var = ctk.StringVar(value=prof["codec"])
        self.bitrate_var = ctk.StringVar(value=prof["bitrate"])
        self.fps_var = ctk.StringVar(value=prof["max_fps"])
        self.audio_var = ctk.StringVar(value=prof["audio"])
        self.uhid_input_var = ctk.BooleanVar(value=prof.get("uhid_input", False))
        self.screen_off_var = ctk.BooleanVar(value=prof["screen_off"])
        self.stay_awake_var = ctk.BooleanVar(value=prof["stay_awake"])
        self.always_on_top_var = ctk.BooleanVar(value=prof["always_on_top"])
        self.borderless_var = ctk.BooleanVar(value=prof["borderless"])

        self.vd_preset_var = ctk.StringVar(value="Phone (1080×2400)")
        self.camera_facing_var = ctk.StringVar(value="back")
        self.camera_size_var = ctk.StringVar(value="1280x720")
        self.grid_count_var = ctk.StringVar(value="Auto")
        self.app_search_var = ctk.StringVar()
        self.app_search_var.trace_add("write", lambda *_: self._filter_apps())
        self.path_var = ctk.StringVar(value=self.current_remote_dir)

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.pages: dict[str, ctk.CTkFrame] = {}

        self._style_treeview()
        self._build_layout()
        self._show_page("connect")
        self._build_hero_overlay()
        self._log_startup_info()
        self._generate_qr()
        self._start_tray_icon()
        self._start_background_services()

        self.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self.after(80, self._drain_events)

    # --------------------------------------------------------------- Cache --

    def _load_cache(self) -> dict:
        data: dict = {"devices": {}, "global": {}, "profiles": {}}
        if self.cache_path.is_file():
            try:
                loaded = json.loads(self.cache_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data.update(loaded)
            except Exception:
                pass
        dex_cache = DEFAULT_DEX_DIR / "Build_copy" / "device_name_cache.json"
        if dex_cache.is_file():
            try:
                raw = json.loads(dex_cache.read_text(encoding="utf-8"))
                seeded = data.setdefault("seeded_names", {})
                if isinstance(raw, dict):
                    for k, v in raw.items():
                        if isinstance(v, dict) and v.get("modelName"):
                            seeded[k.lower()] = v["modelName"]
            except Exception:
                pass
        return data

    def _set_accent_globals(self, name: str) -> None:
        global ACCENT, ACCENT_BRIGHT, ACCENT_DARK
        ACCENT, ACCENT_BRIGHT, ACCENT_DARK = ACCENT_THEMES.get(name, ACCENT_THEMES["Cyan"])

    def _apply_theme(self, name: str) -> None:
        if name not in ACCENT_THEMES:
            return
        self._set_accent_globals(name)
        self._style_treeview()
        if hasattr(self, "brand_sub_label"):
            self.brand_sub_label.configure(text_color=ACCENT)
        if hasattr(self, "status_badge"):
            cur_text = self.status_badge.cget("text")
            if "Waiting" in cur_text:
                self.status_badge.configure(text_color=ACCENT_BRIGHT)
        for btn in self.accent_buttons:
            try:
                btn.configure(fg_color=ACCENT, hover_color=ACCENT_BRIGHT)
            except Exception:
                pass
        for cb in self.accent_checkboxes:
            try:
                cb.configure(fg_color=ACCENT, hover_color=ACCENT_BRIGHT)
            except Exception:
                pass
        for sl in self.accent_sliders:
            try:
                sl.configure(progress_color=ACCENT, button_color=ACCENT_BRIGHT)
            except Exception:
                pass
        self._show_page(self.current_page_key)
        self._filter_apps()
        self._save_cache()

    def _save_cache(self) -> None:
        prof = self._current_profile()
        self.cache["global"] = {
            "theme": self.theme_var.get(),
            "auto_mirror": self.auto_mirror_var.get(),
            "auto_companion": self.auto_companion_var.get(),
            "auto_reconnect": self.auto_reconnect_var.get(),
            "hotspot_auto": self.hotspot_auto_var.get(),
            "clip_sync": self.clip_sync_var.get(),
            "broadcast_all": self.broadcast_all_var.get(),
            "watchdog": self.watchdog_var.get(),
            "hide_to_tray": self.hide_to_tray_var.get(),
            "profile": prof,
        }
        serial = self._selected_serial(silent=True)
        if serial:
            self.cache.setdefault("profiles", {})[serial] = prof
        try:
            self.cache_path.write_text(json.dumps(self.cache, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _current_profile(self) -> dict:
        return {
            "codec": self.codec_var.get(),
            "bitrate": self.bitrate_var.get(),
            "max_fps": self.fps_var.get(),
            "audio": self.audio_var.get(),
            "uhid_input": self.uhid_input_var.get(),
            "screen_off": self.screen_off_var.get(),
            "stay_awake": self.stay_awake_var.get(),
            "always_on_top": self.always_on_top_var.get(),
            "borderless": self.borderless_var.get(),
        }

    def _load_profile_for_serial(self, serial: str) -> None:
        saved = self.cache.get("profiles", {}).get(serial)
        if not saved:
            return
        prof = {**DEFAULT_PROFILE, **saved}
        self.codec_var.set(prof["codec"])
        self.bitrate_var.set(prof["bitrate"])
        self.fps_var.set(prof["max_fps"])
        self.audio_var.set(prof["audio"])
        self.uhid_input_var.set(prof.get("uhid_input", False))
        self.screen_off_var.set(prof["screen_off"])
        self.stay_awake_var.set(prof["stay_awake"])
        self.always_on_top_var.set(prof["always_on_top"])
        self.borderless_var.set(prof["borderless"])

    def _lookup_cached_model(self, serial: str) -> str:
        dev = self.cache.get("devices", {}).get(serial)
        if dev and dev.get("model"):
            return dev["model"]
        low = serial.lower()
        for key, name in self.cache.get("seeded_names", {}).items():
            if key in low:
                return name
        return ""

    # -------------------------------------------------------------- Layout --

    def _style_treeview(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Dark.Treeview",
            background=CARD_ALT,
            foreground=FG,
            fieldbackground=CARD_ALT,
            borderwidth=0,
            rowheight=32,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=CARD,
            foreground=MUTED,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", ACCENT_DARK)],
            foreground=[("selected", "#ffffff")],
        )

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        sb = ctk.CTkFrame(self, width=210, fg_color=SIDEBAR, corner_radius=0, border_width=0)
        sb.grid(row=0, column=0, rowspan=2, sticky="nsew")
        sb.grid_propagate(False)

        brand_row = ctk.CTkFrame(sb, fg_color="transparent")
        brand_row.pack(fill="x", padx=18, pady=(20, 4))
        icon_img = ctk.CTkImage(light_image=make_brand_icon(48), dark_image=make_brand_icon(48), size=(30, 30))
        ctk.CTkLabel(brand_row, image=icon_img, text="").pack(side="left", padx=(0, 8))
        ctk.CTkLabel(brand_row, text=APP_NAME, font=ctk.CTkFont("Segoe UI", 17, "bold"), text_color=FG).pack(side="left")

        self.brand_sub_label = ctk.CTkLabel(sb, text=f"WIRELESS DEX SUITE  •  {APP_VERSION}", font=ctk.CTkFont("Segoe UI", 9, "bold"), text_color=ACCENT)
        self.brand_sub_label.pack(anchor="w", padx=18, pady=(0, 18))

        ctk.CTkButton(
            sb,
            text="⌂  Home Screen",
            anchor="w",
            height=36,
            corner_radius=10,
            fg_color="transparent",
            hover_color=CARD_ALT,
            text_color=MUTED,
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self._show_hero_overlay,
        ).pack(fill="x", padx=12, pady=(0, 6))

        nav_items = [
            ("connect", "⚡  Connect & QR"),
            ("mirror", "📺  Live Mirror"),
            ("apps", "▦  Apps & DeX"),
            ("notifs", "🔔  Notifications"),
            ("files", "📁  File Explorer"),
            ("controls", "🎛  Controls & Audio"),
        ]
        for key, label in nav_items:
            btn = ctk.CTkButton(
                sb,
                text=label,
                anchor="w",
                height=40,
                corner_radius=10,
                fg_color="transparent",
                hover_color=CARD_ALT,
                text_color=MUTED,
                font=ctk.CTkFont("Segoe UI", 13, "bold"),
                command=lambda k=key: self._show_page(k),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[key] = btn

        # Hidden developer shell button (accessible via tray menu like real Android_Dex)
        self.nav_buttons["shell"] = ctk.CTkButton(
            sb,
            text=">_  ADB Shell",
            anchor="w",
            height=40,
            corner_radius=10,
            fg_color="transparent",
            hover_color=CARD_ALT,
            text_color=MUTED,
            font=ctk.CTkFont("Segoe UI", 13, "bold"),
            command=lambda: self._show_page("shell"),
        )

        # Sidebar bottom status cards
        sb_bot = ctk.CTkFrame(sb, fg_color="transparent")
        sb_bot.pack(side="bottom", fill="x", padx=12, pady=14)

        self.hotspot_pill = ctk.CTkLabel(
            sb_bot,
            text="Hotspot: scanning…",
            fg_color=CARD,
            corner_radius=8,
            height=28,
            text_color=MUTED,
            font=ctk.CTkFont("Consolas", 10),
        )
        self.hotspot_pill.pack(fill="x", pady=(0, 6))

        self.bridge_pill = ctk.CTkLabel(
            sb_bot,
            text="Bridge :3899: idle",
            fg_color=CARD,
            corner_radius=8,
            height=28,
            text_color=MUTED,
            font=ctk.CTkFont("Consolas", 10),
        )
        self.bridge_pill.pack(fill="x", pady=(0, 8))

        theme_row = ctk.CTkFrame(sb_bot, fg_color="transparent")
        theme_row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(theme_row, text="Theme", font=ctk.CTkFont("Segoe UI", 10, "bold"), text_color=MUTED).pack(side="left", padx=(2, 6))
        ctk.CTkOptionMenu(
            theme_row,
            variable=self.theme_var,
            values=list(ACCENT_THEMES.keys()),
            width=116,
            height=26,
            corner_radius=7,
            fg_color=CARD_ALT,
            button_color=BORDER,
            font=ctk.CTkFont("Segoe UI", 11),
            command=self._apply_theme,
        ).pack(side="right", fill="x", expand=True)

        ctk.CTkButton(
            sb_bot,
            text="Check Update",
            height=30,
            corner_radius=8,
            fg_color=CARD_ALT,
            hover_color=BORDER,
            text_color=SUCCESS,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=lambda: self._check_update_async(manual=True),
        ).pack(fill="x", pady=(0, 6))

        ctk.CTkButton(
            sb_bot,
            text="Check Firewall",
            height=32,
            corner_radius=8,
            fg_color=CARD_ALT,
            hover_color=BORDER,
            text_color=ACCENT_BRIGHT,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._check_firewall_async,
        ).pack(fill="x", pady=(0, 6))

        ctk.CTkButton(
            sb_bot,
            text="Quit App",
            height=32,
            corner_radius=8,
            fg_color="#3b1d24",
            hover_color="#5b2530",
            text_color="#fca5a5",
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=self._quit_app,
        ).pack(fill="x")

        # Main content area
        main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew", padx=18, pady=(14, 6))
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        # Top bar
        topbar = ctk.CTkFrame(main, fg_color="transparent")
        topbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.page_title = ctk.CTkLabel(topbar, text="Connect & QR", font=ctk.CTkFont("Segoe UI", 22, "bold"), text_color=FG)
        self.page_title.pack(side="left")

        self.status_badge = ctk.CTkLabel(
            topbar,
            text="● Waiting for QR scan",
            fg_color="#0e2a38",
            text_color=ACCENT_BRIGHT,
            corner_radius=14,
            padx=14,
            pady=5,
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
        )
        self.status_badge.pack(side="right")

        self.page_container = ctk.CTkFrame(main, fg_color="transparent")
        self.page_container.grid(row=1, column=0, sticky="nsew")
        self.page_container.grid_columnconfigure(0, weight=1)
        self.page_container.grid_rowconfigure(0, weight=1)

        # Build pages
        self.pages["connect"] = self._build_connect_page(self.page_container)
        self.pages["mirror"] = self._build_mirror_page(self.page_container)
        self.pages["apps"] = self._build_apps_page(self.page_container)
        self.pages["notifs"] = self._build_notifs_page(self.page_container)
        self.pages["files"] = self._build_files_page(self.page_container)
        self.pages["controls"] = self._build_controls_page(self.page_container)
        self.pages["shell"] = self._build_shell_page(self.page_container)

        # Collapsible Bottom Activity Log Bar
        self.log_bar = ctk.CTkFrame(self, fg_color=SIDEBAR, corner_radius=0)
        self.log_bar.grid(row=1, column=1, sticky="ew")

        log_hdr = ctk.CTkFrame(self.log_bar, fg_color="transparent", height=30)
        log_hdr.pack(fill="x", padx=16, pady=4)
        self.log_last_label = ctk.CTkLabel(
            log_hdr, text="Ready.", text_color=MUTED, font=ctk.CTkFont("Consolas", 11), anchor="w"
        )
        self.log_last_label.pack(side="left", fill="x", expand=True)
        self.log_toggle_btn = ctk.CTkButton(
            log_hdr,
            text="Show Log ▲",
            width=96,
            height=24,
            corner_radius=6,
            fg_color=CARD_ALT,
            hover_color=BORDER,
            text_color=FG,
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            command=self._toggle_log,
        )
        self.log_toggle_btn.pack(side="right")

        self.log_box = ctk.CTkTextbox(
            self.log_bar, height=130, fg_color=BG, text_color="#cbd5e1",
            font=ctk.CTkFont("Consolas", 10), corner_radius=8,
        )

        # Clickable GitHub credit in sidebar bottom
        ctk.CTkButton(
            sb_bot,
            text="GitHub  •  mexxz-01  ↗",
            height=26,
            corner_radius=8,
            fg_color="transparent",
            hover_color=CARD_ALT,
            text_color=MUTED,
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            command=lambda: webbrowser.open("https://github.com/mexxz-01"),
        ).pack(fill="x", pady=(6, 0))

    # -------------------------------------------------------- Hero Overlay --

    def _build_hero_overlay(self) -> None:
        self.hero_active = True
        self.hero_phase = 0.0
        self.hero_ripples: list[float] = []
        self.hero_particles = [
            [random.uniform(0.0, 1.0), random.uniform(0.0, 1.0), random.uniform(1.2, 3.4), random.uniform(-0.0007, 0.0007), random.uniform(-0.0014, -0.00035), random.uniform(0.0, 6.28)]
            for _ in range(36)
        ]

        self.hero_frame = tk.Frame(self, bg="#0d0e11")
        self.hero_frame.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.hero_canvas = tk.Canvas(self.hero_frame, bg="#0d0e11", highlightthickness=0, bd=0)
        self.hero_canvas.pack(fill="both", expand=True)

        # Top-left minimal branding
        tl = tk.Frame(self.hero_frame, bg="#0d0e11")
        tl.place(x=20, y=14)
        self._hero_icon_tk = ctk.CTkImage(light_image=make_brand_icon(40), dark_image=make_brand_icon(40), size=(24, 24))
        ctk.CTkLabel(tl, image=self._hero_icon_tk, text="").pack(side="left", padx=(0, 8))
        ctk.CTkLabel(tl, text="mexxz bugger", font=ctk.CTkFont("Segoe UI", 13, "bold"), text_color="#e2e8f0").pack(side="left")

        # Top-right subtle pills (like screenshot)
        tr = tk.Frame(self.hero_frame, bg="#0d0e11")
        tr.place(relx=1.0, x=-18, y=14, anchor="ne")
        ctk.CTkButton(tr, text="EN", width=40, height=28, corner_radius=8, fg_color="#1a1c22", hover_color="#262933", text_color="#cbd5e1", font=ctk.CTkFont("Segoe UI", 10, "bold"), command=self._hide_hero_overlay).pack(side="left", padx=3)
        ctk.CTkButton(tr, text="📌", width=36, height=28, corner_radius=8, fg_color="#1a1c22", hover_color="#262933", text_color="#cbd5e1", command=self._toggle_hero_topmost).pack(side="left", padx=3)
        ctk.CTkButton(tr, text="↻", width=36, height=28, corner_radius=8, fg_color="#1a1c22", hover_color="#262933", text_color="#22d3ee", command=lambda: self._check_update_async(manual=True)).pack(side="left", padx=3)

        # Center glowing pill CTA button
        self.hero_cta_btn = ctk.CTkButton(
            self.hero_frame,
            text="✦   Add New Device",
            width=220,
            height=48,
            corner_radius=24,
            fg_color="#d8dee9",
            hover_color="#ffffff",
            text_color="#0f172a",
            border_width=2,
            border_color="#ffffff",
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            command=self._on_hero_add_device,
        )
        self.hero_cta_btn.place(relx=0.5, rely=0.585, anchor="center")

        # Bottom-center Powered by Android | Built by [GitHub] mexxz-01
        bc = tk.Frame(self.hero_frame, bg="#0d0e11")
        bc.place(relx=0.5, rely=1.0, y=-22, anchor="s")

        pow_col = tk.Frame(bc, bg="#0d0e11")
        pow_col.pack(side="left", padx=(0, 18))
        tk.Label(pow_col, text="Powered by", bg="#0d0e11", fg="#94a3b8", font=("Segoe UI", 8)).pack(anchor="w")
        tk.Label(pow_col, text="android  ●", bg="#0d0e11", fg="#3ddc84", font=("Segoe UI", 14, "bold")).pack(anchor="w")

        tk.Frame(bc, bg="#334155", width=1, height=30).pack(side="left", padx=6)

        tk.Label(bc, text="Built by", bg="#0d0e11", fg="#cbd5e1", font=("Segoe UI", 10)).pack(side="left", padx=(14, 10))
        ctk.CTkButton(
            bc,
            text="  mexxz-01  ↗",
            height=34,
            corner_radius=17,
            fg_color="#23262e",
            hover_color="#323744",
            border_width=1,
            border_color="#3f4656",
            text_color="#f8fafc",
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            command=lambda: webbrowser.open("https://github.com/mexxz-01"),
        ).pack(side="left")

        # Bottom-right version + quick open workspace
        br = tk.Frame(self.hero_frame, bg="#0d0e11")
        br.place(relx=1.0, rely=1.0, x=-22, y=-22, anchor="se")
        tk.Label(br, text=APP_VERSION.upper(), bg="#0d0e11", fg="#64748b", font=("Consolas", 9, "bold")).pack(side="left", padx=(0, 10))
        ctk.CTkButton(br, text="≡", width=34, height=30, corner_radius=10, fg_color="#1a1c22", hover_color="#262933", text_color="#cbd5e1", command=self._hide_hero_overlay).pack(side="left")

        self.hero_frame.lift()
        self._animate_hero_tick()

    def _toggle_hero_topmost(self) -> None:
        cur = bool(self.attributes("-topmost"))
        self.attributes("-topmost", not cur)

    def _show_hero_overlay(self) -> None:
        self.hero_active = True
        self.hero_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.hero_frame.lift()
        self._animate_hero_tick()

    def _hide_hero_overlay(self) -> None:
        self.hero_active = False
        self.hero_frame.place_forget()
        self._show_page("connect")

    def _on_hero_add_device(self) -> None:
        self.hero_ripples.append(1.0)
        self.after(260, self._hide_hero_overlay)

    def _animate_hero_tick(self) -> None:
        if not self.hero_active or self.stop_event.is_set():
            return
        try:
            c = self.hero_canvas
            w = c.winfo_width()
            h = c.winfo_height()
            if w > 10 and h > 10:
                c.delete("all")
                self.hero_phase += 0.055
                cx, cy = w * 0.5, h * 0.585

                # 1) Subtle drifting ambient particles
                for pt in self.hero_particles:
                    pt[0] = (pt[0] + pt[3]) % 1.0
                    pt[1] = (pt[1] + pt[4]) % 1.0
                    twinkle = 0.5 + 0.5 * math.sin(self.hero_phase * 1.4 + pt[5])
                    px, py = pt[0] * w, pt[1] * h
                    r = pt[2] * (0.75 + 0.35 * twinkle)
                    shade = int(28 + 45 * twinkle)
                    col = f"#{shade:02x}{min(255, shade + 24):02x}{min(255, shade + 38):02x}"
                    c.create_oval(px - r, py - r, px + r, py + r, fill=col, outline="")

                # 2) Breathing soft halo rings around the Add New Device button
                pulse = 0.5 + 0.5 * math.sin(self.hero_phase * 1.8)
                for rx, ry, base_c in [
                    (178 + pulse * 26, 56 + pulse * 14, "#151d26"),
                    (150 + pulse * 18, 43 + pulse * 9, "#22303c"),
                    (130 + pulse * 10, 34 + pulse * 5, "#42505d"),
                    (118 + pulse * 4, 28 + pulse * 2, "#7b8794"),
                ]:
                    c.create_oval(cx - rx, cy - ry, cx + rx, cy + ry, fill=base_c, outline="")

                # 3) Click ripple burst animation
                next_ripples = []
                for rp in self.hero_ripples:
                    rad_x = 120 + rp * 26
                    rad_y = 30 + rp * 18
                    fade = max(0, 1.0 - rp / 16.0)
                    val = int(40 + 180 * fade)
                    col = f"#{min(255, val):02x}{min(255, val + 15):02x}{min(255, val + 25):02x}"
                    c.create_oval(cx - rad_x, cy - rad_y, cx + rad_x, cy + rad_y, outline=col, width=max(1, int(3 * fade)))
                    if rp < 15.0:
                        next_ripples.append(rp + 1.6)
                self.hero_ripples = next_ripples

                # 4) Animated Hero Wordmark: MEXXZ  DeX
                bob = math.sin(self.hero_phase * 1.1) * 3.5
                ty = h * 0.455 + bob
                c.create_text(cx - 108, ty + 2, text="MEXXZ", fill="#142934", font=("Segoe UI", 28, "bold"), anchor="e")
                c.create_text(cx - 106, ty, text="MEXXZ", fill="#cbd5e1", font=("Segoe UI", 28, "bold"), anchor="e")
                c.create_text(cx - 86, ty + 2, text="DeX", fill="#13333c", font=("Segoe UI", 56, "bold"), anchor="w")
                c.create_text(cx - 88, ty, text="DeX", fill="#f8fafc", font=("Segoe UI", 56, "bold"), anchor="w")
        except Exception:
            pass
        self.after(30, self._animate_hero_tick)

    def _show_page(self, key: str) -> None:
        titles = {
            "connect": "Connect & QR",
            "mirror": "Live Mirror (Embedded D3D11VA)",
            "apps": "Apps, DeX & Dual Space",
            "notifs": "Live Notifications",
            "files": "File Manager",
            "controls": "Controls, Volume & Camera",
            "shell": "ADB Shell & Logcat",
        }
        self.current_page_key = key
        self.page_title.configure(text=titles[key])
        for k, frame in self.pages.items():
            if k == key:
                frame.grid(row=0, column=0, sticky="nsew")
                self.nav_buttons[k].configure(fg_color=CARD_ALT, text_color=ACCENT_BRIGHT)
            else:
                frame.grid_forget()
                self.nav_buttons[k].configure(fg_color="transparent", text_color=MUTED)
        if key == "files":
            self._list_remote_dir_async(self.current_remote_dir)

    def _toggle_log(self) -> None:
        self.log_expanded = not self.log_expanded
        if self.log_expanded:
            self.log_box.pack(fill="x", padx=16, pady=(0, 8))
            self.log_toggle_btn.configure(text="Hide Log ▼")
        else:
            self.log_box.pack_forget()
            self.log_toggle_btn.configure(text="Show Log ▲")

    # -------------------------------------------------------- Connect Page --

    def _build_connect_page(self, parent) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_columnconfigure(1, weight=1)
        page.grid_rowconfigure(0, weight=1)

        # QR Card
        qr_card = ctk.CTkFrame(page, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER, width=285)
        qr_card.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        qr_card.grid_propagate(False)

        ctk.CTkLabel(qr_card, text="Pair with QR Code", font=ctk.CTkFont("Segoe UI", 14, "bold"), text_color=FG).pack(anchor="w", padx=18, pady=(16, 2))
        ctk.CTkLabel(qr_card, text="Developer options → Wireless debugging", font=ctk.CTkFont("Segoe UI", 10), text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 10))

        qr_bg = ctk.CTkFrame(qr_card, fg_color="#ffffff", corner_radius=12)
        qr_bg.pack(padx=18)
        self.qr_label = ctk.CTkLabel(qr_bg, text="")
        self.qr_label.pack(padx=10, pady=10)

        self.qr_info = ctk.CTkLabel(qr_card, text="", font=ctk.CTkFont("Consolas", 10), text_color=MUTED)
        self.qr_info.pack(pady=(8, 8))

        qr_btns = ctk.CTkFrame(qr_card, fg_color="transparent")
        qr_btns.pack(fill="x", padx=18, pady=(0, 10))
        ctk.CTkButton(qr_btns, text="New QR", height=32, corner_radius=8, fg_color=CARD_ALT, hover_color=BORDER, command=self._generate_qr).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(qr_btns, text="Mini Float", height=32, corner_radius=8, fg_color=ACCENT_DARK, hover_color=ACCENT, command=self._toggle_mini_qr).pack(side="left", fill="x", expand=True)

        # Manual pair fallback
        ctk.CTkFrame(qr_card, fg_color=BORDER, height=1).pack(fill="x", padx=18, pady=6)
        ctk.CTkLabel(qr_card, text="Manual Pair (IP:Port + Code)", font=ctk.CTkFont("Segoe UI", 11, "bold"), text_color=MUTED).pack(anchor="w", padx=18, pady=(2, 4))
        self.manual_addr_entry = ctk.CTkEntry(qr_card, placeholder_text="192.168.x.x:port", height=32, corner_radius=8, fg_color=CARD_ALT, border_color=BORDER)
        self.manual_addr_entry.pack(fill="x", padx=18, pady=(0, 6))
        m_row = ctk.CTkFrame(qr_card, fg_color="transparent")
        m_row.pack(fill="x", padx=18, pady=(0, 12))
        self.manual_code_entry = ctk.CTkEntry(m_row, placeholder_text="6-digit code", height=32, corner_radius=8, fg_color=CARD_ALT, border_color=BORDER)
        self.manual_code_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(m_row, text="Pair", width=66, height=32, corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=BG, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=self._manual_pair).pack(side="left")

        # Remote / Tailscale connect (second home / over internet)
        ctk.CTkFrame(qr_card, fg_color=BORDER, height=1).pack(fill="x", padx=18, pady=6)
        ctk.CTkLabel(qr_card, text="Remote / Tailscale (100.x.y.z:port)", font=ctk.CTkFont("Segoe UI", 10, "bold"), text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 3))
        t_row = ctk.CTkFrame(qr_card, fg_color="transparent")
        t_row.pack(fill="x", padx=18, pady=(0, 10))
        self.remote_addr_entry = ctk.CTkEntry(t_row, placeholder_text="100.x.y.z:5555", height=30, corner_radius=8, fg_color=CARD_ALT, border_color=BORDER)
        last_remote = self.cache.get("global", {}).get("last_remote_addr", "")
        if last_remote:
            self.remote_addr_entry.insert(0, last_remote)
        self.remote_addr_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ctk.CTkButton(t_row, text="Go", width=44, height=30, corner_radius=8, fg_color=ACCENT_DARK, hover_color=ACCENT, font=ctk.CTkFont("Segoe UI", 11, "bold"), command=self._remote_connect_async).pack(side="left", padx=(0, 4))
        ctk.CTkButton(t_row, text="TS", width=36, height=30, corner_radius=8, fg_color=CARD_ALT, hover_color=BORDER, text_color=SUCCESS, font=ctk.CTkFont("Segoe UI", 10, "bold"), command=self._detect_tailscale_async).pack(side="left")

        # Right column: Devices + Profile
        right = ctk.CTkFrame(page, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)

        dev_card = ctk.CTkFrame(right, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        dev_card.grid(row=0, column=0, sticky="nsew", pady=(0, 12))

        d_hdr = ctk.CTkFrame(dev_card, fg_color="transparent")
        d_hdr.pack(fill="x", padx=16, pady=(14, 8))
        ctk.CTkLabel(d_hdr, text="Connected Phones", font=ctk.CTkFont("Segoe UI", 14, "bold"), text_color=FG).pack(side="left")

        ctk.CTkButton(d_hdr, text="Refresh", width=72, height=28, corner_radius=7, fg_color=CARD_ALT, hover_color=BORDER, command=self._refresh_devices_async).pack(side="right")
        ctk.CTkButton(d_hdr, text="USB → Wi-Fi", width=92, height=28, corner_radius=7, fg_color="#3b2f0b", hover_color="#574410", text_color=WARN, command=self._usb_to_wifi_async).pack(side="right", padx=(0, 6))
        ctk.CTkButton(d_hdr, text="Probe Hotspot", width=102, height=28, corner_radius=7, fg_color="#0e2a38", hover_color="#163f54", text_color=ACCENT_BRIGHT, command=self._probe_hotspot_async).pack(side="right", padx=(0, 6))
        ctk.CTkButton(d_hdr, text="Reconnect", width=82, height=28, corner_radius=7, fg_color=CARD_ALT, hover_color=BORDER, text_color=ACCENT_BRIGHT, command=self._reconnect_cached_async).pack(side="right", padx=(0, 6))

        tree_wrap = ctk.CTkFrame(dev_card, fg_color=CARD_ALT, corner_radius=10)
        tree_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self.tree = ttk.Treeview(
            tree_wrap,
            columns=("model", "serial", "battery", "temp", "ram", "cpu", "ip", "status"),
            show="headings",
            selectmode="browse",
            style="Dark.Treeview",
        )
        for col, text, w, anchor in [
            ("model", "Phone", 132, "w"),
            ("serial", "Connection", 142, "w"),
            ("battery", "Bat", 58, "center"),
            ("temp", "Temp", 58, "center"),
            ("ram", "RAM Free", 70, "center"),
            ("cpu", "CPU", 52, "center"),
            ("ip", "Wi-Fi IP", 96, "center"),
            ("status", "State", 56, "center"),
        ]:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=anchor)
        self.tree.pack(fill="both", expand=True, padx=4, pady=4)
        self.tree.bind("<<TreeviewSelect>>", self._on_device_select)

        acts = ctk.CTkFrame(dev_card, fg_color="transparent")
        acts.pack(fill="x", padx=16, pady=(0, 14))
        btn_mirror = ctk.CTkButton(acts, text="Mirror Screen", height=36, corner_radius=9, fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=BG, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=self._mirror_selected)
        btn_mirror.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.accent_buttons.append(btn_mirror)
        ctk.CTkButton(acts, text="Tile All", height=36, width=74, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, text_color=ACCENT_BRIGHT, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=self._tile_mirror_all).pack(side="left", padx=(0, 4))
        ctk.CTkOptionMenu(acts, variable=self.grid_count_var, values=["Auto", "2", "4", "6", "8", "10"], width=68, height=36, corner_radius=9, fg_color=CARD_ALT, button_color=BORDER).pack(side="left", padx=(0, 6))
        ctk.CTkButton(acts, text="Audio Only", height=36, width=94, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, text_color=FG, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=self._audio_only_selected).pack(side="left", padx=(0, 6))
        dex_btn = ctk.CTkButton(acts, text="Android Dex", height=36, width=98, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, text_color=FG, command=self._launch_android_dex)
        dex_btn.pack(side="left", padx=(0, 6))
        if not self.dex_exe_path:
            dex_btn.configure(state="disabled")
        ctk.CTkButton(acts, text="Disconnect", height=36, width=92, corner_radius=9, fg_color="#3b1d24", hover_color="#5b2530", text_color="#fca5a5", command=self._disconnect_selected).pack(side="left")

        # Profile & Automation Card
        prof = ctk.CTkFrame(right, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        prof.grid(row=1, column=0, sticky="ew")

        p_hdr = ctk.CTkLabel(prof, text="Per-Phone Mirror Profile & Automation", font=ctk.CTkFont("Segoe UI", 12, "bold"), text_color=FG)
        p_hdr.pack(anchor="w", padx=16, pady=(12, 8))

        r1 = ctk.CTkFrame(prof, fg_color="transparent")
        r1.pack(fill="x", padx=16, pady=(0, 8))
        for label, var, vals, w in [
            ("Codec", self.codec_var, ["h264", "h265"], 84),
            ("Bitrate", self.bitrate_var, ["4M", "8M", "12M", "16M", "24M"], 84),
            ("FPS", self.fps_var, ["30", "60", "90", "120"], 76),
            ("Audio", self.audio_var, ["output", "mic", "off"], 90),
        ]:
            ctk.CTkLabel(r1, text=label, text_color=MUTED, font=ctk.CTkFont("Segoe UI", 11)).pack(side="left", padx=(0, 5))
            ctk.CTkOptionMenu(
                r1, variable=var, values=vals, width=w, height=28, corner_radius=7,
                fg_color=CARD_ALT, button_color=BORDER, command=lambda _v: self._save_cache(),
            ).pack(side="left", padx=(0, 14))

        r2 = ctk.CTkFrame(prof, fg_color="transparent")
        r2.pack(fill="x", padx=16, pady=(0, 12))
        switches = [
            ("HyperOS UHID", self.uhid_input_var),
            ("Auto-mirror QR", self.auto_mirror_var),
            ("Auto-install APK", self.auto_companion_var),
            ("Hotspot auto", self.hotspot_auto_var),
            ("Watchdog", self.watchdog_var),
            ("Screen off", self.screen_off_var),
            ("Stay awake", self.stay_awake_var),
            ("Tray", self.hide_to_tray_var),
        ]
        for text, var in switches:
            cb = ctk.CTkCheckBox(
                r2, text=text, variable=var, command=self._save_cache,
                checkbox_width=18, checkbox_height=18, corner_radius=5,
                fg_color=ACCENT, hover_color=ACCENT_BRIGHT,
                font=ctk.CTkFont("Segoe UI", 11), text_color=FG,
            )
            cb.pack(side="left", padx=(0, 10))
            self.accent_checkboxes.append(cb)

        return page

    # --------------------------------------------------------- Mirror Page --

    def _build_mirror_page(self, parent) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)

        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.pack(fill="x", padx=16, pady=(12, 8))
        btn_dock = ctk.CTkButton(
            bar, text="Dock Selected Phone", height=32, corner_radius=8,
            fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=BG,
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self._embed_mirror_selected,
        )
        btn_dock.pack(side="left", padx=(0, 8))
        self.accent_buttons.append(btn_dock)
        ctk.CTkButton(bar, text="Pop Out", width=86, height=32, corner_radius=8, fg_color=CARD_ALT, hover_color=BORDER, command=self._popout_embedded_mirror).pack(side="left", padx=(0, 8))
        ctk.CTkButton(bar, text="Stop", width=72, height=32, corner_radius=8, fg_color="#3b1d24", hover_color="#5b2530", text_color="#fca5a5", command=self._stop_embedded_mirror).pack(side="left", padx=(0, 8))
        self.fps_badge = ctk.CTkLabel(
            bar, text="FPS: --", fg_color=CARD_ALT, corner_radius=8,
            padx=10, pady=4, text_color=SUCCESS, font=ctk.CTkFont("Consolas", 11, "bold"),
        )
        self.fps_badge.pack(side="left")
        self.mirror_info_lbl = ctk.CTkLabel(bar, text="Zero-copy D3D11VA (scrcpy SDL3) docked inside app.", text_color=MUTED, font=ctk.CTkFont("Segoe UI", 11))
        self.mirror_info_lbl.pack(side="right")

        self.mirror_host = tk.Frame(page, bg="#05080f", highlightthickness=1, highlightbackground=BORDER)
        self.mirror_host.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        self.mirror_host.bind("<Configure>", self._resize_embedded_mirror)
        self.mirror_placeholder = tk.Label(
            self.mirror_host,
            text="Click 'Dock Selected Phone' or launch any app with 'Open Embedded DeX'\nto mirror directly inside mexxz bugger.",
            bg="#05080f", fg=MUTED, font=("Segoe UI", 11),
        )
        self.mirror_placeholder.place(relx=0.5, rely=0.5, anchor="center")
        return page

    # ----------------------------------------------------------- Apps Page --

    def _build_apps_page(self, parent) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)

        top = ctk.CTkFrame(page, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(16, 10))
        ctk.CTkLabel(top, text="Virtual Display App Launcher", font=ctk.CTkFont("Segoe UI", 15, "bold"), text_color=FG).pack(side="left")
        ctk.CTkButton(top, text="Load Phone Apps", height=34, corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=BG, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=self._load_apps_async).pack(side="right")

        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=(0, 10))
        ctk.CTkEntry(bar, textvariable=self.app_search_var, placeholder_text="Search package name…", height=34, corner_radius=8, fg_color=CARD_ALT, border_color=BORDER).pack(side="left", fill="x", expand=True, padx=(0, 12))
        ctk.CTkLabel(bar, text="Display Mode:", text_color=MUTED, font=ctk.CTkFont("Segoe UI", 11)).pack(side="left", padx=(0, 6))
        ctk.CTkOptionMenu(bar, variable=self.vd_preset_var, values=list(DISPLAY_PRESETS.keys()), width=190, height=34, corner_radius=8, fg_color=CARD_ALT, button_color=BORDER).pack(side="left")

        lw = ctk.CTkScrollableFrame(page, fg_color=BG, corner_radius=12)
        lw.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        self.app_grid_frame = lw
        self.selected_app_pkg: str | None = None
        self.app_tile_buttons: dict[str, ctk.CTkButton] = {}
        self.app_grid_hint = ctk.CTkLabel(
            lw,
            text="Connect a phone & click 'Load Phone Apps' (or sync from companion) to populate your DeX desktop.",
            text_color=MUTED,
            font=ctk.CTkFont("Segoe UI", 12),
        )
        self.app_grid_hint.grid(row=0, column=0, padx=20, pady=40)

        btns = ctk.CTkFrame(page, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(0, 6))
        ctk.CTkButton(btns, text="Open Embedded DeX", height=34, corner_radius=9, fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=BG, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=lambda: self._launch_selected_app(virtual=True, embed=True)).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btns, text="Open Virtual Window", height=34, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, command=lambda: self._launch_selected_app(virtual=True, embed=False)).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btns, text="Open on Phone", height=34, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, command=lambda: self._launch_selected_app(virtual=False)).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btns, text="Force Stop", height=34, corner_radius=9, fg_color="#3b1d24", hover_color="#5b2530", text_color="#fca5a5", command=self._force_stop_selected_app).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btns, text="Shortcut", height=34, width=82, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, text_color=ACCENT_BRIGHT, command=self._create_desktop_shortcut).pack(side="left")

        clone_bar = ctk.CTkFrame(page, fg_color="transparent")
        clone_bar.pack(fill="x", padx=18, pady=(0, 14))
        ctk.CTkLabel(clone_bar, text="Dual Space / Clone:", text_color=MUTED, font=ctk.CTkFont("Segoe UI", 11, "bold")).pack(side="left", padx=(0, 6))
        self.clone_user_menu = ctk.CTkOptionMenu(clone_bar, variable=self.clone_user_var, values=["0"], width=78, height=30, corner_radius=7, fg_color=CARD_ALT, button_color=BORDER)
        self.clone_user_menu.pack(side="left", padx=(0, 6))
        ctk.CTkButton(clone_bar, text="Refresh", width=70, height=30, corner_radius=7, fg_color=CARD_ALT, hover_color=BORDER, command=self._list_clone_users_async).pack(side="left", padx=(0, 5))
        ctk.CTkButton(clone_bar, text="Create Clone", width=96, height=30, corner_radius=7, fg_color=CARD_ALT, hover_color=BORDER, text_color=WARN, command=self._create_clone_user_async).pack(side="left", padx=(0, 5))
        ctk.CTkButton(clone_bar, text="Install in Clone", width=110, height=30, corner_radius=7, fg_color=CARD_ALT, hover_color=BORDER, text_color=SUCCESS, command=self._install_app_in_clone_async).pack(side="left", padx=(0, 5))
        ctk.CTkButton(clone_bar, text="Launch in Clone", width=110, height=30, corner_radius=7, fg_color=CARD_ALT, hover_color=BORDER, text_color=ACCENT_BRIGHT, command=self._launch_app_in_clone_async).pack(side="left", padx=(0, 5))
        ctk.CTkButton(clone_bar, text="Remove", width=70, height=30, corner_radius=7, fg_color="#3b1d24", hover_color="#5b2530", text_color="#fca5a5", command=self._remove_clone_user_async).pack(side="left")
        return page

    # -------------------------------------------------- Notifications Page --

    def _build_notifs_page(self, parent) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)

        top = ctk.CTkFrame(page, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(16, 10))
        ctk.CTkLabel(top, text="Live Phone Notifications (:3899 Bridge)", font=ctk.CTkFont("Segoe UI", 15, "bold"), text_color=FG).pack(side="left")
        ctk.CTkButton(top, text="Clear All", width=90, height=32, corner_radius=8, fg_color=CARD_ALT, hover_color=BORDER, command=self._clear_notifications).pack(side="right")

        clip_bar = ctk.CTkFrame(page, fg_color="transparent")
        clip_bar.pack(fill="x", padx=18, pady=(0, 10))
        ctk.CTkCheckBox(
            clip_bar, text="Auto-sync PC Clipboard → Phone (live)", variable=self.clip_sync_var,
            command=self._save_cache, checkbox_width=18, checkbox_height=18, corner_radius=5,
            fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=FG,
        ).pack(side="left")

        tw = ctk.CTkFrame(page, fg_color=CARD_ALT, corner_radius=10)
        tw.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        self.notif_tree = ttk.Treeview(tw, columns=("time", "app", "title", "text"), show="headings", selectmode="browse", style="Dark.Treeview")
        for col, text, w, anchor in [
            ("time", "Time", 76, "center"),
            ("app", "App", 130, "w"),
            ("title", "Title", 180, "w"),
            ("text", "Message", 380, "w"),
        ]:
            self.notif_tree.heading(col, text=text)
            self.notif_tree.column(col, width=w, anchor=anchor)
        self.notif_tree.pack(fill="both", expand=True, padx=4, pady=4)
        return page

    # ---------------------------------------------------------- Files Page --

    def _build_files_page(self, parent) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)

        top = ctk.CTkFrame(page, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 6))
        ctk.CTkButton(top, text="↑ Up", width=58, height=30, corner_radius=8, fg_color=CARD_ALT, hover_color=BORDER, command=self._dir_up).pack(side="left", padx=(0, 6))
        entry = ctk.CTkEntry(top, textvariable=self.path_var, height=30, corner_radius=8, fg_color=CARD_ALT, border_color=BORDER, font=ctk.CTkFont("Consolas", 11))
        entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        entry.bind("<Return>", lambda _e: self._list_remote_dir_async(self.path_var.get().strip() or "/sdcard"))
        ctk.CTkEntry(top, textvariable=self.file_filter_var, placeholder_text="Filter…", width=120, height=30, corner_radius=8, fg_color=CARD_ALT, border_color=BORDER).pack(side="left", padx=(0, 6))
        ctk.CTkButton(top, text="Go", width=54, height=30, corner_radius=8, fg_color=ACCENT_DARK, hover_color=ACCENT, command=lambda: self._list_remote_dir_async(self.path_var.get().strip() or "/sdcard")).pack(side="left")

        qbar = ctk.CTkFrame(page, fg_color="transparent")
        qbar.pack(fill="x", padx=18, pady=(0, 6))
        for lbl, path in [("SD", "/sdcard"), ("DCIM", "/sdcard/DCIM"), ("Download", "/sdcard/Download"), ("Pictures", "/sdcard/Pictures"), ("Documents", "/sdcard/Documents"), ("Music", "/sdcard/Music")]:
            ctk.CTkButton(qbar, text=lbl, height=24, width=72, corner_radius=6, fg_color=CARD_ALT, hover_color=BORDER, font=ctk.CTkFont("Segoe UI", 10), command=lambda p=path: self._list_remote_dir_async(p)).pack(side="left", padx=(0, 5))

        tw = ctk.CTkFrame(page, fg_color=CARD_ALT, corner_radius=10)
        tw.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        self.file_tree = ttk.Treeview(tw, columns=("name", "type", "size", "modified"), show="headings", selectmode="browse", style="Dark.Treeview")
        for col, text, w, anchor in [
            ("name", "Name", 340, "w"),
            ("type", "Type", 78, "center"),
            ("size", "Size", 84, "center"),
            ("modified", "Modified", 140, "center"),
        ]:
            self.file_tree.heading(col, text=text)
            self.file_tree.column(col, width=w, anchor=anchor)
        self.file_tree.pack(fill="both", expand=True, padx=4, pady=4)
        self.file_tree.bind("<Double-Button-1>", self._on_file_double_click)

        btns = ctk.CTkFrame(page, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(0, 14))
        btn_up = ctk.CTkButton(btns, text="Upload", height=34, width=78, corner_radius=9, fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=BG, font=ctk.CTkFont("Segoe UI", 11, "bold"), command=self._upload_file_to_current_dir)
        btn_up.pack(side="left", padx=(0, 5))
        self.accent_buttons.append(btn_up)
        ctk.CTkButton(btns, text="Download", height=34, width=82, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, command=self._download_selected_file).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btns, text="Open", height=34, width=64, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, text_color=ACCENT_BRIGHT, command=self._preview_selected_file).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btns, text="New Folder", height=34, width=88, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, command=self._mkdir_dialog).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btns, text="Rename", height=34, width=74, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, command=self._rename_selected_file).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btns, text="Install APK", height=34, width=88, corner_radius=9, fg_color="#0e3b2e", hover_color="#145340", text_color=SUCCESS, command=self._install_apk_dialog).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btns, text="Delete", height=34, width=70, corner_radius=9, fg_color="#3b1d24", hover_color="#5b2530", text_color="#fca5a5", command=self._delete_selected_file).pack(side="right")
        return page

    # ------------------------------------------------------- Controls Page --

    def _build_controls_page(self, parent) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_columnconfigure(1, weight=1)

        c1 = ctk.CTkFrame(page, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        ctk.CTkLabel(c1, text="Navigation & Hardware Keys", font=ctk.CTkFont("Segoe UI", 14, "bold"), text_color=FG).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkCheckBox(
            c1, text="Control ALL connected phones at once (Broadcast mode)",
            variable=self.broadcast_all_var, command=self._save_cache,
            checkbox_width=18, checkbox_height=18, corner_radius=5,
            fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=ACCENT_BRIGHT,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
        ).pack(anchor="w", padx=18, pady=(0, 8))

        nav = ctk.CTkFrame(c1, fg_color="transparent")
        nav.pack(fill="x", padx=18, pady=6)
        for lbl, code in [("◀ Back", 4), ("● Home", 3), ("■ Recents", 187)]:
            ctk.CTkButton(nav, text=lbl, height=40, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, command=lambda k=code: self._send_key(k)).pack(side="left", fill="x", expand=True, padx=4)

        hw = ctk.CTkFrame(c1, fg_color="transparent")
        hw.pack(fill="x", padx=18, pady=6)
        for lbl, code, col in [("Wake", 224, SUCCESS), ("Power", 26, WARN), ("Vol -", 25, FG), ("Vol +", 24, FG)]:
            ctk.CTkButton(hw, text=lbl, height=40, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, text_color=col, command=lambda k=code: self._send_key(k)).pack(side="left", fill="x", expand=True, padx=4)

        ctk.CTkButton(c1, text="📋 Type PC Clipboard on Phone", height=38, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, command=self._type_clipboard_on_phone).pack(fill="x", padx=22, pady=(12, 8))

        ctk.CTkLabel(c1, text="Dex System Toggles", font=ctk.CTkFont("Segoe UI", 12, "bold"), text_color=MUTED).pack(anchor="w", padx=22, pady=(4, 6))
        t1 = ctk.CTkFrame(c1, fg_color="transparent")
        t1.pack(fill="x", padx=18, pady=(0, 6))
        for lbl, cmd in [("Wi-Fi ON", "svc wifi enable"), ("Wi-Fi OFF", "svc wifi disable"), ("BT ON", "svc bluetooth enable"), ("BT OFF", "svc bluetooth disable")]:
            ctk.CTkButton(t1, text=lbl, height=34, corner_radius=8, fg_color=CARD_ALT, hover_color=BORDER, font=ctk.CTkFont("Segoe UI", 11), command=lambda c=cmd: self._run_quick_adb_shell(c)).pack(side="left", fill="x", expand=True, padx=3)

        t2 = ctk.CTkFrame(c1, fg_color="transparent")
        t2.pack(fill="x", padx=18, pady=(0, 6))
        for lbl, cmd in [("Data ON", "svc data enable"), ("Data OFF", "svc data disable"), ("Airplane", "cmd connectivity airplane-mode enable"), ("Air OFF", "cmd connectivity airplane-mode disable")]:
            ctk.CTkButton(t2, text=lbl, height=32, corner_radius=8, fg_color=CARD_ALT, hover_color=BORDER, font=ctk.CTkFont("Segoe UI", 11), command=lambda c=cmd: self._run_quick_adb_shell(c)).pack(side="left", fill="x", expand=True, padx=3)

        t3 = ctk.CTkFrame(c1, fg_color="transparent")
        t3.pack(fill="x", padx=18, pady=(0, 12))
        for lbl, cmd in [("Rotate 0°", "settings put system accelerometer_rotation 0 && settings put system user_rotation 0"), ("Rotate 90°", "settings put system accelerometer_rotation 0 && settings put system user_rotation 1"), ("Auto-Rot", "settings put system accelerometer_rotation 1"), ("Mute", "input keyevent 164")]:
            ctk.CTkButton(t3, text=lbl, height=32, corner_radius=8, fg_color=CARD_ALT, hover_color=BORDER, font=ctk.CTkFont("Segoe UI", 11), command=lambda c=cmd: self._run_quick_adb_shell(c)).pack(side="left", fill="x", expand=True, padx=3)

        ctk.CTkLabel(c1, text="Volume Sliders (Media / Ring / Alarm)", font=ctk.CTkFont("Segoe UI", 12, "bold"), text_color=MUTED).pack(anchor="w", padx=22, pady=(2, 4))
        for stream_name, stream_id, mx in [("Media", 3, 15), ("Ring", 2, 15), ("Alarm", 4, 15)]:
            vr = ctk.CTkFrame(c1, fg_color="transparent")
            vr.pack(fill="x", padx=20, pady=2)
            ctk.CTkLabel(vr, text=stream_name, width=52, anchor="w", text_color=MUTED, font=ctk.CTkFont("Segoe UI", 11)).pack(side="left")
            sl = ctk.CTkSlider(
                vr, from_=0, to=mx, number_of_steps=mx,
                progress_color=ACCENT, button_color=ACCENT_BRIGHT,
                command=lambda val, sid=stream_id: self._set_volume(sid, int(round(val))),
            )
            sl.set(7)
            sl.pack(side="left", fill="x", expand=True, padx=6)
            self.accent_sliders.append(sl)
        ctk.CTkFrame(c1, fg_color="transparent", height=8).pack()

        c2 = ctk.CTkFrame(page, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        c2.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        ctk.CTkLabel(c2, text="Capture & Camera Mode", font=ctk.CTkFont("Segoe UI", 14, "bold"), text_color=FG).pack(anchor="w", padx=18, pady=(16, 12))

        ctk.CTkButton(c2, text="📸 Take Screenshot (PNG)", height=40, corner_radius=9, fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=BG, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=self._take_screenshot_async).pack(fill="x", padx=18, pady=6)
        ctk.CTkButton(c2, text="🎥 Record Screen (MP4)", height=40, corner_radius=9, fg_color=CARD_ALT, hover_color=BORDER, text_color=ACCENT_BRIGHT, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=self._record_screen).pack(fill="x", padx=18, pady=6)

        ctk.CTkFrame(c2, fg_color=BORDER, height=1).pack(fill="x", padx=18, pady=14)
        cam_row = ctk.CTkFrame(c2, fg_color="transparent")
        cam_row.pack(fill="x", padx=18, pady=(0, 18))
        ctk.CTkOptionMenu(cam_row, variable=self.camera_facing_var, values=["back", "front"], width=86, height=38, corner_radius=8, fg_color=CARD_ALT, button_color=BORDER).pack(side="left", padx=(0, 6))
        ctk.CTkOptionMenu(cam_row, variable=self.camera_size_var, values=["1280x720", "1920x1080", "640x480"], width=108, height=38, corner_radius=8, fg_color=CARD_ALT, button_color=BORDER).pack(side="left", padx=(0, 6))
        ctk.CTkButton(cam_row, text="Open Webcam Preview", height=38, corner_radius=9, fg_color=ACCENT_DARK, hover_color=ACCENT, command=self._launch_camera).pack(side="left", fill="x", expand=True)
        return page

    # ---------------------------------------------------------- Shell Page --

    def _build_shell_page(self, parent) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)

        presets = ctk.CTkFrame(page, fg_color="transparent")
        presets.pack(fill="x", padx=18, pady=(16, 8))
        ctk.CTkLabel(presets, text="Quick:", text_color=MUTED, font=ctk.CTkFont("Segoe UI", 11, "bold")).pack(side="left", padx=(0, 8))
        for lbl, cmd in [
            ("Battery", "dumpsys battery"),
            ("IP Addr", "ip -f inet addr show wlan0"),
            ("Screen Size", "wm size"),
            ("Logcat (80)", "logcat -d -t 80"),
            ("Reboot", "reboot"),
        ]:
            ctk.CTkButton(presets, text=lbl, height=28, width=82, corner_radius=7, fg_color=CARD_ALT, hover_color=BORDER, command=lambda c=cmd: self._run_shell_cmd_async(c)).pack(side="left", padx=3)

        self.shell_out = ctk.CTkTextbox(page, fg_color=BG, text_color="#a5f3fc", font=ctk.CTkFont("Consolas", 11), corner_radius=10)
        self.shell_out.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        inp = ctk.CTkFrame(page, fg_color="transparent")
        inp.pack(fill="x", padx=18, pady=(0, 16))
        self.shell_entry = ctk.CTkEntry(inp, placeholder_text="Enter adb shell command… (e.g. getprop ro.product.model)", height=36, corner_radius=9, fg_color=CARD_ALT, border_color=BORDER, font=ctk.CTkFont("Consolas", 11))
        self.shell_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.shell_entry.bind("<Return>", lambda _e: self._submit_shell_entry())
        ctk.CTkButton(inp, text="Run", width=86, height=36, corner_radius=9, fg_color=ACCENT, hover_color=ACCENT_BRIGHT, text_color=BG, font=ctk.CTkFont("Segoe UI", 12, "bold"), command=self._submit_shell_entry).pack(side="left")
        return page

    # ------------------------------------------------------------- Logging --

    def _emit(self, kind: str, payload: object) -> None:
        self.events.put((kind, payload))

    def _log(self, msg: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self._emit("log", f"[{stamp}] {msg}")

    def _set_status(self, text: str, fg: str, bg: str) -> None:
        self._emit("status", (text, fg, bg))

    def _log_startup_info(self) -> None:
        self._log(f"{APP_NAME} initialized.")
        self._log(f"ADB: {self.adb_path or 'MISSING'}")
        self._log(f"scrcpy: {self.scrcpy_path or 'MISSING'}")

    # ---------------------------------------------------------------- Tray --

    def _start_tray_icon(self) -> None:
        if pystray is None:
            return
        try:
            menu = pystray.Menu(
                pystray.MenuItem(f"Open {APP_NAME}", lambda: self.after(0, self._show_window), default=True),
                pystray.MenuItem("New QR", lambda: self.after(0, self._generate_qr)),
                pystray.MenuItem("Mini QR Float", lambda: self.after(0, self._toggle_mini_qr)),
                pystray.MenuItem("Mirror Selected", lambda: self.after(0, self._mirror_selected)),
                pystray.MenuItem("Install Companion (Dev)", lambda: self.after(0, self._install_companion_selected)),
                pystray.MenuItem("ADB Shell (Dev)", lambda: self.after(0, lambda: (self._show_window(), self._show_page("shell")))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", lambda: self.after(0, self._quit_app)),
            )
            self.tray_icon = pystray.Icon("mexxz_bugger", make_brand_icon(64), APP_NAME, menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception as exc:
            self._log(f"Tray unavailable: {exc}")

    def _show_window(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def _on_window_close(self) -> None:
        if self.hide_to_tray_var.get() and self.tray_icon is not None and not self.exiting:
            self.withdraw()
            self._log("Running in system tray.")
        else:
            self._quit_app()

    def _quit_app(self) -> None:
        self.exiting = True
        self.stop_event.set()
        self._save_cache()
        try:
            if self.bridge_server:
                self.bridge_server.close()
            for c in list(self.bridge_clients):
                c.close()
            for b in self.browsers:
                b.cancel()
            if self.zeroconf:
                self.zeroconf.close()
            if self.tray_icon:
                self.tray_icon.stop()
        except Exception:
            pass
        self.destroy()

    # ------------------------------------------------------------------ QR --

    def _generate_qr(self) -> None:
        self.service_name = f"mexxz-{''.join(random.choices(string.digits, k=8))}"
        self.password = random_token(8)
        self.qr_payload = f"WIFI:T:ADB;S:{self.service_name};P:{self.password};;"

        pil_img = make_qr_pil(self.qr_payload, 200)
        self.qr_ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(200, 200))
        self.qr_label.configure(image=self.qr_ctk_img)
        self.qr_info.configure(text=f"Service: {self.service_name}")

        if self.mini_qr_win and self.mini_qr_win.winfo_exists() and self.mini_qr_label:
            mini_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(150, 150))
            self.mini_qr_label.configure(image=mini_img)
            self.mini_qr_label.image = mini_img

        with self.lock:
            self.waiting_for_pair = True
            self.paired_targets.clear()
            self.pairing_in_flight.clear()

        self._set_status("● Waiting for QR scan", ACCENT_BRIGHT, "#0e2a38")
        self._log(f"New QR ready ({self.service_name}).")

    def _toggle_mini_qr(self) -> None:
        if self.mini_qr_win and self.mini_qr_win.winfo_exists():
            self.mini_qr_win.destroy()
            self.mini_qr_win = None
            return
        win = ctk.CTkToplevel(self)
        win.title(f"{APP_NAME} — Mini QR")
        win.geometry("190x215")
        win.attributes("-topmost", True)
        win.configure(fg_color=CARD)
        wrap = ctk.CTkFrame(win, fg_color="#ffffff", corner_radius=10)
        wrap.pack(padx=12, pady=(12, 6))
        pil = make_qr_pil(self.qr_payload, 150)
        img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(150, 150))
        lbl = ctk.CTkLabel(wrap, image=img, text="")
        lbl.image = img
        lbl.pack(padx=6, pady=6)
        ctk.CTkLabel(win, text="Scan to pair phone", font=ctk.CTkFont("Segoe UI", 10, "bold"), text_color=MUTED).pack()
        self.mini_qr_win = win
        self.mini_qr_label = lbl

    # --------------------------------------------------------- Background --

    def _start_background_services(self) -> None:
        threading.Thread(target=self._start_bridge_server, daemon=True).start()
        threading.Thread(target=self._init_adb_and_mdns, daemon=True).start()
        threading.Thread(target=self._poll_devices_loop, daemon=True).start()
        threading.Thread(target=self._poll_adb_mdns_loop, daemon=True).start()
        threading.Thread(target=self._hotspot_watcher_loop, daemon=True).start()
        threading.Thread(target=lambda: self._check_update_async(manual=False), daemon=True).start()

    def _start_bridge_server(self) -> None:
        """TCP JSON-lines server for com.mexxz.bugger companion app over `adb reverse tcp:3899`."""
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", BRIDGE_PORT))
            srv.listen(8)
            self.bridge_server = srv
            self._log(f"Companion bridge listening on 127.0.0.1:{BRIDGE_PORT}")
            while not self.stop_event.is_set():
                try:
                    conn, _addr = srv.accept()
                except OSError:
                    break
                with self.lock:
                    self.bridge_clients.append(conn)
                self._emit("bridge", (f"Bridge :3899: {len(self.bridge_clients)} linked", SUCCESS))
                threading.Thread(target=self._handle_bridge_client, args=(conn,), daemon=True).start()
        except Exception as exc:
            self._log(f"Bridge server error: {exc}")

    def _handle_bridge_client(self, conn: socket.socket) -> None:
        buf = ""
        try:
            while not self.stop_event.is_set():
                data = conn.recv(65536)
                if not data:
                    break
                buf += data.decode("utf-8", errors="ignore")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if line:
                        self._handle_bridge_message(line, conn)
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass
            with self.lock:
                if conn in self.bridge_clients:
                    self.bridge_clients.remove(conn)
                n = len(self.bridge_clients)
            self._emit("bridge", (f"Bridge :3899: {n} linked" if n else "Bridge :3899: idle", SUCCESS if n else MUTED))

    def _handle_bridge_message(self, raw: str, conn: socket.socket) -> None:
        try:
            msg = json.loads(raw)
        except Exception:
            return
        mtype = msg.get("type")
        if mtype == "hello":
            model = f"{msg.get('brand', '')} {msg.get('model', '')}".strip()
            bat = msg.get("battery", -1)
            sdk = msg.get("sdk", "")
            notif = "Notif ON" if msg.get("notif_access") else "Notif OFF"
            self._log(f"[Companion] {model} • API {sdk} • {bat}% • {notif}")
        elif mtype == "exec_adb":
            cmd = msg.get("cmd", "").strip()
            serial = self._selected_serial(silent=True)
            if cmd and serial:
                def run_reply():
                    rc, out = self._run_adb(["-s", serial, "shell", cmd], timeout=20)
                    reply = json.dumps({"type": "cmd_result", "output": out.strip() or f"(exit {rc})"}) + "\n"
                    try:
                        conn.sendall(reply.encode("utf-8"))
                    except Exception:
                        pass
                threading.Thread(target=run_reply, daemon=True).start()
        elif mtype == "apps":
            items = msg.get("items", [])
            pkgs = []
            for it in items:
                pkg = it.get("pkg", "")
                lbl = it.get("label", pkg)
                if pkg:
                    self.app_labels[pkg] = lbl
                    pkgs.append(pkg)
            if pkgs:
                self.installed_apps = sorted(pkgs, key=lambda p: self.app_labels.get(p, p).lower())
                self._emit("apps", self.installed_apps)
                self._log(f"[Companion] Synced {len(pkgs)} apps with real names.")
        elif mtype == "notif":
            title = msg.get("title", "")
            text = msg.get("text", "")
            pkg = msg.get("pkg", "")
            app_short = pkg.split(".")[-1] if pkg else "App"
            stamp = time.strftime("%H:%M:%S")
            self.notifications.insert(0, (stamp, app_short, title, text))
            del self.notifications[200:]
            self._emit("notif", (stamp, app_short, title, text))
            self._log(f"[Notif:{app_short}] {title} — {text}")
        elif mtype == "clipboard":
            text = msg.get("text", "")
            if text:
                self._emit("clipboard_set", text)
                self._log(f"[Clipboard] Received {len(text)} chars from phone.")
        elif mtype == "cmd_result":
            self._emit("shell", f"[Companion:{msg.get('mode')}]\n{msg.get('output', '')}\n\n")

    def _init_adb_and_mdns(self) -> None:
        if self.adb_path:
            self._run_adb(["start-server"], timeout=10)
            if self.auto_reconnect_var.get():
                self._reconnect_cached()
        try:
            self.zeroconf = Zeroconf()
            listener = AdbMdnsListener(self._on_mdns_service)
            self.browsers = [
                ServiceBrowser(self.zeroconf, PAIRING_SERVICE_TYPE, listener),
                ServiceBrowser(self.zeroconf, CONNECT_SERVICE_TYPE, listener),
            ]
            self._log("Dual mDNS active (zeroconf + adb mdns).")
        except Exception as exc:
            self._log(f"zeroconf skipped ({exc}); using adb mdns.")

    def _hotspot_watcher_loop(self) -> None:
        while not self.stop_event.is_set():
            gws = get_windows_gateways()
            clients = get_laptop_hotspot_clients()
            gw_set = set(gws)
            client_set = set(clients)

            if clients:
                self._emit("hotspot", f"Hotspot: {len(clients)} client(s)")
            elif gws:
                self._emit("hotspot", f"Gateway: {gws[0]}")
            else:
                self._emit("hotspot", "Hotspot: offline")

            if self.hotspot_auto_var.get() and self.adb_path:
                # 1) Laptop joined phone's hotspot -> probe new gateway IPs
                for gw in (gw_set - self.last_gateways):
                    self._probe_target_ip(gw, label="Phone hotspot")
                # 2) Phone joined laptop's Windows Mobile Hotspot -> probe new 192.168.137.x clients
                for ip in (client_set - self.last_hotspot_clients):
                    self._probe_target_ip(ip, label="Laptop hotspot client")

            self.last_gateways = gw_set
            self.last_hotspot_clients = client_set
            self.stop_event.wait(3.5)

    def _probe_hotspot_async(self) -> None:
        threading.Thread(target=self._probe_all_gateways, daemon=True).start()

    def _probe_all_gateways(self) -> None:
        clients = get_laptop_hotspot_clients()
        gws = get_windows_gateways()
        if not clients and not gws:
            self._log("No hotspot clients or active gateway found.")
            return
        for ip in clients:
            self._probe_target_ip(ip, label="Laptop hotspot client", force=True)
        for gw in gws:
            self._probe_target_ip(gw, label="Gateway", force=True)

    def _probe_target_ip(self, ip: str, label: str = "Hotspot", force: bool = False) -> None:
        now = time.time()
        if not force and (now - self.last_hotspot_probe.get(ip, 0)) < 20:
            return
        self.last_hotspot_probe[ip] = now
        # Check standard tcpip port 5555 plus any cached TLS port for this IP
        ports = [5555]
        for serial in self.cache.get("devices", {}):
            if serial.startswith(f"{ip}:"):
                try:
                    p = int(serial.rsplit(":", 1)[1])
                    if p not in ports:
                        ports.append(p)
                except ValueError:
                    pass
        found = False
        for port in ports:
            if tcp_port_open(ip, port, timeout=0.6):
                found = True
                self._log(f"{label} {ip}:{port} open — connecting…")
                rc, out = self._run_adb(["connect", f"{ip}:{port}"], timeout=8)
                self._log(out.strip() or f"connect {ip}:{port} exit {rc}")
                self._refresh_devices()
        if not found and force:
            self._log(f"{label} {ip} closed (keep Wireless Debugging ON or run USB→Wi-Fi once).")

    def _poll_adb_mdns_loop(self) -> None:
        while not self.stop_event.is_set():
            if self.adb_path:
                rc, out = self._run_adb(["mdns", "services"], timeout=6)
                if rc == 0:
                    for line in out.splitlines():
                        parts = line.split()
                        if len(parts) < 3 or ":" not in parts[2]:
                            continue
                        svc_name, svc_type, addr = parts[0], parts[1], parts[2]
                        ip, port_s = addr.rsplit(":", 1)
                        try:
                            port = int(port_s)
                        except ValueError:
                            continue
                        if "_adb-tls-pairing._tcp" in svc_type:
                            self._on_mdns_service(PAIRING_SERVICE_TYPE, svc_name, ip, port)
                        elif "_adb-tls-connect._tcp" in svc_type:
                            self._on_mdns_service(CONNECT_SERVICE_TYPE, svc_name, ip, port)
            self.stop_event.wait(2.5)

    def _on_mdns_service(self, type_: str, name: str, ip: str, port: int) -> None:
        target = f"{ip}:{port}"
        if type_ == PAIRING_SERVICE_TYPE:
            with self.lock:
                if not self.waiting_for_pair or (self.service_name and self.service_name not in name):
                    return
                if target in self.paired_targets or target in self.pairing_in_flight:
                    return
                self.pairing_in_flight.add(target)
                pw = self.password
            threading.Thread(target=self._pair_device, args=(target, pw, name), daemon=True).start()
        elif type_ == CONNECT_SERVICE_TYPE:
            with self.lock:
                recent = self.last_paired_ip == ip and (time.time() - self.last_pair_time) < 35
            if recent:
                threading.Thread(target=self._connect_device, args=(target,), daemon=True).start()

    def _pair_device(self, target: str, pw: str, name: str) -> None:
        self._set_status("● Pairing…", WARN, "#3b2f0b")
        self._log(f"Pairing with {target} ({name})…")
        rc, out = self._run_adb(["pair", target, pw], timeout=20)
        with self.lock:
            self.pairing_in_flight.discard(target)
        if rc == 0 and "paired" in out.lower():
            with self.lock:
                self.paired_targets.add(target)
                self.last_paired_ip = target.split(":", 1)[0]
                self.last_pair_time = time.time()
            self._log(f"Paired with {target}!")
            self._set_status("● Paired — connecting", SUCCESS, "#063727")
            self._refresh_devices_async()
        else:
            self._log(f"Pair failed ({target}): {out.strip() or f'exit {rc}'}")
            self._set_status("● Pair failed", DANGER, "#3b1d24")

    def _connect_device(self, target: str) -> None:
        rc, out = self._run_adb(["connect", target], timeout=12)
        if rc == 0 and "connected" in out.lower():
            self._log(f"Connected: {target}")
            self._refresh_devices_async()

    def _reconnect_cached_async(self) -> None:
        threading.Thread(target=self._reconnect_cached, daemon=True).start()

    def _reconnect_cached(self) -> None:
        targets = []
        for serial, info in self.cache.get("devices", {}).items():
            if ":" in serial:
                targets.append(serial)
            elif info.get("ip"):
                targets.append(f"{info['ip']}:5555")
        for t in dict.fromkeys(targets):
            rc, out = self._run_adb(["connect", t], timeout=5)
            if rc == 0 and "connected" in out.lower() and "cannot" not in out.lower():
                self._log(f"Reconnected: {t}")
        self._refresh_devices()

    def _usb_to_wifi_async(self) -> None:
        threading.Thread(target=self._usb_to_wifi, daemon=True).start()

    def _usb_to_wifi(self) -> None:
        usbs = [s for s, d in self.known_devices.items() if d["state"] == "device" and ":" not in s and "_adb-tls" not in s]
        if not usbs:
            self._log("Plug a phone in via USB first.")
            return
        for s in usbs:
            ip = self._get_device_ip(s)
            if not ip:
                self._log(f"No Wi-Fi IP on {s}.")
                continue
            self._run_adb(["-s", s, "tcpip", "5555"], timeout=8)
            time.sleep(1.0)
            rc, out = self._run_adb(["connect", f"{ip}:5555"], timeout=10)
            self._log(f"USB→Wi-Fi {ip}:5555: {out.strip() or f'exit {rc}'}")
        self._refresh_devices()

    def _manual_pair(self) -> None:
        addr = self.manual_addr_entry.get().strip()
        code = self.manual_code_entry.get().strip()
        if ":" not in addr or not code:
            messagebox.showwarning(APP_NAME, "Enter both IP:PORT and 6-digit pairing code.")
            return
        threading.Thread(target=self._pair_device, args=(addr, code, "manual"), daemon=True).start()

    def _remote_connect_async(self) -> None:
        addr = self.remote_addr_entry.get().strip()
        if not addr:
            messagebox.showinfo(APP_NAME, "Enter a Tailscale or remote IP (e.g. 100.x.y.z or 100.x.y.z:port).")
            return
        if ":" not in addr:
            addr = f"{addr}:5555"
        self.cache.setdefault("global", {})["last_remote_addr"] = addr
        self._save_cache()
        def work():
            self._log(f"[Remote] Connecting to {addr}…")
            rc, out = self._run_adb(["connect", addr], timeout=12)
            self._log(f"[Remote] {out.strip() or f'exit {rc}'}")
            self._refresh_devices()
        threading.Thread(target=work, daemon=True).start()

    def _detect_tailscale_async(self) -> None:
        def work():
            ts = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
            if not Path(ts).is_file() and not shutil.which("tailscale"):
                self._log("[Tailscale] Not installed. Install Tailscale on PC & phone with same account.")
                return
            try:
                proc = subprocess.run([ts, "status", "--json"], capture_output=True, text=True, timeout=8, creationflags=CREATE_NO_WINDOW)
                if proc.returncode != 0 or not proc.stdout:
                    self._log("[Tailscale] Could not read status (is Tailscale signed in?).")
                    return
                data = json.loads(proc.stdout)
                peers = (data.get("Peer") or {}).values()
                found = 0
                for peer in peers:
                    if not peer.get("Online"):
                        continue
                    os_name = str(peer.get("OS", "")).lower()
                    ips = [ip for ip in (peer.get("TailscaleIPs") or []) if ":" not in ip]
                    if not ips:
                        continue
                    if "android" in os_name:
                        ip = ips[0]
                        found += 1
                        self._log(f"[Tailscale] Found online Android: {peer.get('HostName', ip)} ({ip})")
                        self._probe_target_ip(ip, label="Tailscale", force=True)
                if found == 0:
                    self._log("[Tailscale] No online Android peers found.")
            except Exception as exc:
                self._log(f"[Tailscale] Error: {exc}")
        threading.Thread(target=work, daemon=True).start()

    def _poll_devices_loop(self) -> None:
        tick = 0
        while not self.stop_event.is_set():
            if self.adb_path:
                self._refresh_devices(fetch_stats=(tick % 3 == 0))
                if self.watchdog_var.get():
                    self._check_watchdog()
                tick += 1
            self.stop_event.wait(2.5)

    def _check_watchdog(self) -> None:
        for serial in list(self.watchdog_targets):
            if serial in self.known_devices and self.known_devices[serial]["state"] == "device":
                proc = self.active_mirrors.get(serial)
                if proc is None or proc.poll() is not None:
                    self._log(f"Watchdog relaunching mirror for {serial}…")
                    self._launch_scrcpy(serial)

    def _refresh_devices_async(self) -> None:
        threading.Thread(target=self._refresh_devices, kwargs={"fetch_stats": True}, daemon=True).start()

    def _refresh_devices(self, fetch_stats: bool = True) -> None:
        rc, out = self._run_adb(["devices"], timeout=8)
        if rc != 0:
            return
        devices: dict[str, dict[str, str]] = {}
        cache_devs = self.cache.setdefault("devices", {})
        changed = False
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            prev = self.known_devices.get(serial, {})
            model = prev.get("model") or self._lookup_cached_model(serial)
            battery = prev.get("battery", "—")
            temp = prev.get("temp", "—")
            ram = prev.get("ram", "—")
            cpu = prev.get("cpu", "—")
            ip = prev.get("ip", "")
            if state == "device":
                if not model:
                    model = self._get_device_model(serial)
                if fetch_stats or not ip:
                    ip = self._get_device_ip(serial) or ip
                if fetch_stats or battery == "—":
                    battery, temp, ram, cpu = self._get_device_telemetry(serial)
                entry = cache_devs.get(serial, {})
                if entry.get("model") != model or entry.get("ip") != ip:
                    cache_devs[serial] = {"model": model, "ip": ip, "last_seen": int(time.time())}
                    changed = True
            devices[serial] = {
                "serial": serial,
                "state": state,
                "model": model or "Android Phone",
                "battery": battery,
                "temp": temp,
                "ram": ram,
                "cpu": cpu,
                "ip": ip or "—",
            }

        if changed:
            self._save_cache()

        # Dedupe duplicate adb transports for the same phone (prefer _adb-tls-connect._tcp over raw IP:port)
        deduped: dict[str, dict[str, str]] = {}
        by_ip: dict[str, str] = {}
        for serial, info in sorted(devices.items(), key=lambda kv: (0 if "_adb-tls-connect" in kv[0] else 1, kv[0])):
            ip = info.get("ip", "—")
            if ip != "—" and ip in by_ip:
                existing_s = by_ip[ip]
                if deduped[existing_s]["model"] == "Android Phone" and info["model"] != "Android Phone":
                    deduped[existing_s]["model"] = info["model"]
                continue
            deduped[serial] = info
            if ip != "—":
                by_ip[ip] = serial
        devices = deduped

        # Also include saved/cached devices as "offline" (just like Android_Dex) so paired phones always appear
        seen_models = {info["model"] for info in devices.values() if info["model"] != "Android Phone"}
        for s_serial, s_info in cache_devs.items():
            if s_serial in devices:
                continue
            s_model = s_info.get("model") or self._lookup_cached_model(s_serial) or "Android Phone"
            s_ip = s_info.get("ip") or "—"
            if s_model == "Android Phone" and s_ip in {d.get("ip") for d in devices.values()}:
                continue
            if s_model in seen_models:
                continue
            seen_models.add(s_model)
            devices[s_serial] = {
                "serial": s_serial,
                "state": "offline",
                "model": s_model,
                "battery": "—",
                "temp": "—",
                "ram": "—",
                "cpu": "—",
                "ip": s_ip,
            }

        newly = [s for s, i in devices.items() if i["state"] == "device" and self.known_devices.get(s, {}).get("state") != "device"]
        self.known_devices = devices
        self._emit("devices", devices)

        for serial in newly:
            model = devices[serial]["model"]
            self._log(f"Connected: {model} ({serial})")
            self._set_status(f"● {model}", SUCCESS, "#063727")
            # Wire reverse port for companion app live bridge (like Android_Dex)
            threading.Thread(target=lambda s=serial: self._run_adb(["-s", s, "reverse", f"tcp:{BRIDGE_PORT}", f"tcp:{BRIDGE_PORT}"], timeout=6), daemon=True).start()
            if self.auto_companion_var.get() and self.companion_apk_path:
                threading.Thread(target=self._ensure_companion_installed, args=(serial,), daemon=True).start()
            if self.auto_mirror_var.get():
                with self.lock:
                    go = serial not in self.auto_mirrored and (time.time() - self.last_pair_time) < 45
                    if go:
                        self.auto_mirrored.add(serial)
                if go:
                    self._launch_scrcpy(serial)

    def _get_device_model(self, serial: str) -> str:
        _, brand = self._run_adb(["-s", serial, "shell", "getprop", "ro.product.manufacturer"], timeout=5)
        _, model = self._run_adb(["-s", serial, "shell", "getprop", "ro.product.model"], timeout=5)
        brand, model = brand.strip(), model.strip()
        if brand and model and not model.lower().startswith(brand.lower()):
            return f"{brand.capitalize()} {model}"
        return model or brand or "Android Phone"

    def _get_device_telemetry(self, serial: str) -> tuple[str, str, str, str]:
        """Fetch Battery %, Temp (°C), Free RAM (GB), and live CPU % in one ADB shell call."""
        cmd = (
            'dumpsys battery | grep -E "level:|temperature:|powered:"; '
            'echo "---MEM---"; '
            'grep -E "MemTotal|MemAvailable" /proc/meminfo; '
            'echo "---CPU---"; '
            'head -n 1 /proc/stat'
        )
        rc, out = self._run_adb(["-s", serial, "shell", cmd], timeout=6)
        if rc != 0 or not out:
            return "—", "—", "—", "—"

        bat_s, temp_s, ram_s, cpu_s = "—", "—", "—", "—"
        m_lvl = re.search(r"level:\s*(\d+)", out)
        ac = re.search(r"(AC|USB|Wireless)\s+powered:\s*true", out)
        if m_lvl:
            bat_s = f"{m_lvl.group(1)}%{'⚡' if ac else ''}"

        m_tmp = re.search(r"temperature:\s*(\d+)", out)
        if m_tmp:
            temp_c = int(m_tmp.group(1)) / 10.0
            temp_s = f"{temp_c:.1f}°C"
            if temp_c >= 42.0 and serial not in self.overheat_warned:
                self.overheat_warned.add(serial)
                self._log(f"WARN: {serial} battery temp high ({temp_s})!")
            elif temp_c < 40.0:
                self.overheat_warned.discard(serial)

        m_avail = re.search(r"MemAvailable:\s*(\d+)\s*kB", out)
        if m_avail:
            avail_gb = int(m_avail.group(1)) / (1024 * 1024)
            ram_s = f"{avail_gb:.1f}G"

        m_cpu = re.search(r"^cpu\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*(\d*)\s*(\d*)\s*(\d*)", out, re.MULTILINE)
        if m_cpu:
            nums = [int(x) if x else 0 for x in m_cpu.groups()]
            idle = nums[3] + nums[4]
            total = sum(nums)
            prev = self.prev_cpu_sample.get(serial)
            self.prev_cpu_sample[serial] = (idle, total)
            if prev:
                d_idle = idle - prev[0]
                d_total = total - prev[1]
                if d_total > 0:
                    pct = max(0, min(100, int(round(100.0 * (1.0 - d_idle / d_total)))))
                    cpu_s = f"{pct}%"

        return bat_s, temp_s, ram_s, cpu_s

    def _get_device_ip(self, serial: str) -> str:
        if ":" in serial:
            host = serial.split(":", 1)[0]
            try:
                ipaddress.ip_address(host)
                return host
            except ValueError:
                pass
        rc, out = self._run_adb(["-s", serial, "shell", "ip", "-f", "inet", "addr", "show", "wlan0"], timeout=5)
        if rc == 0:
            m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)", out)
            if m:
                return m.group(1)
        return ""

    def _on_device_select(self, _event=None) -> None:
        serial = self._selected_serial(silent=True)
        if serial:
            self._load_profile_for_serial(serial)

    # ------------------------------------------------------------- Mirror --

    def _selected_serial(self, silent: bool = False) -> str | None:
        sel = self.tree.selection()
        if sel:
            vals = self.tree.item(sel[0], "values")
            if len(vals) >= 2:
                return vals[1]
        ready = [s for s, d in self.known_devices.items() if d["state"] == "device"]
        if len(ready) == 1:
            return ready[0]
        if not silent:
            messagebox.showinfo(APP_NAME, "Connect or select a phone first.")
        return None

    def _build_scrcpy_cmd(self, serial: str, extra: list[str] | None = None, title_suffix: str = "") -> list[str]:
        model = self.known_devices.get(serial, {}).get("model", serial)
        cmd = [
            self.scrcpy_path or "scrcpy.exe",
            "-s", serial,
            "--video-codec", self.codec_var.get(),
            "--video-bit-rate", self.bitrate_var.get(),
            "--max-fps", self.fps_var.get(),
            "--window-title", f"{APP_NAME} — {model}{title_suffix}",
        ]
        audio = self.audio_var.get()
        if audio == "off":
            cmd.append("--no-audio")
        elif audio == "mic":
            cmd.extend(["--audio-codec=opus", "--audio-source=mic"])
        else:
            cmd.append("--audio-codec=opus")
        if self.uhid_input_var.get():
            cmd.extend(["--mouse=uhid", "--keyboard=uhid"])
        if self.stay_awake_var.get():
            cmd.append("--stay-awake")
        if self.screen_off_var.get():
            cmd.append("--turn-screen-off")
        if self.always_on_top_var.get():
            cmd.append("--always-on-top")
        if self.borderless_var.get():
            cmd.append("--window-borderless")
        cmd.append("--print-fps")
        if extra:
            cmd.extend(extra)
        return cmd

    def _mirror_selected(self) -> None:
        s = self._selected_serial()
        if s:
            self._launch_scrcpy(s)

    def _audio_only_selected(self) -> None:
        s = self._selected_serial()
        if not s or not self.scrcpy_path:
            return
        cmd = [self.scrcpy_path, "-s", s, "--no-video", "--audio-codec=opus", "--window-title", f"{APP_NAME} Audio — {s}"]
        subprocess.Popen(cmd, creationflags=CREATE_NO_WINDOW, cwd=str(Path(self.scrcpy_path).parent))
        self._log(f"Audio-only stream started for {s}.")

    def _tile_mirror_all(self) -> None:
        ready = [s for s, d in self.known_devices.items() if d["state"] == "device"]
        if not ready:
            messagebox.showinfo(APP_NAME, "No connected phones found.")
            return
        sel_grid = self.grid_count_var.get()
        limit = 10 if sel_grid == "Auto" else int(sel_grid)
        targets = ready[:limit]
        n = len(targets)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight() - 60

        # Smart 1-row or 2-row grid supporting up to 10 phones simultaneously
        if n <= 4:
            cols, rows = max(1, n), 1
        elif n <= 6:
            cols, rows = 3, 2
        elif n <= 8:
            cols, rows = 4, 2
        else:
            cols, rows = 5, 2

        w = max(240, sw // cols)
        h = max(320, (sh - 20) // rows)
        for i, s in enumerate(targets):
            r, c = divmod(i, cols)
            x = c * w
            y = 10 + r * h
            self._launch_scrcpy(
                s,
                extra=[f"--window-x={x}", f"--window-y={y}", f"--window-width={w}", f"--window-height={h}"],
                title_suffix=f" [{i+1}/{n}]",
            )
        self._log(f"Tiled {n} phone(s) in {cols}×{rows} grid.")

    def _launch_scrcpy(self, serial: str, extra: list[str] | None = None, title_suffix: str = "") -> None:
        if not self.scrcpy_path:
            self._log("ERROR: scrcpy.exe not found.")
            return
        cmd = self._build_scrcpy_cmd(serial, extra=extra, title_suffix=title_suffix)
        try:
            proc = subprocess.Popen(
                cmd,
                creationflags=CREATE_NO_WINDOW,
                cwd=str(Path(self.scrcpy_path).parent),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="ignore",
            )
            if not extra:
                self.active_mirrors[serial] = proc
                if self.watchdog_var.get():
                    self.watchdog_targets.add(serial)
            self._log(f"Mirroring launched: {serial}{title_suffix}")
            threading.Thread(target=self._watch_scrcpy_output, args=(proc, serial), daemon=True).start()
        except Exception as exc:
            self._log(f"scrcpy error: {exc}")

    def _watch_scrcpy_output(self, proc: subprocess.Popen, serial: str) -> None:
        if not proc.stdout:
            return
        for line in proc.stdout:
            s = line.strip()
            if not s:
                continue
            m_fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", s, re.IGNORECASE)
            if m_fps:
                fps_val = f"{float(m_fps.group(1)):.0f}"
                self._emit("fps", fps_val)
            elif any(k in s.upper() for k in ("ERROR", "WARN", "EXCEPTION", "DENIED", "FAILED")):
                self._log(f"[scrcpy:{serial[:10]}] {s[:180]}")

    # --------------------------------------------------------------- Apps --

    def _load_apps_async(self) -> None:
        s = self._selected_serial()
        if s:
            threading.Thread(target=self._load_apps, args=(s,), daemon=True).start()

    def _load_apps(self, serial: str) -> None:
        rc, out = self._run_adb(["-s", serial, "shell", "pm", "list", "packages", "-3"], timeout=15)
        if rc != 0:
            self._log(f"App load failed: {out.strip()}")
            return
        self.installed_apps = sorted(l.replace("package:", "").strip() for l in out.splitlines() if l.strip().startswith("package:"))
        self._emit("apps", self.installed_apps)
        self._log(f"Loaded {len(self.installed_apps)} apps.")

    def _filter_apps(self) -> None:
        q = self.app_search_var.get().strip().lower()
        for w in self.app_grid_frame.winfo_children():
            w.destroy()
        self.app_tile_buttons.clear()

        matches = []
        for pkg in self.installed_apps:
            lbl = self.app_labels.get(pkg) or pkg.split(".")[-1].replace("_", " ").title()
            if not q or q in lbl.lower() or q in pkg.lower():
                matches.append((pkg, lbl))

        if not matches:
            ctk.CTkLabel(
                self.app_grid_frame,
                text="No apps found. Connect a phone and click 'Load Phone Apps'.",
                text_color=MUTED,
                font=ctk.CTkFont("Segoe UI", 12),
            ).grid(row=0, column=0, padx=20, pady=40)
            return

        cols = 4
        for c in range(cols):
            self.app_grid_frame.grid_columnconfigure(c, weight=1, uniform="dexgrid")

        palette = ["#0e7490", "#0369a1", "#1d4ed8", "#4338ca", "#0f766e", "#047857", "#b45309", "#be123c"]
        for idx, (pkg, lbl) in enumerate(matches[:120]):
            r, c = divmod(idx, cols)
            badge = lbl[:2].upper()
            tile_col = palette[sum(ord(ch) for ch in pkg) % len(palette)]
            short_lbl = (lbl[:18] + "…") if len(lbl) > 19 else lbl
            is_sel = (pkg == self.selected_app_pkg)

            tile = ctk.CTkButton(
                self.app_grid_frame,
                text=f"{badge}\n{short_lbl}",
                height=78,
                corner_radius=14,
                fg_color=ACCENT_DARK if is_sel else CARD,
                hover_color=CARD_ALT,
                border_width=2 if is_sel else 1,
                border_color=ACCENT_BRIGHT if is_sel else BORDER,
                text_color=FG,
                font=ctk.CTkFont("Segoe UI", 12, "bold"),
                command=lambda p=pkg: self._on_app_tile_click(p),
            )
            tile.grid(row=r, column=c, sticky="ew", padx=6, pady=6)
            tile.bind("<Double-Button-1>", lambda _e, p=pkg: (self._on_app_tile_click(p), self._launch_selected_app(virtual=True)))
            self.app_tile_buttons[pkg] = tile

    def _on_app_tile_click(self, pkg: str) -> None:
        self.selected_app_pkg = pkg
        for p, btn in self.app_tile_buttons.items():
            if p == pkg:
                btn.configure(fg_color=ACCENT_DARK, border_width=2, border_color=ACCENT_BRIGHT)
            else:
                btn.configure(fg_color=CARD, border_width=1, border_color=BORDER)

    def _selected_app_pkg(self) -> str | None:
        return self.selected_app_pkg

    def _launch_selected_app(self, virtual: bool = True, embed: bool = False) -> None:
        s = self._selected_serial()
        pkg = self._selected_app_pkg()
        if not s or not pkg:
            return
        if virtual:
            res = DISPLAY_PRESETS[self.vd_preset_var.get()]
            extra = [f"--new-display={res}", f"--start-app={pkg}", "--audio-source=playback", "--audio-dup"]
            suffix = f" [{self.app_labels.get(pkg, pkg)}]"
            if embed:
                self._show_page("mirror")
                self._embed_mirror_launch(s, extra=extra, title_suffix=suffix)
            else:
                self._launch_scrcpy(s, extra=extra, title_suffix=suffix)
        else:
            threading.Thread(target=lambda: self._run_adb(["-s", s, "shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"], timeout=8), daemon=True).start()
            self._log(f"Opened {pkg} on phone.")

    # ---------------------------------------------------- Embedded Mirror --

    def _embed_mirror_selected(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        self._embed_mirror_launch(s)

    def _embed_mirror_launch(self, serial: str, extra: list[str] | None = None, title_suffix: str = "") -> None:
        if os.name != "nt" or not self.scrcpy_path:
            self._launch_scrcpy(serial, extra=extra, title_suffix=title_suffix)
            return
        self._stop_embedded_mirror()
        unique_title = f"MEXXZ_EMBED_{random_token(6)}"
        cmd = self._build_scrcpy_cmd(serial, extra=extra, title_suffix=title_suffix)
        # Replace window-title so FindWindowW locates the exact SDL3 D3D11VA HWND cleanly
        for i, arg in enumerate(cmd):
            if arg == "--window-title" and i + 1 < len(cmd):
                cmd[i + 1] = unique_title
                break
        if "--window-borderless" not in cmd:
            cmd.append("--window-borderless")
        try:
            proc = subprocess.Popen(
                cmd,
                creationflags=CREATE_NO_WINDOW,
                cwd=str(Path(self.scrcpy_path).parent),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="ignore",
            )
            self.embedded_proc = proc
            self.mirror_info_lbl.configure(text=f"Embedding {serial}{title_suffix}…")
            threading.Thread(target=self._watch_scrcpy_output, args=(proc, serial), daemon=True).start()
            threading.Thread(target=self._dock_hwnd_worker, args=(unique_title, proc, f"{serial}{title_suffix}"), daemon=True).start()
        except Exception as exc:
            self._log(f"Embedded mirror error: {exc}")

    def _win32_user32(self):
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u32.FindWindowW.restype = wintypes.HWND
        u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
        u32.SetParent.restype = wintypes.HWND
        u32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
        u32.MoveWindow.restype = wintypes.BOOL
        return u32

    def _dock_hwnd_worker(self, title: str, proc: subprocess.Popen, label: str) -> None:
        try:
            u32 = self._win32_user32()
        except Exception as exc:
            self._log(f"Win32 init error: {exc}")
            return
        hwnd = None
        for _ in range(80):  # up to ~8s
            if proc.poll() is not None or self.stop_event.is_set():
                return
            hwnd = u32.FindWindowW(None, title)
            if hwnd:
                break
            time.sleep(0.1)
        if not hwnd:
            self._log("Could not dock scrcpy window (left floating).")
            return

        def attach():
            try:
                if not self.mirror_host.winfo_exists():
                    return
                self.mirror_host.update_idletasks()
                self.mirror_placeholder.place_forget()
                parent_hwnd = int(self.mirror_host.winfo_id())
                GWL_STYLE = -16
                WS_CHILD = 0x40000000
                WS_CAPTION = 0x00C00000
                WS_THICKFRAME = 0x00040000
                WS_POPUP = 0x80000000
                style = u32.GetWindowLongPtrW(hwnd, GWL_STYLE)
                style = (style & ~WS_CAPTION & ~WS_THICKFRAME & ~WS_POPUP) | WS_CHILD
                u32.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
                u32.SetParent(hwnd, parent_hwnd)
                self.embedded_hwnd = int(hwnd)
                self._resize_embedded_mirror()
                self.mirror_info_lbl.configure(text=f"Docked: {label} (D3D11VA)")
                self._log(f"Embedded D3D11VA mirror active: {label}")
            except Exception as exc:
                self._log(f"Dock failed (left floating): {exc}")
                self.mirror_placeholder.place(relx=0.5, rely=0.5, anchor="center")

        self.after(0, attach)

    def _resize_embedded_mirror(self, _event=None) -> None:
        if os.name != "nt" or not self.embedded_hwnd:
            return
        try:
            u32 = self._win32_user32()
            w = max(200, int(self.mirror_host.winfo_width()))
            h = max(200, int(self.mirror_host.winfo_height()))
            u32.MoveWindow(self.embedded_hwnd, 0, 0, w, h, True)
        except Exception:
            pass

    def _popout_embedded_mirror(self) -> None:
        if os.name != "nt" or not self.embedded_hwnd:
            return
        try:
            u32 = self._win32_user32()
            GWL_STYLE = -16
            WS_CHILD = 0x40000000
            WS_OVERLAPPEDWINDOW = 0x00CF0000
            style = (u32.GetWindowLongPtrW(self.embedded_hwnd, GWL_STYLE) & ~WS_CHILD) | WS_OVERLAPPEDWINDOW
            u32.SetParent(self.embedded_hwnd, None)
            u32.SetWindowLongPtrW(self.embedded_hwnd, GWL_STYLE, style)
            u32.MoveWindow(self.embedded_hwnd, 120, 80, 420, 860, True)
            self.embedded_hwnd = 0
            self.embedded_proc = None
            self.mirror_placeholder.place(relx=0.5, rely=0.5, anchor="center")
            self.mirror_info_lbl.configure(text="Popped out to standalone window.")
        except Exception as exc:
            self._log(f"Pop out error: {exc}")

    def _stop_embedded_mirror(self) -> None:
        if self.embedded_proc and self.embedded_proc.poll() is None:
            try:
                self.embedded_proc.terminate()
            except Exception:
                pass
        self.embedded_proc = None
        self.embedded_hwnd = 0
        if hasattr(self, "mirror_placeholder"):
            self.mirror_placeholder.place(relx=0.5, rely=0.5, anchor="center")
        if hasattr(self, "mirror_info_lbl"):
            self.mirror_info_lbl.configure(text="Zero-copy D3D11VA (scrcpy SDL3) docked inside app.")

    def _create_desktop_shortcut(self) -> None:
        s = self._selected_serial()
        pkg = self._selected_app_pkg()
        if not s or not pkg or not self.scrcpy_path:
            return
        res = DISPLAY_PRESETS[self.vd_preset_var.get()]
        short_name = pkg.split(".")[-1].capitalize()
        desktop = Path.home() / "Desktop" / f"{short_name} (mexxz bugger).lnk"
        args = f'-s {s} --new-display={res} --start-app={pkg} --audio-codec=opus --stay-awake'
        ps = (
            f'$ws = New-Object -ComObject WScript.Shell; '
            f'$sc = $ws.CreateShortcut("{desktop}"); '
            f'$sc.TargetPath = "{self.scrcpy_path}"; '
            f'$sc.Arguments = "{args}"; '
            f'$sc.WorkingDirectory = "{Path(self.scrcpy_path).parent}"; '
            f'$sc.Save()'
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=CREATE_NO_WINDOW)
        self._log(f"Shortcut created: {desktop}")

    # -------------------------------------------------------------- Files --

    def _dir_up(self) -> None:
        parent = posixpath.dirname(self.current_remote_dir.rstrip("/")) or "/"
        self._list_remote_dir_async(parent)

    def _list_remote_dir_async(self, path: str) -> None:
        s = self._selected_serial(silent=True)
        if not s:
            return
        threading.Thread(target=self._list_remote_dir, args=(s, path), daemon=True).start()

    def _list_remote_dir(self, serial: str, path: str) -> None:
        rc, out = self._run_adb(["-s", serial, "shell", f'ls -lhA "{path}"'], timeout=12)
        if rc != 0:
            self._log(f"Cannot list {path}: {out.strip()}")
            return
        entries: list[tuple[bool, str, str, str, str]] = []
        for line in out.splitlines():
            line = line.strip()
            if not line or line.startswith("total "):
                continue
            parts = line.split(None, 7)
            if len(parts) < 7:
                continue
            perms = parts[0]
            is_dir = perms.startswith("d")
            size = "—" if is_dir else parts[4]
            modified = f"{parts[5]} {parts[6]}" if len(parts) >= 8 else parts[5]
            name = parts[7] if len(parts) >= 8 else parts[-1]
            if name in (".", ".."):
                continue
            entries.append((is_dir, name, "Folder" if is_dir else "File", size, modified))
        entries.sort(key=lambda e: (not e[0], e[1].lower()))
        self.current_remote_dir = path
        self.file_entries = entries
        self._emit("files", (path, entries))

    def _apply_file_filter(self) -> None:
        q = self.file_filter_var.get().strip().lower()
        for i in self.file_tree.get_children():
            self.file_tree.delete(i)
        for _is_dir, name, ftype, size, modified in self.file_entries:
            if not q or q in name.lower():
                self.file_tree.insert("", "end", values=(name, ftype, size, modified))

    def _on_file_double_click(self, _event=None) -> None:
        sel = self.file_tree.selection()
        if not sel:
            return
        vals = self.file_tree.item(sel[0], "values")
        name, ftype = vals[0], vals[1]
        if ftype == "Folder":
            nxt = posixpath.join(self.current_remote_dir, name)
            self._list_remote_dir_async(nxt)
        else:
            self._preview_selected_file()

    def _preview_selected_file(self) -> None:
        s = self._selected_serial()
        sel = self.file_tree.selection()
        if not s or not sel:
            return
        vals = self.file_tree.item(sel[0], "values")
        name, ftype = vals[0], vals[1]
        if ftype == "Folder":
            self._list_remote_dir_async(posixpath.join(self.current_remote_dir, name))
            return
        remote = posixpath.join(self.current_remote_dir, name)
        tmp_dir = Path(os.environ.get("TEMP", str(Path.home()))) / "mexxz_preview"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        local = tmp_dir / name
        def work():
            rc, out = self._run_adb(["-s", s, "pull", remote, str(local)], timeout=60)
            if rc == 0 and local.is_file():
                os.startfile(str(local))
                self._log(f"Opened preview: {name}")
            else:
                self._log(f"Preview failed: {out.strip()}")
        threading.Thread(target=work, daemon=True).start()

    def _mkdir_dialog(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        dlg = ctk.CTkInputDialog(text="New folder name:", title="Create Folder")
        name = dlg.get_input()
        if not name or not name.strip():
            return
        target = posixpath.join(self.current_remote_dir, name.strip())
        def work():
            rc, out = self._run_adb(["-s", s, "shell", f'mkdir -p "{target}"'], timeout=8)
            self._log(out.strip() or f"Created folder: {name.strip()} (exit {rc})")
            self._list_remote_dir(s, self.current_remote_dir)
        threading.Thread(target=work, daemon=True).start()

    def _rename_selected_file(self) -> None:
        s = self._selected_serial()
        sel = self.file_tree.selection()
        if not s or not sel:
            return
        old_name = self.file_tree.item(sel[0], "values")[0]
        dlg = ctk.CTkInputDialog(text=f"Rename '{old_name}' to:", title="Rename")
        new_name = dlg.get_input()
        if not new_name or not new_name.strip() or new_name.strip() == old_name:
            return
        src = posixpath.join(self.current_remote_dir, old_name)
        dst = posixpath.join(self.current_remote_dir, new_name.strip())
        def work():
            rc, out = self._run_adb(["-s", s, "shell", f'mv "{src}" "{dst}"'], timeout=8)
            self._log(out.strip() or f"Renamed to {new_name.strip()} (exit {rc})")
            self._list_remote_dir(s, self.current_remote_dir)
        threading.Thread(target=work, daemon=True).start()

    def _upload_file_to_current_dir(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        paths = filedialog.askopenfilenames(title="Upload file(s)")
        if not paths:
            return
        dest = self.current_remote_dir.rstrip("/") + "/"
        def work():
            for p in paths:
                rc, out = self._run_adb(["-s", s, "push", p, dest], timeout=120)
                self._log(out.strip() or f"Uploaded {Path(p).name} (exit {rc})")
            self._list_remote_dir(s, self.current_remote_dir)
        threading.Thread(target=work, daemon=True).start()

    def _download_selected_file(self) -> None:
        s = self._selected_serial()
        sel = self.file_tree.selection()
        if not s or not sel:
            return
        name = self.file_tree.item(sel[0], "values")[0]
        remote = posixpath.join(self.current_remote_dir, name)
        target_dir = filedialog.askdirectory(title="Save to PC folder")
        if not target_dir:
            return
        def work():
            rc, out = self._run_adb(["-s", s, "pull", remote, target_dir], timeout=120)
            self._log(out.strip() or f"Downloaded {name} (exit {rc})")
        threading.Thread(target=work, daemon=True).start()

    def _delete_selected_file(self) -> None:
        s = self._selected_serial()
        sel = self.file_tree.selection()
        if not s or not sel:
            return
        vals = self.file_tree.item(sel[0], "values")
        name, ftype = vals[0], vals[1]
        if not messagebox.askyesno(APP_NAME, f"Delete {ftype} '{name}' from phone?"):
            return
        remote = posixpath.join(self.current_remote_dir, name)
        def work():
            rc, out = self._run_adb(["-s", s, "shell", f'rm -rf "{remote}"'], timeout=15)
            self._log(out.strip() or f"Deleted {name} (exit {rc})")
            self._list_remote_dir(s, self.current_remote_dir)
        threading.Thread(target=work, daemon=True).start()

    def _install_apk_dialog(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        path = filedialog.askopenfilename(title="Select APK", filetypes=[("Android APK", "*.apk")])
        if not path:
            return
        def work():
            self._log(f"Installing {Path(path).name}…")
            rc, out = self._run_adb(["-s", s, "install", "-r", path], timeout=180)
            self._log(out.strip() or f"Install exit {rc}")
        threading.Thread(target=work, daemon=True).start()

    # ----------------------------------------------------------- Controls --

    def _target_serials(self, silent: bool = False) -> list[str]:
        if self.broadcast_all_var.get():
            ready = [s for s, d in self.known_devices.items() if d["state"] == "device"]
            if ready:
                return ready
        s = self._selected_serial(silent=silent)
        return [s] if s else []

    def _send_key(self, code: int) -> None:
        targets = self._target_serials(silent=True)
        for s in targets:
            threading.Thread(target=lambda ser=s: self._run_adb(["-s", ser, "shell", "input", "keyevent", str(code)], timeout=5), daemon=True).start()

    def _type_clipboard_on_phone(self) -> None:
        targets = self._target_serials()
        if not targets:
            return
        try:
            text = self.clipboard_get()
        except Exception:
            self._log("Clipboard empty.")
            return
        esc = text.replace("\\", "\\\\").replace(" ", "%s").replace('"', '\\"').replace("'", "\\'")
        for s in targets:
            threading.Thread(target=lambda ser=s: self._run_adb(["-s", ser, "shell", "input", "text", esc], timeout=8), daemon=True).start()
        self._log(f"Sent {len(text)} chars to {len(targets)} phone(s).")

    def _take_screenshot_async(self) -> None:
        s = self._selected_serial()
        if s:
            threading.Thread(target=self._take_screenshot, args=(s,), daemon=True).start()

    def _take_screenshot(self, serial: str) -> None:
        if not self.adb_path:
            return
        out_dir = Path.home() / "Pictures" / "mexxz_bugger"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"shot_{time.strftime('%Y%m%d_%H%M%S')}.png"
        proc = subprocess.run([self.adb_path, "-s", serial, "exec-out", "screencap", "-p"], capture_output=True, timeout=12, creationflags=CREATE_NO_WINDOW)
        if proc.returncode == 0 and proc.stdout:
            out_file.write_bytes(proc.stdout)
            self._log(f"Screenshot: {out_file}")
            os.startfile(str(out_file))

    def _record_screen(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        out_dir = Path.home() / "Videos" / "mexxz_bugger"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"rec_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
        self._launch_scrcpy(s, extra=[f"--record={out_file}"], title_suffix=" [REC]")

    def _launch_camera(self) -> None:
        s = self._selected_serial()
        if not s or not self.scrcpy_path:
            return
        facing = self.camera_facing_var.get()
        size = self.camera_size_var.get()
        cmd = [
            self.scrcpy_path,
            "-s", s,
            "--video-source=camera",
            f"--camera-facing={facing}",
            f"--camera-size={size}",
            "--camera-fps=30",
            "--no-audio",
            "--window-title", f"{APP_NAME} Camera ({facing} {size})",
        ]
        try:
            proc = subprocess.Popen(
                cmd,
                creationflags=CREATE_NO_WINDOW,
                cwd=str(Path(self.scrcpy_path).parent),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="ignore",
            )
            self._log(f"Camera ({facing} {size}) launched for {s}.")
            threading.Thread(target=self._watch_scrcpy_output, args=(proc, s), daemon=True).start()
        except Exception as exc:
            self._log(f"Camera launch error: {exc}")

    def _launch_android_dex(self) -> None:
        if self.dex_exe_path:
            subprocess.Popen([self.dex_exe_path], cwd=str(Path(self.dex_exe_path).parent))

    def _install_companion_selected(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        if not self.companion_apk_path:
            messagebox.showwarning(APP_NAME, "Companion APK not found.")
            return
        threading.Thread(target=self._install_companion, args=(s, True), daemon=True).start()

    def _ensure_companion_installed(self, serial: str) -> None:
        rc, out = self._run_adb(["-s", serial, "shell", "pm", "path", "com.mexxz.bugger"], timeout=8)
        if rc == 0 and "package:" in out:
            self._run_adb(["-s", serial, "shell", "cmd", "notification", "allow_listener", "com.mexxz.bugger/.DexNotificationService"], timeout=8)
            return
        self._install_companion(serial, launch=False)

    def _install_companion(self, serial: str, launch: bool = True) -> None:
        if not self.companion_apk_path:
            return
        self._log(f"Installing mexxz bugger companion APK on {serial}…")
        rc, out = self._run_adb(["-s", serial, "install", "-r", self.companion_apk_path], timeout=180)
        if rc == 0 and "success" in out.lower():
            self._log(f"Companion app installed on {serial}!")
            # Auto-grant NotificationListener (same approach as Android_Dex PermissionGranter)
            self._run_adb(["-s", serial, "shell", "cmd", "notification", "allow_listener", "com.mexxz.bugger/.DexNotificationService"], timeout=8)
            self._run_adb(["-s", serial, "reverse", f"tcp:{BRIDGE_PORT}", f"tcp:{BRIDGE_PORT}"], timeout=6)
            if launch:
                self._run_adb(["-s", serial, "shell", "am", "start", "-n", "com.mexxz.bugger/.MainActivity"], timeout=10)
        else:
            self._log(f"Companion install failed ({serial}): {out.strip() or f'exit {rc}'}")

    def _force_stop_selected_app(self) -> None:
        s = self._selected_serial()
        pkg = self._selected_app_pkg()
        if not s or not pkg:
            return
        threading.Thread(target=lambda: (self._run_adb(["-s", s, "shell", "am", "force-stop", pkg], timeout=8), self._log(f"Force-stopped {pkg}.")), daemon=True).start()

    def _run_quick_adb_shell(self, cmd: str) -> None:
        targets = self._target_serials()
        if not targets:
            return
        for s in targets:
            threading.Thread(target=lambda ser=s: self._run_adb(["-s", ser, "shell", cmd], timeout=8), daemon=True).start()
        self._log(f"Ran on {len(targets)} phone(s): {cmd}")

    def _set_volume(self, stream_id: int, level: int) -> None:
        targets = self._target_serials(silent=True)
        for s in targets:
            threading.Thread(
                target=lambda ser=s: self._run_adb(["-s", ser, "shell", "cmd", "media_session", "volume", "--stream", str(stream_id), "--set", str(level)], timeout=5),
                daemon=True,
            ).start()

    def _list_clone_users_async(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        def work():
            rc, out = self._run_adb(["-s", s, "shell", "pm", "list", "users"], timeout=8)
            ids = re.findall(r"UserInfo\{(\d+):", out or "") or ["0"]
            self._emit("clone_users", ids)
            self._log(f"[Dual Space] Users: {', '.join(ids)} (exit {rc})")
        threading.Thread(target=work, daemon=True).start()

    def _create_clone_user_async(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        def work():
            self._log("[Dual Space] Creating clone user profile…")
            rc, out = self._run_adb(["-s", s, "shell", "pm", "create-user", "--profileOf", "0", "--managed", "mexxz_clone"], timeout=25)
            m = re.search(r"id\s+(\d+)", out or "")
            if m:
                uid = m.group(1)
                self._run_adb(["-s", s, "shell", "am", "start-user", uid], timeout=12)
                self._log(f"[Dual Space] Created & started clone user {uid}!")
            else:
                self._log(f"[Dual Space] Create failed: {out.strip() or f'exit {rc}'}")
            self._list_clone_users_async()
        threading.Thread(target=work, daemon=True).start()

    def _install_app_in_clone_async(self) -> None:
        s = self._selected_serial()
        pkg = self._selected_app_pkg()
        uid = self.clone_user_var.get()
        if not s or not pkg:
            return
        if uid == "0":
            messagebox.showinfo(APP_NAME, "Select a non-0 clone user ID (or click Create Clone first).")
            return
        def work():
            rc, out = self._run_adb(["-s", s, "shell", "cmd", "package", "install-existing", "--user", uid, pkg], timeout=20)
            self._log(f"[Dual Space] Install {pkg} in user {uid}: {out.strip() or f'exit {rc}'}")
        threading.Thread(target=work, daemon=True).start()

    def _launch_app_in_clone_async(self) -> None:
        s = self._selected_serial()
        pkg = self._selected_app_pkg()
        uid = self.clone_user_var.get()
        if not s or not pkg:
            return
        def work():
            rc, out = self._run_adb(["-s", s, "shell", "monkey", "--user", uid, "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"], timeout=10)
            self._log(f"[Dual Space] Launched {pkg} in user {uid} (exit {rc})")
        threading.Thread(target=work, daemon=True).start()

    def _remove_clone_user_async(self) -> None:
        s = self._selected_serial()
        uid = self.clone_user_var.get()
        if not s:
            return
        if uid == "0":
            messagebox.showwarning(APP_NAME, "Cannot remove primary user 0.")
            return
        if not messagebox.askyesno(APP_NAME, f"Remove clone profile user {uid}?"):
            return
        def work():
            rc, out = self._run_adb(["-s", s, "shell", "pm", "remove-user", uid], timeout=20)
            self._log(f"[Dual Space] Remove user {uid}: {out.strip() or f'exit {rc}'}")
            self._list_clone_users_async()
        threading.Thread(target=work, daemon=True).start()

    def _clear_notifications(self) -> None:
        self.notifications.clear()
        for i in self.notif_tree.get_children():
            self.notif_tree.delete(i)

    def _poll_pc_clipboard_to_phone(self) -> None:
        if self.clip_sync_var.get() and self.bridge_clients:
            try:
                cur = self.clipboard_get()
            except Exception:
                cur = ""
            if cur and cur != self.last_pc_clipboard and len(cur) < 16000:
                self.last_pc_clipboard = cur
                payload = (json.dumps({"type": "clipboard_set", "text": cur}) + "\n").encode("utf-8")
                with self.lock:
                    for c in list(self.bridge_clients):
                        try:
                            c.sendall(payload)
                        except Exception:
                            pass
                self._log(f"[Clipboard] Pushed {len(cur)} chars PC → Phone.")

    def _disconnect_selected(self) -> None:
        s = self._selected_serial()
        if not s:
            return
        def work():
            rc, out = self._run_adb(["disconnect", s], timeout=8)
            self.watchdog_targets.discard(s)
            self.auto_mirrored.discard(s)
            self._log(out.strip() or f"Disconnected {s} (exit {rc})")
            self._refresh_devices()
        threading.Thread(target=work, daemon=True).start()

    # -------------------------------------------------------------- Shell --

    def _submit_shell_entry(self) -> None:
        cmd = self.shell_entry.get().strip()
        if cmd:
            self._run_shell_cmd_async(cmd)

    def _run_shell_cmd_async(self, cmd: str) -> None:
        s = self._selected_serial()
        if not s:
            return
        def work():
            rc, out = self._run_adb(["-s", s, "shell", cmd], timeout=20)
            self._emit("shell", f"$ {cmd}\n{out.strip() or f'(exit {rc})'}\n\n")
        threading.Thread(target=work, daemon=True).start()

    def _check_update_async(self, manual: bool = False) -> None:
        def parse_ver(tag: str) -> tuple[int, ...]:
            nums = re.findall(r"\d+", tag or "")
            return tuple(int(n) for n in nums) if nums else (0,)

        def work():
            try:
                url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
                req = urllib.request.Request(url, headers={"User-Agent": "mexxz-bugger-updater"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                latest = str(data.get("tag_name", "")).strip()
                if not latest:
                    if manual:
                        self._log("Update check: no release found.")
                    return
                if parse_ver(latest) > parse_ver(APP_VERSION):
                    self._log(f"Update available: {latest} (current {APP_VERSION})")
                    self.after(0, lambda: self._prompt_update(latest, str(data.get("html_url", ""))))
                else:
                    if manual:
                        self._log(f"Up to date ({APP_VERSION}).")
                        self.after(0, lambda: messagebox.showinfo(APP_NAME, f"You are on the latest version ({APP_VERSION})."))
            except Exception as exc:
                if manual:
                    self._log(f"Update check failed: {exc}")
        threading.Thread(target=work, daemon=True).start()

    def _prompt_update(self, latest_tag: str, release_url: str) -> None:
        res = messagebox.askyesno(
            f"{APP_NAME} Update",
            f"New version {latest_tag} is available on GitHub (current: {APP_VERSION}).\n\nOpen the one-line GUI updater now?",
        )
        if res:
            try:
                ps_cmd = f"irm https://raw.githubusercontent.com/{GITHUB_REPO}/main/install.ps1 | iex"
                subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd])
            except Exception:
                if release_url:
                    os.startfile(release_url)

    def _check_firewall_async(self) -> None:
        def work():
            proc = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=all"], capture_output=True, text=True, timeout=12, creationflags=CREATE_NO_WINDOW)
            ok = "adb" in (proc.stdout or "").lower()
            self._log(f"Firewall: {'ADB allow rule found.' if ok else 'No ADB rule found (may block pairing).'}")
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ Helpers --

    def _run_adb(self, args: list[str], timeout: int = 10) -> tuple[int, str]:
        if not self.adb_path:
            return 1, "adb.exe not found"
        try:
            proc = subprocess.run([self.adb_path, *args], capture_output=True, text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
            return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
        except subprocess.TimeoutExpired:
            return 124, "timed out"
        except Exception as exc:
            return 1, str(exc)

    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "log":
                    self.log_last_label.configure(text=str(payload))
                    self.log_box.insert("end", f"{payload}\n")
                    self.log_box.see("end")
                elif kind == "status":
                    text, fg, bg = payload  # type: ignore[misc]
                    self.status_badge.configure(text=text, text_color=fg, fg_color=bg)
                elif kind == "hotspot":
                    self.hotspot_pill.configure(text=str(payload))
                elif kind == "bridge":
                    btext, bcol = payload  # type: ignore[misc]
                    self.bridge_pill.configure(text=btext, text_color=bcol)
                elif kind == "fps":
                    if hasattr(self, "fps_badge"):
                        self.fps_badge.configure(text=f"FPS: {payload}")
                elif kind == "clipboard_set":
                    self.clipboard_clear()
                    self.clipboard_append(str(payload))
                elif kind == "notif":
                    stamp, app_short, title, text = payload  # type: ignore[misc]
                    self.notif_tree.insert("", 0, values=(stamp, app_short, title, text))
                elif kind == "devices":
                    self._update_device_tree(payload)  # type: ignore[arg-type]
                elif kind == "apps":
                    self._filter_apps()
                elif kind == "files":
                    path, _entries = payload  # type: ignore[misc]
                    self.path_var.set(path)
                    self._apply_file_filter()
                elif kind == "clone_users":
                    ids = payload  # type: ignore[assignment]
                    self.clone_user_menu.configure(values=ids)
                    if ids and self.clone_user_var.get() not in ids:
                        self.clone_user_var.set(ids[-1])
                elif kind == "shell":
                    self.shell_out.insert("end", str(payload))
                    self.shell_out.see("end")
        except queue.Empty:
            pass
        if not self.stop_event.is_set():
            self._poll_pc_clipboard_to_phone()
            self.after(150, self._drain_events)

    def _update_device_tree(self, devices: dict[str, dict[str, str]]) -> None:
        sel_serials = {self.tree.item(i, "values")[1] for i in self.tree.selection() if len(self.tree.item(i, "values")) >= 2}
        for i in self.tree.get_children():
            self.tree.delete(i)
        for serial, info in devices.items():
            iid = self.tree.insert(
                "", "end",
                values=(
                    info["model"],
                    serial,
                    info.get("battery", "—"),
                    info.get("temp", "—"),
                    info.get("ram", "—"),
                    info.get("cpu", "—"),
                    info.get("ip", "—"),
                    info["state"],
                ),
            )
            if serial in sel_serials:
                self.tree.selection_add(iid)


def _acquire_single_instance() -> bool:
    """Prevent duplicate mexxz_bugger instances from fighting over bridge port 3899."""
    if os.name != "nt":
        return True
    try:
        import ctypes
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\mexxz_bugger_single_instance_mutex")
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return False
        # Keep handle alive for process lifetime
        globals()["_SINGLE_INSTANCE_MUTEX"] = mutex
        return True
    except Exception:
        return True


def main() -> None:
    if not _acquire_single_instance():
        return
    app = MexxzBuggerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
