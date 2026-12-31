# Quayside Device Bridge — weighbridge / gate PC

One small program on the PC next to the devices. The browser cannot talk
raw TCP to a scale, read most IP-camera snapshots (CORS + digest auth),
or print raw ESC/POS — this bridge does, on localhost only.

```
IND570 / other scale ──Ethernet/serial──► Device Bridge ──127.0.0.1:8787──► Quayside
IP camera ──snapshot/RTSP───────────────►      │  GUI: http://127.0.0.1:8787/
ESC/POS printer ◄──TCP 9100─────────────       │
RFID/barcode ──keyboard-wedge/serial────►      ┘
```

Needs **Python 3** (https://www.python.org/downloads/ — tick
"Add python.exe to PATH"). No packages for Ethernet scale / camera
snapshot / network printer. Optional: pyserial (serial COM),
ffmpeg (RTSP stream).

## Install (GUI, no terminal)

1. Download **quayside-device-bridge-v1.0.0.zip** from Releases, unzip
   to e.g. `C:\Quayside\device-bridge`.
2. Double-click **Start Quayside Device Bridge.bat**. Keep the black
   window open. (Old name *Start Quayside Scale Bridge.bat* also works.)
3. First run: Windows Firewall asks — allow Python on **Private**
   networks (so the IND570 can reach TCP 15131).
4. Open **http://127.0.0.1:8787/** — status, config, camera/printer
   test buttons, RFID scan test box.
5. Optional auto-start: double-click
   **Install Auto-Start (Windows startup).bat**.
6. Test without a scale: **Start Device Bridge SIMULATE (test, no
   scale).bat**, then check `/weight` changes.

Unsigned-download note: Windows SmartScreen may warn because this is a
zip + Python, not a signed installer. Only download from the official
Quayside GitHub Releases page, then *More info → Run anyway* if shown.

## Scale setup

### Mettler Toledo IND570 Ethernet (recommended: listen)
1. IND570 fixed IP, same network as PC (Communication → Network).
2. Communication → Connections → **Print Client**, output
   **Continuous Output** (MT Continuous), checksum Off (On tolerated).
3. Communication → Network → Print Client: server IP = **this PC's IP**,
   port **15131**. Save/exit setup.
4. Bridge config: transport `listen`. Check `/weight` — `"kg"` follows
   the scale, `"connected": true`.
5. Quayside: Settings → Weighbridge → Ethernet bridge (IND570),
   Bridge URL `http://127.0.0.1:8787`, **Test bridge**, Save.
   If the browser asks about local-network access, click **Allow**.

Menu names vary by firmware; key items: Print Client + Continuous
Output + server IP/port. Setup help: Mettler Toledo **InSite** /
manuals from https://www.mt.com/ (see `../drivers/scales.md`).

### Other indicators
- **connect** (experimental on IND570): bridge connects to indicator
  IP:port — IND570 Shared Data Server/SICS **1701**, set
  `connect_command` e.g. `SIR\r\n` for SICS continuous. Also generic
  TCP indicators that stream ASCII.
- **serial**: COM port (RS-232 / USB-serial). Double-click
  **Install Optional Serial Support.bat** once (pyserial), set COM
  port + baud in the GUI, restart bridge. Without pyserial the bridge
  still runs and `/devices` says exactly that — it does not fake it.
- **off**: camera/printer-only PC.

Protocols (`scale.protocol`: `auto` tries all): MT Continuous/Extended,
SICS, Toledo continuous, Avery, CAS (ST,GS/US,NT), Rice Lake, generic
ASCII. **Honesty:** MT + SICS + generic are simulate-verified (v32
14/14), not yet proven on a real IND570. Avery/CAS/Rice Lake/Toledo
ASCII parsers are **parser-only** (common frame shapes, synthetic
tests, not device-tested). Always compare `/weight` `kg` + `raw`
against the indicator display before live weighing.

## IP cameras

GUI config: name, snapshot URL, RTSP URL, username, password.
Examples (check your camera manual / vendor page — paths vary):
- Hikvision snapshot: `http://CAMERA-IP/ISAPI/Streaming/channels/101/picture`
- Dahua snapshot: `http://CAMERA-IP/cgi-bin/snapshot.cgi?channel=1`
- ONVIF cameras: use the vendor/ONVIF snapshot URL from its web page.

Then: `GET /camera/snapshot?name=gate1` (basic **and** digest auth,
CORS + Private-Network headers for the Quayside site).
`GET /camera/stream?name=gate1` = RTSP→MJPEG **only if ffmpeg is
installed** on the PC (https://ffmpeg.org/); otherwise it honestly
returns `501 snapshot-only`. Snapshot is enough for gate photos.

Passwords live only in local `config.json`, are never logged or shown
in the GUI/API, and targets come from config only (a web page cannot
make the bridge fetch arbitrary LAN addresses).
**Never upload/commit a config.json with real camera passwords.**

## Printer (ESC/POS)

Network printer: set IP in GUI (port 9100), **Test printer** button,
or `POST /printer/print {"text":"Gate Pass ..."}`.
USB-only printer: use the Windows driver + browser print, or share it
via a network print server — the bridge does not talk USB directly.
Drivers: see `../drivers/printers.md`.

## RFID / barcode

- **Keyboard-wedge** (most USB readers): no driver, no bridge config.
  Reader types the code + Enter into Quayside. Test in the GUI box.
- **Serial** reader: set `rfid.mode: serial` + COM port in config.json,
  install optional serial support; last scan at `GET /rfid/last`.

## Endpoints

| Endpoint | What |
|---|---|
| `GET /` | config/status GUI (this PC only) |
| `GET /health` | bridge + scale connected |
| `GET /weight` | `{kg, tare_kg, stable, raw, ts, age_s, connected, format}` |
| `GET /devices` | scale/cameras/printer/RFID status, no passwords |
| `GET /camera/snapshot?name=` | JPEG proxy (basic/digest) |
| `GET /camera/stream?name=` | MJPEG if ffmpeg present, else 501 |
| `POST /printer/print` / `/printer/test` | ESC/POS to config printer :9100 |
| `GET /rfid/last`, `POST /rfid/scan` | last scan / wedge test |
| `GET/POST /config` | GUI config (passwords write-only) |

HTTP binds **127.0.0.1 only**. Scale listen port 15131 is LAN-facing
(that is how the IND570 reaches it) — keep the PC on the terminal LAN,
not exposed to the internet; do not port-forward 15131 or 8787.

## Firewall (if IND570 cannot connect)

Windows Security → Firewall → Allow an app → Python → Private ✓.
Or check the first-run prompt was not blocked. Same subnet? PC IP
fixed (not changing by DHCP)? IND570 Print Client IP = PC IP?

## Files

`scale_bridge.py` (the bridge, stdlib only) · `config.json` (your
settings — keep private) · `config.example.json` (clean reset copy) ·
`requirements-optional.txt` (pyserial) · `test_bridge.py` (14 parser
tests) · `test_device_bridge.py` (parsers + mock camera/printer/API).
