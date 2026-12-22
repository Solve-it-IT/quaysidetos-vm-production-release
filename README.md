# Quayside TOS — VM Production Release

Official release channel for **Quayside General Cargo TOS** (commercial terminal operating system).
Source code is private. This repository contains only the customer installer, desktop client builds and signed update packages.

## Install on a VM (Ubuntu/Debian)
```bash
curl -fsSL https://raw.githubusercontent.com/Solve-it-IT/quaysidetos-vm-production-release/main/install.sh -o install.sh
chmod +x install.sh
sudo ./install.sh
```
The installer asks for your read-only GHCR pull token and license details, installs Docker if needed,
pulls the Quayside TOS image, and prints the web URL + first admin password.
Optional lightweight local AI assistant: installer asks (default No).

Requirements: Ubuntu 22.04+/Debian 12+, 2 CPU, 4 GB RAM minimum (8 GB recommended with local AI), 20 GB disk.

## Desktop client
Download Windows/macOS/Linux installers from **Releases** (tags `client-v*`).

## Updates
Signed `.qsp` update packages are published in **Releases**. Customer VMs check automatically and offer 1-click update in Settings → License & Updates.

## License
Commercial software. © Solve IT. All rights reserved. Use requires a valid Quayside TOS license.
