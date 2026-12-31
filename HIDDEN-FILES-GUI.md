# Hidden file — create in GitHub GUI (one file)

The customer PC must **not** install Python. GitHub Actions builds
`QuaysideDeviceBridge.exe` on a Windows runner instead. That needs one
hidden workflow file, which drag-and-drop upload skips:

## Create / replace `.github/workflows/release-device-bridge.yml`

1. Public repo `Solve-it-IT/quaysidetos-vm-production-release` →
   **Add file → Create new file** (or open the existing file → pencil ✎
   to edit/replace its whole content).
2. File name / path: `.github/workflows/release-device-bridge.yml`
3. Paste the full content below, commit:
   `Device Bridge Windows exe workflow (no Python on customer PC)`

```yaml
name: Release Device Bridge

# Builds QuaysideDeviceBridge.exe on a Windows runner so the customer
# weighbridge / gate PC does NOT need Python installed. PyInstaller
# bundles Python + pyserial into one .exe.
#
# Outputs (attached to the GitHub Release + uploaded as artifacts):
#   quayside-device-bridge-windows-v<version>.zip   (exe + config + README)
#   QuaysideDeviceBridge-Setup-v<version>.exe       (Inno Setup, if the
#                                                    runner has ISCC)
#   SHA256SUMS.txt
#
# Run it from the GitHub web UI: Actions -> Release Device Bridge ->
# Run workflow. Or push a tag like device-bridge-v1.0.0.

on:
  push:
    tags:
      - 'device-bridge-v*'
  workflow_dispatch:
    inputs:
      tag:
        description: 'Release tag (e.g. device-bridge-v1.0.0)'
        required: true
        default: 'device-bridge-v1.0.0'
      publish_release:
        description: 'Attach files to a GitHub Release with that tag'
        type: boolean
        required: true
        default: true

permissions:
  contents: write

jobs:
  build-windows:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4

      - name: Work out version
        id: ver
        shell: pwsh
        run: |
          $tag = "${{ inputs.tag || github.ref_name }}"
          $version = $tag -replace '^device-bridge-v', ''
          if ($version -notmatch '^\d+\.\d+\.\d+$') { $version = '1.0.0' }
          "tag=$tag" >> $env:GITHUB_OUTPUT
          "version=$version" >> $env:GITHUB_OUTPUT
          Write-Host "Tag $tag  Version $version"

      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: Install build tools (CI only - customer PC needs none)
        run: |
          python -m pip install --upgrade pip
          pip install pyinstaller pyserial

      - name: Run Device Bridge tests
        working-directory: device-bridge
        run: |
          python test_bridge.py
          python test_device_bridge.py

      - name: Build QuaysideDeviceBridge.exe (PyInstaller onefile)
        run: >
          pyinstaller --onefile --console --clean --noconfirm
          --name QuaysideDeviceBridge
          --hidden-import serial
          --hidden-import serial.tools.list_ports
          device-bridge/scale_bridge.py

      - name: Smoke test the exe (simulate mode, no scale, no Python)
        shell: pwsh
        run: |
          $cfg = Join-Path $env:TEMP 'quayside-bridge-smoke-config.json'
          $proc = Start-Process -FilePath 'dist\QuaysideDeviceBridge.exe' `
            -ArgumentList '--simulate', '--config', $cfg -PassThru
          try {
            $ok = $false
            foreach ($i in 1..30) {
              Start-Sleep -Milliseconds 500
              try {
                $health = Invoke-RestMethod 'http://127.0.0.1:8787/health' -TimeoutSec 2
                $weight = Invoke-RestMethod 'http://127.0.0.1:8787/weight' -TimeoutSec 2
                if ($health.ok -and $null -ne $weight.kg) { $ok = $true; break }
              } catch { }
            }
            Write-Host "health: $($health | ConvertTo-Json -Compress)"
            Write-Host "weight: $($weight | ConvertTo-Json -Compress)"
            if (-not $ok) { throw 'Exe smoke test failed: /health or /weight not OK' }
          } finally {
            if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
          }

      - name: Package customer zip (exe + config example + README)
        shell: pwsh
        run: |
          $version = '${{ steps.ver.outputs.version }}'
          New-Item -ItemType Directory -Force package | Out-Null
          Copy-Item dist\QuaysideDeviceBridge.exe package\
          Copy-Item device-bridge\config.example.json package\
          Copy-Item device-bridge\README.md package\README.md
          Compress-Archive -Path package\* `
            -DestinationPath "quayside-device-bridge-windows-v$version.zip" -Force

      - name: Build Setup installer (Inno Setup, fail-soft)
        shell: pwsh
        run: |
          $version = '${{ steps.ver.outputs.version }}'
          $iscc = @(
            'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
            'C:\Program Files\Inno Setup 6\ISCC.exe'
          ) | Where-Object { Test-Path $_ } | Select-Object -First 1
          if (-not $iscc) {
            Write-Warning 'Inno Setup (ISCC.exe) not found on this runner - skipping Setup .exe. The customer zip above is the primary download. See device-bridge/installer.iss + RELEASE-CHECKLIST.md to build it manually.'
            exit 0
          }
          & $iscc "/DMyAppVersion=$version" `
                  "/DSourceExe=$PWD\dist\QuaysideDeviceBridge.exe" `
                  "/DOutputDir=$PWD" `
                  device-bridge\installer.iss
          if ($LASTEXITCODE -ne 0) {
            Write-Warning 'Inno Setup compile failed - continuing with zip only.'
            exit 0
          }

      - name: Checksums
        shell: pwsh
        run: |
          Get-ChildItem quayside-device-bridge-windows-*.zip, QuaysideDeviceBridge-Setup-*.exe -ErrorAction SilentlyContinue |
            ForEach-Object { "$((Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower())  $($_.Name)" } |
            Set-Content SHA256SUMS.txt
          Get-Content SHA256SUMS.txt

      - name: Upload build artifacts
        uses: actions/upload-artifact@v4
        with:
          name: quayside-device-bridge-windows-v${{ steps.ver.outputs.version }}
          if-no-files-found: error
          path: |
            quayside-device-bridge-windows-*.zip
            QuaysideDeviceBridge-Setup-*.exe
            SHA256SUMS.txt

      - name: Attach to GitHub Release
        if: ${{ github.event_name == 'push' || inputs.publish_release }}
        uses: softprops/action-gh-release@v2
        with:
          tag_name: ${{ steps.ver.outputs.tag }}
          name: Quayside Device Bridge ${{ steps.ver.outputs.tag }}
          # Not marked Latest automatically: the maintainer keeps ONE
          # combined Latest release with every download asset, so
          # releases/latest/download/<file> links keep working.
          make_latest: false
          generate_release_notes: true
          files: |
            quayside-device-bridge-windows-*.zip
            QuaysideDeviceBridge-Setup-*.exe
            SHA256SUMS.txt
```

## Then build the .exe (GUI only)

1. **Actions** tab → **Release Device Bridge** → **Run workflow**.
2. Tag: `device-bridge-v1.0.0`, tick *publish_release*, **Run workflow**.
3. Wait for the green tick. It builds the `.exe`, smoke-tests it with
   `--simulate`, and attaches to the `device-bridge-v1.0.0` release:
   - `quayside-device-bridge-windows-v1.0.0.zip` (portable, primary)
   - `QuaysideDeviceBridge-Setup-v1.0.0.exe` (installer, if Inno Setup
     ISCC was on the runner — check the run log if missing)
   - `SHA256SUMS.txt`
4. Add those files to the one combined **Latest** release
   (see `RELEASE-CHECKLIST.md` step 3) so website
   `releases/latest/download/...` buttons work.
5. Delete the old committed `quayside-device-bridge-v1.0.0.zip` from
   the repo root if present — customers must not download the old
   Python zip any more.
