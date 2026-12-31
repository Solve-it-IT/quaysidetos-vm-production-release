# Quayside TOS — Downloads & Customer Installer

Official public download channel for **Quayside General Cargo TOS**
(commercial terminal operating system by Solve IT).

This repository contains **only** customer-facing downloads and
installers: the VM installer, desktop client, Device Bridge
(weighbridge/camera/printer), driver guides, and signed update
packages in Releases. **No product source code, no secrets, no
customer data** belong here. (One deliberate exception to decide:
`quayside-desktop-client/` Electron source is currently visible in
this public repo — see its README. Move it to a private repo if that
is not wanted.)

## Which download for which PC?

| PC type | Download | Then |
|---|---|---|
| **Office / Weighbridge / Gate PC** (Windows/macOS/Linux) | **Quayside TOS App** — ONE merged installer from [Releases](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases) (Desktop + Device Bridge built in, **no Python, no second install**) | Installer asks **where to install** (folder / Applications / portable) and PC role; first-run wizard sets server + scale/camera/printer with Test buttons |
| **Headless / no-screen PC** (optional) | Standalone Device Bridge Setup/zip | Only if no app window is wanted; normal PCs use the merged app |
| **Server VM** (Ubuntu/Debian, IT admin) | `install.sh` (this repo) | See VM install below; licence + read-only image pull token from Solve IT |
| **Existing VM update** | Signed `.qsp` package in Releases | Settings → License & Updates in Quayside (1-click) |

Full list with direct links: **[DOWNLOADS.md](DOWNLOADS.md)** ·
machine-readable: **[downloads.json](downloads.json)** (website
download buttons link to GitHub Releases — see
`website-embed.html`).

Device drivers (USB-serial, printer, camera, scale): **[drivers/](drivers/README.md)**
— official vendor links only, we do not redistribute vendor drivers.

## Install on a VM (Ubuntu/Debian)

Download `install.sh` from this repo onto the VM, make it executable,
and run it with sudo. The installer asks for your read-only GHCR pull
token and license details (the token is **not** in this repo —
`GH_TOKEN` is blank in `install.sh` and is typed/pasted at install
time), installs Docker if needed, pulls the Quayside TOS image, and
prints the web URL + first admin password. Optional lightweight local
AI: installer asks (default No).

Requirements: Ubuntu 22.04+/Debian 12+, 2 CPU, 4 GB RAM minimum
(8 GB recommended with local AI), 20 GB disk.

## Quayside App — Desktop + Device Bridge merged (one install)

Windows `Quayside-Setup-*.exe` (assisted NSIS: install folder,
per-user/all-users, role page Office/Weighbridge/Gate-Camera,
firewall rules for scale listen 15131 + bridge API 8787),
macOS `.dmg` arm64+x64 (drag to Applications), Linux `.AppImage`
(portable, run from chosen folder) + `.deb`. Built by GitHub
Actions from `quayside-desktop-client/` — main workflow
Windows + Linux, macOS separate optional workflow (mac runner
queue never blocks a release); bridge core is
Node (`bridge.js`, ported from the Python bridge, same
`127.0.0.1:8787` /health /weight /devices contract) running in
the app main process — **customer PC installs no Python**.

First-run wizard: PC role → server → IND570/other scale, camera,
printer → Test buttons + simulate mode. Closing the window
minimises to tray, bridge keeps running; tray menu Open /
status / Settings / Quit. Auto-start on login optional.
Serial COM scales use the built-in Web Serial picker.

Standalone Device Bridge (`device-bridge/`, Python source +
PyInstaller exe workflow) remains only as an optional headless
download for server/no-screen PCs. Guide: [device-bridge/](device-bridge/README.md).

## Updates

Signed `.qsp` update packages are published in **Releases**.
Customer VMs check automatically and offer 1-click update in
Settings → License & Updates.

## Safety

- Download only from this repo's Releases. Installers may be
  unsigned — Windows SmartScreen can warn; verify the file name and
  SHA-256 in `downloads.json` where given.
- Never put tokens, passwords, `.env` files, database files or
  customer data in this public repo. A Device Bridge `config.json`
  with camera passwords stays on that PC only.

## License

Commercial software. © Solve IT. All rights reserved. Use requires a
valid Quayside TOS license. See [LICENSE](LICENSE).
