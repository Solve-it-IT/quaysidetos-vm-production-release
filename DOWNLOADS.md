# Quayside TOS — Downloads

Direct links use GitHub's *latest release* pattern:

```
https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases/latest/download/<file>
```

**Important:** `latest/download/` only finds files attached to the
**single release marked Latest**. The maintainer must keep one
combined Latest release containing every file below (see
[RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md)), or update these links
+ `downloads.json` to tag-specific URLs
(`.../releases/download/<tag>/<file>`). Each entry in
`downloads.json` also carries a `tagged_url` alternative.

| Download | For | File | Link |
|---|---|---|---|
| Quayside TOS Desktop (Windows) | Office / weighbridge / gate PC | installer `.exe` from the `client-v*` build (exact name in the release) | [Releases](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases) |
| Quayside Device Bridge Setup v1.0.0 (recommended) | Weighbridge / gate-camera PC | `QuaysideDeviceBridge-Setup-v1.0.0.exe` — installer, **no Python needed** | [Download](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases/latest/download/QuaysideDeviceBridge-Setup-v1.0.0.exe) |
| Quayside Device Bridge v1.0.0 (portable) | Weighbridge / gate-camera PC | `quayside-device-bridge-windows-v1.0.0.zip` — unzip, run `QuaysideDeviceBridge.exe`, **no Python needed** | [Download](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases/latest/download/quayside-device-bridge-windows-v1.0.0.zip) |
| VM installer | Server VM (Ubuntu/Debian) | `install.sh` | [Download](https://raw.githubusercontent.com/Solve-it-IT/quaysidetos-vm-production-release/main/install.sh) |
| Signed update package | Existing customer VM | `.qsp` (signed name from licence admin) | [Releases](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases) |
| Driver guides | Any device PC | `drivers/` in this repo | [drivers/README.md](drivers/README.md) |

Notes:
- Desktop + `.qsp` file names are set by their build/signing step, so
  this page links to the Releases list for those instead of guessing
  a name that would 404. Once a release is published, copy the exact
  asset names into `downloads.json` (and here) to enable direct
  `latest/download/<file>` buttons on the website.
- Device Bridge is built by GitHub Actions on Windows
  (PyInstaller `.exe` + Inno Setup installer); the customer PC does
  **not** install Python. SHA-256 sums are in `SHA256SUMS.txt` on
  the release; verify after download if your policy requires it.
- **Desktop vs Device Bridge:** Desktop (Electron) = user interface;
  Device Bridge = background device program (Ethernet scale, camera,
  printer). Weighbridge PC: bridge required, Desktop optional if
  using Chrome/Edge; both can be installed together.
- Website buttons: copy `website-embed.html` into the downloads page.
  It links only to GitHub Releases / this repo — no files are hosted
  on the website itself.
