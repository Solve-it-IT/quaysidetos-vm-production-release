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
| Quayside Device Bridge v1.0.0 | Weighbridge / gate-camera PC | `quayside-device-bridge-v1.0.0.zip` | [Download](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases/latest/download/quayside-device-bridge-v1.0.0.zip) |
| VM installer | Server VM (Ubuntu/Debian) | `install.sh` | [Download](https://raw.githubusercontent.com/Solve-it-IT/quaysidetos-vm-production-release/main/install.sh) |
| Signed update package | Existing customer VM | `.qsp` (signed name from licence admin) | [Releases](https://github.com/Solve-it-IT/quaysidetos-vm-production-release/releases) |
| Driver guides | Any device PC | `drivers/` in this repo | [drivers/README.md](drivers/README.md) |

Notes:
- Desktop + `.qsp` file names are set by their build/signing step, so
  this page links to the Releases list for those instead of guessing
  a name that would 404. Once a release is published, copy the exact
  asset names into `downloads.json` (and here) to enable direct
  `latest/download/<file>` buttons on the website.
- Device Bridge zip SHA-256 is in `downloads.json`; verify after
  download if your policy requires it.
- Website buttons: copy `website-embed.html` into the downloads page.
  It links only to GitHub Releases / this repo — no files are hosted
  on the website itself.
