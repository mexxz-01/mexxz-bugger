<div align="center">
  <img src="mexxz_bugger_icon.png" alt="mexxz bugger icon" width="112" height="112" />
  <h1>mexxz bugger</h1>
  <p><strong>Wireless Android QR Pairing, DeX Virtual Display Launcher &amp; Live Companion Bridge for Windows</strong></p>

  <p>
    <img src="https://img.shields.io/badge/version-v2.1.0-06b6d4?style=for-the-badge" alt="Version" />
    <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-0f172a?style=for-the-badge&logo=windows" alt="Windows" />
    <img src="https://img.shields.io/badge/android-8.0%20--%2017-10b981?style=for-the-badge&logo=android" alt="Android" />
    <img src="https://img.shields.io/badge/license-MIT-64748b?style=for-the-badge" alt="MIT License" />
  </p>
</div>

---

## ✨ Highlights

- **One-Scan QR Pairing:** Generates standard Android 11+ Wireless Debugging QR codes (`WIFI:T:ADB;S:studio-...;P:...;;`) with **Dual mDNS** discovery (`zeroconf` + `adb mdns services`).
- **Mini Floating QR Widget:** Always-on-top compact QR window for fast guest pairing.
- **Smart Hotspot Auto-Connect:**
  - Scans **Windows Mobile Hotspot clients** (`192.168.137.x` via `arp -a`).
  - Scans **Phone Hotspot gateways** (`ipconfig`) and probes port `5555` + cached TLS ports.
- **DeX Desktop App Grid:** 4-column rounded app launcher with live search, resizable virtual display modes (**Phone / Compact / Tablet / DeX Desktop**), audio playback dup, **Force Stop**, and **Windows Desktop shortcuts (`.lnk`)**.
- **HyperOS / MIUI Ready:** **UHID Mouse & Keyboard mode** (`--mouse=uhid --keyboard=uhid`) enabled by default to bypass `INJECT_EVENTS` restrictions.
- **Silent Companion Bridge (`:3899`):** Shizuku-free Android companion APK (`com.mexxz.bugger`) connects over `adb reverse tcp:3899 tcp:3899` for:
  - Live **Notifications** feed (auto-granted `NotificationListenerService`).
  - **Real app names** synced automatically.
  - **Two-way PC ↔ Phone clipboard sync**.
  - Battery, charging, API level, and Wi-Fi IP telemetry.
- **System Controls & Volume Sliders:** Wi-Fi, Bluetooth, Mobile Data, Airplane Mode, Rotate `0° / 90° / Auto`, Mute, Media / Ring / Alarm sliders, Navigation keys, PNG Screenshot, MP4 Recording, and Back/Front Webcam preview.
- **Built-in File Explorer:** Browse `/sdcard/`, upload, download, delete, and install `.apk` files.
- **Multi-Phone Ready:** Deduplicates duplicate ADB transports automatically, **Tile All** grid mirroring, **Watchdog** auto-relaunch, and **Per-phone saved profiles**.
- **Clean UI & Hidden Dev Tools:** System tray icon (`pystray`); **ADB Shell** and manual **Companion Installer** stay neatly tucked in the tray menu.

---

## 🏗️ Architecture

```
Windows PC (mexxz_bugger.exe)
 ├── CustomTkinter Desktop UI (Dark Obsidian / Cyan)
 ├── Dual mDNS Watcher (zeroconf + adb mdns services)
 ├── Hotspot Scanner (ipconfig gateway + 192.168.137.x ARP)
 ├── scrcpy 4.0 Launcher (UHID input, H.264/H.265, Opus, virtual displays)
 └── Companion Bridge Server (127.0.0.1:3899 via adb reverse)
        ▲
        │  JSON-lines over ADB reverse tunnel
        ▼
Android Phone (mexxz bugger companion v2.0.0 — zero Shizuku)
 ├── CompanionBridge (auto-reconnects, syncs apps/battery/clipboard)
 └── DexNotificationService (streams live notifications to PC)
```

---

## 🚀 One-Line Install / Uninstall (GUI Popup)

Paste this single line into **PowerShell** to open the **mexxz bugger Setup Popup** (Install, Update, or Uninstall + Desktop/Start Menu shortcuts + Windows Apps & Features registration):

```powershell
irm https://raw.githubusercontent.com/mexxz-01/mexxz-bugger/main/install.ps1 | iex
```

### Manual Quick Start

1. Download the latest **`mexxz_bugger.exe`** from [Releases](../../releases) (or run from source).
2. Ensure `adb.exe` and `scrcpy.exe` (scrcpy 4.0+) are available on `PATH`, in `adb-windows/`, or at `Z:\Android_Dex_Windows\Build_copy\adb-windows\`.
3. On your phone: **Settings → Developer options → Wireless debugging → Pair device with QR code**.
4. Scan the QR code shown in **mexxz bugger** — your phone pairs, connects, installs the silent companion bridge, and mirrors automatically.

> **Tip (Xiaomi / Redmi / Poco HyperOS):** Keep **UHID input** checked (default ON), or enable **USB debugging (Security settings)** once in Developer options.

---

## 🛠️ Build from Source

```powershell
pip install -r requirements.txt
pyinstaller --onefile --noconsole --clean `
  --name mexxz_bugger `
  --icon mexxz_bugger.ico `
  --add-data "mexxz_bugger_icon.png;." `
  --add-data "mexxz_bugger_companion.apk;." `
  --collect-all customtkinter `
  --collect-submodules zeroconf `
  --collect-submodules pystray `
  app.py
```

---

## 📄 License

Released under the [MIT License](LICENSE).
