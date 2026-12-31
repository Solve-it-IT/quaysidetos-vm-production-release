# Release Checklist — public repo (GUI steps)

For the maintainer. Everything here is GitHub web UI; no terminal
needed except where noted.

## 1. Upload this pack to the public repo root

Repo: `Solve-it-IT/quaysidetos-vm-production-release` (public).
Unzip the pack, then **Add file → Upload files** and drag the
*contents* (not the zip, not a wrapping folder) so the repo root is:

```
.github/workflows/  device-bridge/  drivers/  quayside-desktop-client/
.gitignore  LICENSE  README.md  DOWNLOADS.md  downloads.json
install.sh  website-embed.html  RELEASE-CHECKLIST.md
(Device Bridge .exe/zip are built by GitHub Actions into Releases -
no committed customer zip in the repo root any more.)
```

- If `.github` does not upload by drag-and-drop, use
  **Add file → Create new file**, type the full path
  `.github/workflows/release-device-bridge.yml`, paste the content.
  Repeat for `release-desktop-client.yml` if missing.
- The old duplicate `releases-public-README.md` is removed in this
  pack — delete it in the repo too if it is still there.
- Commit message suggestion:
  `Quayside merged desktop + device bridge installer`

## 2. Secrets check before committing (every time)

- [ ] `install.sh`: `GH_TOKEN` blank, `ADMIN_PW` blank. Token is
      typed at VM install time, never committed. If a real token was
      ever in a public file, rotate/revoke it in GitHub Settings →
      Developer settings — blanking the file does not un-leak it.
- [ ] `device-bridge/config.json`: camera passwords empty (template).
      An edited PC config must never be uploaded (web upload ignores
      `.gitignore`).
- [ ] No `.env`, keys, database, customer data, unsigned `.qsp`.

## 3. Publish downloads (one combined Latest release)

GitHub `releases/latest/download/<file>` only serves files on the
release marked **Latest**. So keep **one combined Latest release**
containing every current asset, e.g. tag `downloads-v2026.12.31`:

1. **Releases → Draft a new release**, tag `downloads-v2026.12.31`,
   title `Quayside TOS Downloads`.
2. Attach: `QuaysideDeviceBridge-Setup-v1.0.0.exe` +
   `quayside-device-bridge-windows-v1.0.0.zip` + `SHA256SUMS.txt`
   (from the Device Bridge workflow release, step 4), the Desktop
   installers (from the `client-v*` workflow release), and the
   current signed `.qsp` if it should be publicly downloadable.
   (`install.sh` is served from the repo raw link, no asset needed.)
3. Tick **Set as the latest release**, publish.
4. Copy the exact Desktop/`.qsp` asset file names into
   `downloads.json` + `DOWNLOADS.md` + `website-embed.html` if you
   want direct-file buttons for them; commit that small change.
5. Test every download link in a private/incognito window (logged
   out = what customers see).

Alternative if separate product releases are preferred: keep
`client-v*` / `device-bridge-v*` / `.qsp` releases separate and
change website + `downloads.json` links to tag URLs
(`releases/download/<tag>/<file>`, already in `tagged_url`). Do not
mix: a `latest/download` link to a file that is not on the Latest
release 404s.

## 4. Device Bridge release (Windows .exe - no Python on customer PC)

- **Actions → Release Device Bridge → Run workflow**, tag
  `device-bridge-v1.0.0`, *publish_release* ticked. On a Windows
  runner it installs PyInstaller + pyserial, runs both test files,
  builds `QuaysideDeviceBridge.exe`, smoke-tests it with
  `--simulate` (`/health` + `/weight`), zips it as
  `quayside-device-bridge-windows-v1.0.0.zip`, builds
  `QuaysideDeviceBridge-Setup-v1.0.0.exe` with Inno Setup if ISCC is
  on the runner (fail-soft: zip still publishes; check the run log),
  writes `SHA256SUMS.txt`, uploads artifacts and attaches all files
  to the `device-bridge-v1.0.0` release.
- Then add the Setup `.exe` + windows zip + `SHA256SUMS.txt` to the
  combined Latest release (step 3) — the workflow deliberately does
  not mark itself Latest. Copy the SHA-256 values into
  `downloads.json` if wanted.
- If the Setup `.exe` is missing (no ISCC on runner): either ship the
  portable zip only, or compile `device-bridge/installer.iss`
  manually in Inno Setup 6 on a Windows PC and attach the result.
- The `.exe` is unsigned: expect SmartScreen *More info → Run
  anyway* on customer PCs until code signing is added.

## 5. Desktop release

- Superseded by step 8 (merged app). Main workflow builds
  Windows/Linux; macOS is the separate optional workflow.
- Installers are unsigned unless signing secrets are configured:
  expect Windows SmartScreen / macOS Gatekeeper warnings. Note that
  honestly in the release notes.
- Add the installers to the combined Latest release (step 3).

## 6. Website downloads page

Paste `website-embed.html` into the site. Buttons link to GitHub
Releases only — no installer files on the website host. Re-test the
buttons after every release change.

## 7. Customer PC smoke test (before announcing)

- Office PC: Desktop installs, connects to Cloud/VM.
- Weighbridge PC: Device Bridge SIMULATE first, then real IND570 —
  `/weight` kg + stable matches the indicator; camera snapshot test;
  printer test. Parser-only scale models: verify `raw` frame first.
- Gate PC: camera snapshot, wedge RFID scan, gate-pass print.


## 8. Merged Quayside App release (MAIN download, supersedes two installs)

- Hidden workflow files: paste BOTH from `HIDDEN-FILES-GUI.md` —
  replace `.github/workflows/release-desktop-client.yml`
  (Windows + Linux main) and create
  `.github/workflows/release-macos-optional.yml` (macOS optional).
  Delete `.github/workflows/release-device-bridge.yml` if present.
- **Actions → Build & Release Quayside App (Windows + Linux) →
  Run workflow**, tag `app-v1.0.0`, publish ticked. Builds Windows
  NSIS Setup + Portable and Linux AppImage/deb, runs bridge tests
  first, attaches `Quayside-*` + `SHA256SUMS-*.txt`. NO macOS job —
  the mac runner queue can never block this release (2026-12-31:
  Windows/Linux OK, macos-latest stuck waiting for a runner).
- macOS later, only when wanted: **Actions → Build Quayside
  macOS (optional) → Run workflow**, enter the same release tag.
  Pinned `macos-14`, 60-min timeout, manual only. It attaches
  DMG/zip (arm64+x64) + `SHA256SUMS-macos.txt` to that existing
  release. Slow queue again? Cancel that run; Windows/Linux
  release is already out. Then copy mac assets into the combined
  Latest release if the tag release is not itself Latest.
- Add those assets to the one combined **Latest** release (step 3)
  so website `latest/download/Quayside-Setup-1.0.0.exe` etc. work.
  Check exact Linux AppImage arch suffix in the release and fix
  `downloads.json` if it differs (x86_64 vs x64).
- Standalone Device Bridge release (step 4) is now OPTIONAL
  headless only — do not present it as required for weighbridge PCs.
- Customer smoke test: Windows install asks folder + role, wizard
  Simulate → Test bridge shows fake stable weight, close window →
  tray keeps bridge (`127.0.0.1:8787/weight` still answers), Quit
  from tray stops it. Then real IND570/camera/printer.
- Unsigned: SmartScreen / Gatekeeper warnings expected.
