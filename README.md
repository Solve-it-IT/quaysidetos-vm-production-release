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
| **Office PC** (users, reports) | **Quayside TOS Desktop** installer from [Releases](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases) — or just use the web address in Chrome/Edge | Install, open, enter your Quayside server address (Cloud or VM) |
| **Weighbridge PC** (scale ± camera ± printer) | **Quayside Device Bridge** Setup/zip from Releases (**no Python needed**); Desktop installer optional | Run *QuaysideDeviceBridge-Setup* (or unzip the Windows zip and double-click `QuaysideDeviceBridge.exe`), configure at http://127.0.0.1:8787/ |
| **Gate / camera PC** (IP camera, RFID/barcode, gate printer) | **Device Bridge** Setup/zip (**no Python needed**); Desktop optional | Same as weighbridge; set camera/printer in the bridge GUI. Keyboard-wedge RFID/barcode needs no driver |
| **Server VM** (Ubuntu/Debian, IT admin) | `install.sh` (this repo) | See VM install below; you need your licence + read-only image pull token from Solve IT |
| **Existing VM update** | Signed `.qsp` package in Releases | Settings → License & Updates in Quayside (1-click); signature + SHA-256 verified before applying |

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

## Device Bridge (weighbridge / gate PC)

Guide in **[device-bridge/](device-bridge/README.md)**; customer
download in Releases is **`QuaysideDeviceBridge-Setup-v1.0.0.exe`**
(installer) or **`quayside-device-bridge-windows-v1.0.0.zip`**
(portable `.exe`) — **the customer PC does NOT install Python**;
the `.exe` bundles it. The `.py` files in this repo are developer
source only. IND570 Ethernet scale (Print Client → PC:15131), other
scale protocols, IP-camera snapshot/stream, ESC/POS network
printer, RFID/barcode. Config GUI on localhost; keep the bridge
window open while weighing.

**Desktop vs Device Bridge — two separate installs.** *Quayside TOS
Desktop* (Electron) is the user interface app. *Device Bridge* is a
small background program that talks to local devices (Ethernet
scale, camera, printer) for the browser/Desktop. A weighbridge PC
can install both; the bridge is **required** for an Ethernet scale /
camera, while Desktop is optional if Quayside is used in Chrome/Edge.

## Desktop client

Windows/macOS/Linux installers in **Releases** (tags `client-v*`),
built by GitHub Actions from `quayside-desktop-client/`. The desktop
app unlocks serial scales/printers/RFID, camera and LAN-VM access
that a plain browser tab cannot.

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
