# Hidden files — create in GitHub GUI only if needed

`.gitignore` and `.github/workflows/release-desktop-client.yml` already exist in your repo — do not re-upload.

Only new hidden file: `.github/workflows/release-device-bridge.yml`
GitHub repo → Add file → Create new file → type that path → paste content below → Commit.
Optional: release works manually without it (RELEASE-CHECKLIST.md).

```yaml
name: Release Device Bridge

# Publishes the committed, ready-to-use Device Bridge zip as a release
# asset. The zip is committed (not rebuilt here) so its SHA-256 always
# matches downloads.json. If device-bridge/ source changed, rebuild the
# zip first:  python device-bridge/build-zip.py
# then update downloads.json sha256 and commit both together.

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

permissions:
  contents: write

jobs:
  release:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Verify zip matches downloads.json SHA-256
        run: |
          python3 - <<'PY'
          import hashlib, json, pathlib, sys
          m = json.load(open('downloads.json'))
          entry = next(d for d in m['downloads'] if d['id'] == 'device-bridge')
          f = pathlib.Path(entry['file'])
          if not f.exists():
              sys.exit(f"missing {f} - run device-bridge/build-zip.py and commit it")
          sha = hashlib.sha256(f.read_bytes()).hexdigest()
          if entry.get('sha256') and sha != entry['sha256']:
              sys.exit(f"SHA mismatch: zip {sha} != downloads.json {entry['sha256']}")
          print('SHA-256 OK:', sha)
          PY

      - name: Run Device Bridge tests
        working-directory: device-bridge
        run: |
          python3 test_bridge.py
          python3 test_device_bridge.py

      - name: Upload Device Bridge zip to GitHub Release
        uses: softprops/action-gh-release@v2
        with:
          tag_name: ${{ inputs.tag || github.ref_name }}
          name: Quayside Device Bridge ${{ inputs.tag || github.ref_name }}
          # Not marked Latest automatically: the maintainer keeps ONE
          # combined Latest release with every download asset, so
          # releases/latest/download/<file> links keep working.
          make_latest: false
          generate_release_notes: true
          files: |
            quayside-device-bridge-*.zip

```
