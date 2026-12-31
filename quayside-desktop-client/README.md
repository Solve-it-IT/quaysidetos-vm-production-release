# Quayside TOS App — Desktop + Device Bridge merged (one installer)

**This is now the single customer app for every platform.**
Electron workspace + built-in Node Device Bridge (`bridge.js`:
Ethernet scale IND570/other, IP-camera snapshot/stream, ESC/POS
network printer, RFID) running in the main process on
`127.0.0.1:8787`. No Python on the customer PC, no second install.
Tray: closing the window keeps the bridge running. First-run
wizard (`setup.html`): role Office/Weighbridge/Gate-Camera,
server, devices, Test buttons, simulate mode, auto-start option.

Installers (GitHub Actions matrix, electron-builder):
Windows NSIS assisted (install folder + per-user/all-users +
role page in `build/installer.nsh` + firewall 15131/8787),
macOS DMG/zip arm64+x64, Linux AppImage/deb x64+arm64.
Tests: `npm test` (bridge parser/endpoints, no Electron needed).

---

Desktop wrapper for **Quayside TOS** supporting:
- **Local VM (LAN IP over HTTP)** — automatically unlocks Web Serial, Camera, and `crypto.randomUUID()` without `chrome://flags`
- **Cloud VPS VM (HTTP or HTTPS)** — supports domain or IP with custom port
- **Cloud (Cloudflare)** — connects directly over HTTPS

## Features
- **3-Mode Server Launcher** with saved server profiles and 1-click connection testing
- **Built-in Serial Port Picker** for RS-232/USB weighbridge scales, ESC/POS thermal printers, and serial RFID readers (auto-reconnects after first pairing)
- **Auto-granted Camera & Clipboard permissions** for Gate Pass photos and OCR plate scanning
- **Instant Server Switcher** (`Ctrl+Shift+S` on Windows/Linux, `Cmd+Shift+S` on macOS)

## Quick Start (Test Locally)
```bash
npm install
npm start
```

## Build Installers
> Replace `build/icon.png` with your own 512x512 PNG terminal logo before building.

- **Windows** (`.exe` NSIS installer + Portable `.exe` — run on Windows):
  ```bash
  npm run build:win
  ```
- **macOS** (`.dmg` + `.zip` for Apple Silicon & Intel — run on macOS):
  ```bash
  npm run build:mac
  ```
- **Linux** (`.AppImage` + `.deb` — run on Linux):
  ```bash
  npm run build:linux
  ```

Compiled installers will be placed in the `dist/` folder.

## Public-source note (decision for Solve IT)

This Electron client source is currently **visible in the public
release repo**, so anyone can read/copy it. The Quayside TOS product
source itself is not here. If the desktop source should also be
private, move this folder + its workflow to a private repo and publish
only the built installers to this repo's Releases — customer download
links do not change.
