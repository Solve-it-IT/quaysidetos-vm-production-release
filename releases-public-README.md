# Quayside TOS Releases (PUBLIC repo)

This separate public repository exists ONLY to host signed update assets.

## What goes here
- GitHub Release assets: signed `.qsp` update packages published from the license admin
- Release notes text for each version

## What must NEVER go here
- Source code (web, worker, license server, VM, desktop client)
- `install.sh` with any token, `.env` files, secrets, private keys
- Database files, backups, customer data
- Unsigned packages

Customer VMs download the signed `.qsp` from the release asset URL recorded in the
license server. Signature + SHA-256 are verified by the VM before applying.
