# Hidden files — create in GitHub GUI (workflow split)

Kyaw uploads visible files by drag-and-drop; hidden `.github/`
files do not upload that way. TWO workflow files this time.
Repo: `Solve-it-IT/quaysidetos-vm-production-release`.

**Why split:** on 2026-12-31 Windows + Linux built OK but the
`macos-latest` job sat "Waiting for a runner" and blocked the
release. Now the main workflow is Windows + Linux only and can
never be blocked by macOS. macOS is a separate OPTIONAL manual
workflow, run later only when a Mac build is wanted; its assets
attach to the same release, website buttons unchanged.

## 1. `.github/workflows/release-desktop-client.yml` (REPLACE existing)

Open the file → pencil (Edit) → select all → paste content
below → Commit `Split workflows: Windows/Linux main, macOS optional`.
This is the MAIN workflow: **Actions → Build & Release Quayside
App (Windows + Linux) → Run workflow**, tag `app-v1.0.0`,
publish ticked. No macOS job in it.

```yaml
name: Build & Release Quayside App (Windows + Linux)

# MAIN release workflow: Windows + Linux only. macOS is a separate
# OPTIONAL workflow (release-macos-optional.yml) so a slow macOS
# runner queue can never block a Windows/Linux release.
# One merged installer: workspace UI + built-in Device Bridge
# (scale/camera/printer, Node port in quayside-desktop-client/
# bridge.js). No Python on the customer PC, no second install.
# Windows NSIS asks install folder + per-user/all-users + role page.
# Linux AppImage is portable; .deb installs via package manager.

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
          - os: ubuntu-latest
            cmd: npm run build:linux
    runs-on: ${{ matrix.os }}
    timeout-minutes: 45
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
          sha256sum Quayside-* > SHA256SUMS-${{ matrix.os }}.txt || true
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
            One merged Quayside app — workspace + built-in
            Device Bridge (Ethernet scale / IP camera / printer).
            No Python, no second install.

            - Windows: Quayside-Setup-*.exe — installer asks install
              folder, per-user/all-users, and PC role
              (Office / Weighbridge / Gate-Camera).
            - Linux: Quayside-*.AppImage (portable, run from any
              folder) or .deb.
            - macOS: built separately (optional workflow) and added
              to this release when ready — Windows/Linux are not
              delayed by the macOS runner queue.
            - First run: setup wizard chooses role, server, scale/
              camera/printer, with Test buttons + simulate mode.
            - Closing the window keeps the bridge in the tray.

            Unsigned installers: Windows SmartScreen "More info ->
            Run anyway". Verify SHA256SUMS-*.txt. Real
            IND570/camera/printer hardware test still required.
          files: |
            quayside-desktop-client/dist/Quayside-*
            quayside-desktop-client/dist/SHA256SUMS-*.txt
```

## 2. `.github/workflows/release-macos-optional.yml` (CREATE new)

Add file → Create new file → type the full path
`.github/workflows/release-macos-optional.yml` → paste content
below → Commit. Run it only when wanted:
**Actions → Build Quayside macOS (optional) → Run workflow**,
enter the existing release tag (e.g. `app-v1.0.0`). It is pinned
to `macos-14` (not `macos-latest`) with a 60-minute timeout,
builds dmg/zip arm64+x64, and attaches them to that release.
If the mac runner queue is slow again, cancel that run — the
Windows/Linux release is already published and unaffected.

```yaml
name: Build Quayside macOS (optional)

# OPTIONAL macOS build. Manual dispatch only — never runs on tag
# push, so the slow macOS runner queue cannot block the main
# Windows/Linux release (release-desktop-client.yml).
# Run this later, when a macOS build is wanted; the .dmg/.zip
# assets are attached to the EXISTING release tag you enter
# (same combined Latest release, website buttons unchanged).

on:
  workflow_dispatch:
    inputs:
      tag:
        description: 'Existing release tag to attach macOS assets to (e.g. app-v1.0.0)'
        required: true
        default: 'app-v1.0.0'

permissions:
  contents: write

jobs:
  build-macos:
    runs-on: macos-14
    timeout-minutes: 60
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
      - name: Build macOS installers (dmg + zip, arm64 + x64)
        working-directory: quayside-desktop-client
        env:
          CSC_IDENTITY_AUTO_DISCOVERY: false
        run: npm run build:mac
      - name: SHA256SUMS
        shell: bash
        working-directory: quayside-desktop-client/dist
        run: |
          ls -la
          shasum -a 256 Quayside-* > SHA256SUMS-macos.txt || true
          cat SHA256SUMS-macos.txt || true
      - name: Upload workflow artifacts
        uses: actions/upload-artifact@v4
        with:
          name: quayside-app-macos
          path: |
            quayside-desktop-client/dist/Quayside-*
            quayside-desktop-client/dist/SHA256SUMS-*.txt
          if-no-files-found: error
      - name: Attach macOS assets to existing release
        shell: bash
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          cd quayside-desktop-client/dist
          if gh release view "${{ inputs.tag }}" --repo "$GITHUB_REPOSITORY" >/dev/null 2>&1; then
            gh release upload "${{ inputs.tag }}" Quayside-* SHA256SUMS-macos.txt --clobber --repo "$GITHUB_REPOSITORY"
          else
            echo "Release ${{ inputs.tag }} not found - creating it (run the main Windows/Linux workflow first next time)."
            gh release create "${{ inputs.tag }}" Quayside-* SHA256SUMS-macos.txt --repo "$GITHUB_REPOSITORY" --title "Quayside TOS App ${{ inputs.tag }} (Desktop + Device Bridge)" --notes "macOS build (optional workflow). Unsigned: Gatekeeper right-click -> Open first time. Windows/Linux assets are added by the main workflow."
          fi
```

## 3. Current stuck run

Cancel the stuck macOS job in the current Actions run
(Cancel workflow / cancel the macos job). Windows + Linux
artifacts from that run are already built — either download
them from the run's Artifacts and attach to the release
manually, or simply rerun the new main workflow (Windows +
Linux only) with the same tag; it attaches to the same release.

## 4. Delete the old standalone bridge workflow (if present)

`.github/workflows/release-device-bridge.yml` — delete it.
The bridge is inside the merged app; standalone headless build
is no longer a separate workflow. `.gitignore`: do not touch.
