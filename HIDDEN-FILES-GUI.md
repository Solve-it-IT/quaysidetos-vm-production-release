# Hidden files — create in GitHub GUI

Kyaw uploads visible files by drag-and-drop; hidden `.github/`
files do not upload that way. Only ONE hidden file changes in
this merged-app pack:

## `.github/workflows/release-desktop-client.yml` (replace existing)

GitHub repo `Solve-it-IT/quaysidetos-vm-production-release` →
open `.github/workflows/release-desktop-client.yml` → pencil
(Edit) → select all → paste the content below → Commit
`Quayside merged desktop + device bridge installer`.
(If the file does not exist: Add file → Create new file → type
the full path → paste → Commit.)

This workflow builds the ONE merged Quayside App installer for
Windows/macOS/Linux (Desktop + Device Bridge, no Python).

The standalone Device Bridge workflow
`.github/workflows/release-device-bridge.yml` from the earlier
pack is now OPTIONAL (headless only) — keep it if already
created, or skip it. `.gitignore` already exists, do not touch.

Then: **Actions → Build & Release Quayside App (Desktop +
Device Bridge) → Run workflow**, tag `app-v1.0.0`, publish
ticked, wait green. Add the `Quayside-*` assets to the one
combined Latest release (RELEASE-CHECKLIST.md step 3/8).

```yaml
name: Build & Release Quayside App (Desktop + Device Bridge)

# ONE merged installer per platform: workspace UI + built-in Device
# Bridge (scale/camera/printer, Node port in quayside-desktop-client/
# bridge.js). No Python on the customer PC, no second install.
# Windows NSIS asks install folder + per-user/all-users + role page.
# macOS DMG = drag to Applications (or anywhere). Linux AppImage is
# portable (run from chosen folder); .deb installs via package manager.

on:
  push:
    tags:
      - 'client-v*'
      - 'app-v*'
  workflow_dispatch:
    inputs:
      tag:
        description: 'Release tag (e.g. app-v1.0.0)'
        required: true
        default: 'app-v1.0.0'
      publish_release:
        description: 'Attach installers to a GitHub Release'
        type: boolean
        required: true
        default: true

permissions:
  contents: write

jobs:
  build:
    strategy:
      fail-fast: false
      matrix:
        include:
          - os: windows-latest
            cmd: npm run build:win
          - os: macos-latest
            cmd: npm run build:mac
          - os: ubuntu-latest
            cmd: npm run build:linux
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 22
      - name: Install dependencies
        working-directory: quayside-desktop-client
        run: npm install
      - name: Bridge tests (parser + endpoints, simulate)
        working-directory: quayside-desktop-client
        run: npm test
      - name: Build installer (merged app + Device Bridge)
        working-directory: quayside-desktop-client
        env:
          CSC_IDENTITY_AUTO_DISCOVERY: false
        run: ${{ matrix.cmd }}
      - name: SHA256SUMS
        shell: bash
        working-directory: quayside-desktop-client/dist
        run: |
          ls -la
          if command -v sha256sum >/dev/null; then sha256sum Quayside-* > SHA256SUMS-${{ matrix.os }}.txt || true;
          else shasum -a 256 Quayside-* > SHA256SUMS-${{ matrix.os }}.txt || true; fi
          cat SHA256SUMS-${{ matrix.os }}.txt || true
      - name: Upload workflow artifacts
        uses: actions/upload-artifact@v4
        with:
          name: quayside-app-${{ matrix.os }}
          path: |
            quayside-desktop-client/dist/Quayside-*
            quayside-desktop-client/dist/SHA256SUMS-*.txt
          if-no-files-found: error
      - name: Attach installers to GitHub Release
        if: ${{ github.event_name == 'push' || inputs.publish_release }}
        uses: softprops/action-gh-release@v2
        with:
          tag_name: ${{ inputs.tag || github.ref_name }}
          name: Quayside TOS App ${{ inputs.tag || github.ref_name }} (Desktop + Device Bridge)
          make_latest: false
          generate_release_notes: true
          body: |
            One merged Quayside app per platform — workspace + built-in
            Device Bridge (Ethernet scale / IP camera / printer).
            No Python, no second install.

            - Windows: Quayside-Setup-*.exe — installer asks install
              folder, per-user/all-users, and PC role
              (Office / Weighbridge / Gate-Camera).
            - macOS: Quayside-*.dmg (Apple Silicon + Intel) — drag to
              Applications. Unsigned: right-click → Open first time.
            - Linux: Quayside-*.AppImage (portable, run from any
              folder) or .deb.
            - First run: setup wizard chooses role, server, scale/
              camera/printer, with Test buttons + simulate mode.
            - Closing the window keeps the bridge in the tray.

            Unsigned installers: Windows SmartScreen "More info →
            Run anyway"; macOS Gatekeeper right-click → Open.
            Verify SHA256SUMS-*.txt. Real IND570/camera/printer
            hardware test still required on site.
          files: |
            quayside-desktop-client/dist/Quayside-*
            quayside-desktop-client/dist/SHA256SUMS-*.txt
```
