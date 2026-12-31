#!/usr/bin/env python3
"""DEVELOPER ONLY / legacy: customers now download the .exe built
by GitHub Actions (see ../RELEASE-CHECKLIST.md step 4); they never
install Python or run this. Rebuild ../quayside-device-bridge-v<version>.zip from this folder
and print the SHA-256 to paste into ../downloads.json.

Run after any device-bridge change, before tagging a release:
    python build-zip.py
The shipped config.json inside the zip is reset to the clean template
(empty passwords) so a local edited config can never leak into a
release. Tests are included so customers/support can self-check.
"""
import hashlib
import os
import zipfile

import scale_bridge

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME = f"quayside-device-bridge-v{scale_bridge.VERSION}.zip"
OUT = os.path.join(ROOT, NAME)
SKIP = {"__pycache__", "build-zip.py"}


def main():
    files = []
    for name in sorted(os.listdir(HERE)):
        path = os.path.join(HERE, name)
        if name in SKIP or name.endswith(".pyc") or not os.path.isfile(path):
            continue
        files.append(name)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            if name == "config.json":
                # Always ship the clean template, never local settings.
                z.write(os.path.join(HERE, "config.example.json"),
                        "device-bridge/config.json")
            else:
                z.write(os.path.join(HERE, name), f"device-bridge/{name}")
    sha = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
    print(f"Wrote {OUT}")
    print(f"SHA-256: {sha}")
    print("Paste this sha256 into downloads.json (device-bridge entry),")
    print("commit zip + downloads.json together, then tag the release.")


if __name__ == "__main__":
    main()
