# Quayside TOS — Downloads

**One merged app per platform** — workspace + built-in Device Bridge
(Ethernet scale / IP camera / printer). No Python, no second install.
During install / first run you choose where it installs and what the
PC is for (Office / Weighbridge / Gate-Camera).

Direct links use GitHub's *latest release* pattern:

```
https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases/latest/download/<file>
```

**Important:** `latest/download/` only finds files attached to the
**single release marked Latest**. Keep one combined Latest release
containing every file below (see RELEASE-CHECKLIST.md), or use the
tag URLs in `downloads.json`.

| Download | For | File |
|---|---|---|
| **Quayside App — Windows** | Office / weighbridge / gate PC | [Quayside-Setup-1.0.0.exe](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases/latest/download/Quayside-Setup-1.0.0.exe) — installer asks install folder, per-user/all-users, PC role |
| **Quayside App — macOS Apple Silicon** | Mac | [Quayside-1.0.0-arm64.dmg](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases/latest/download/Quayside-1.0.0-arm64.dmg) — drag to Applications |
| **Quayside App — macOS Intel** | Mac | [Quayside-1.0.0-x64.dmg](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases/latest/download/Quayside-1.0.0-x64.dmg) |
| **Quayside App — Linux** | Linux PC | AppImage (portable, run from chosen folder) / .deb in [Releases](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases) |
| Device Bridge standalone (optional) | Headless / no-screen server PC only | `QuaysideDeviceBridge-Setup-v1.0.0.exe` — normal PCs do NOT need this, bridge is inside the app |
| VM installer | Server VM (Ubuntu/Debian) | [install.sh](https://raw.githubusercontent.com/Solve-it-IT/quaysidetos-vm-production-release/main/install.sh) |
| Signed update package | Existing customer VM | `.qsp` in Releases |
| Driver guides | Any device PC | [drivers/README.md](drivers/README.md) |

First run setup wizard: PC role → server address → scale/camera/
printer → Test buttons (simulate mode tests without a real scale).
Closing the app window keeps the bridge running in the tray;
Quit from the tray menu stops it. Auto-start on login is optional
in the wizard.

macOS note: Mac builds are produced by a separate optional
workflow and added to the same release when ready; Windows/Linux
publish first and are never delayed by the macOS runner queue.

Unsigned installers: Windows SmartScreen *More info → Run anyway*;
macOS Gatekeeper right-click → Open. Verify SHA256SUMS on the release.
Website buttons: copy `website-embed.html`.
