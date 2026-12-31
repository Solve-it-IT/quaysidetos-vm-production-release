#!/usr/bin/env python3
"""Quayside Device Bridge v1.0.0 — scales, IP cameras, printer, RFID/barcode.

Runs on the weighbridge / gate PC (Windows, double-click the .bat).
Python 3 standard library only. Optional: pyserial (serial COM devices),
ffmpeg (RTSP -> MJPEG stream). Neither is required for the IND570
Ethernet scale, camera snapshots, or network printer.

Why it exists: a browser cannot open raw TCP to a scale, cannot read most
IP-camera snapshots cross-origin / with digest auth, and cannot print raw
ESC/POS. This bridge sits on localhost and offers:

  GET  http://127.0.0.1:8787/                  config / status GUI page
  GET  http://127.0.0.1:8787/health            bridge + device summary
  GET  http://127.0.0.1:8787/weight            live scale weight JSON
                                               (same shape as v32 bridge)
  GET  http://127.0.0.1:8787/devices           all devices, passwords NEVER
  GET  http://127.0.0.1:8787/camera/snapshot?name=gate1
  GET  http://127.0.0.1:8787/camera/stream?name=gate1   (needs ffmpeg)
  POST http://127.0.0.1:8787/printer/print     {"text": "..."} ESC/POS :9100
  POST http://127.0.0.1:8787/printer/test
  GET  http://127.0.0.1:8787/rfid/last         last serial / wedge scan
  POST http://127.0.0.1:8787/config            save GUI config (localhost)

Scale transports (config.json -> scale.transport):
  listen   indicator pushes to this PC (IND570 Print Client -> TCP 15131)
  connect  bridge connects to indicator (IND570 Shared Data/SICS :1701,
           EXPERIMENTAL on IND570; also generic TCP indicators)
  serial   COM port via pyserial if installed, else a clear status error
  off      no scale (camera/printer-only PC)

Honesty labels: IND570 MT Continuous + SICS + generic ASCII parsers are
simulate-verified (v32, 14/14) but NOT yet proven on a real IND570.
Toledo/Avery/CAS/Rice Lake parsers below are parser-only: written from
common published frame shapes, synthetic-tested, NOT device-tested.
Check /weight "format" + "raw" against your indicator before trusting it.

Security: HTTP binds 127.0.0.1 only. Camera/printer targets come from
local config.json only (a web page cannot make the bridge fetch/print to
an arbitrary LAN address). Camera passwords are never logged or returned.
Do NOT commit/upload a config.json that contains real camera passwords.
"""
import argparse
import base64
import copy
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.0.0"
FROZEN = bool(getattr(sys, "frozen", False))  # PyInstaller .exe build
# Beside the .exe when frozen (NOT PyInstaller's temp _MEIPASS dir),
# beside this .py in developer mode.
HERE = (os.path.dirname(os.path.abspath(sys.executable)) if FROZEN
        else os.path.dirname(os.path.abspath(__file__)))


def _writable_dir(d):
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, ".write-test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False


def resolve_config_path(explicit=None):
    """Config location, customer PC needs no Python and no admin rights
    for the normal case:
    1. --config / QUAYSIDE_BRIDGE_CONFIG if given
    2. config.json beside the .exe (portable zip install) if that
       folder is writable
    3. %ProgramData%\\Quayside\\DeviceBridge\\config.json (installer
       puts the .exe in Program Files, which is not user-writable)
    Developer mode (.py): beside the script, as before."""
    if explicit:
        return explicit
    env = os.environ.get("QUAYSIDE_BRIDGE_CONFIG", "").strip()
    if env:
        return env
    beside = os.path.join(HERE, "config.json")
    if not FROZEN:
        return beside
    if os.path.exists(beside) and _writable_dir(HERE):
        return beside
    program_data = os.environ.get("ProgramData") or os.path.join(
        os.path.expanduser("~"), "AppData", "Local")
    folder = os.path.join(program_data, "Quayside", "DeviceBridge")
    if _writable_dir(folder):
        return os.path.join(folder, "config.json")
    return beside


CONFIG_PATH = resolve_config_path()

DEFAULTS = {
    # --- v32 flat keys (kept for backward compatibility) ---
    "mode": "listen",
    "listen_port": 15131,
    "connect_host": "192.168.1.50",
    "connect_port": 1701,
    "connect_command": "",
    "http_port": 8787,
    "unit": "kg",
    "allowed_origins": ["https://quayside-tos-web.vercel.app"],
    # --- v1.0.0 device sections ---
    "scale": {
        "enabled": True,
        "transport": "listen",      # listen | connect | serial | off
        "protocol": "auto",         # auto|mt|sics|toledo|avery|cas|rice-lake|generic
        "listen_port": 15131,
        "connect_host": "192.168.1.50",
        "connect_port": 1701,
        "connect_command": "",      # e.g. "SIR\r\n" for SICS continuous
        "serial_port": "COM3",
        "baudrate": 9600,
        "bytesize": 8,
        "parity": "N",              # N | E | O
        "stopbits": 1,
        "unit": "kg",
    },
    "cameras": [
        {
            "name": "gate1",
            "snapshot_url": "",     # e.g. http://192.168.1.64/ISAPI/Streaming/channels/101/picture
            "rtsp_url": "",         # e.g. rtsp://192.168.1.64:554/Streaming/Channels/101
            "username": "",
            "password": "",
        }
    ],
    "printer": {"enabled": False, "host": "192.168.1.80", "port": 9100},
    "rfid": {
        "mode": "keyboard-wedge",   # keyboard-wedge | serial | off
        "serial_port": "COM4",
        "baudrate": 9600,
    },
    "ffmpeg_path": "",              # blank = look for ffmpeg on PATH
}


def _deep_merge(base, user):
    out = copy.deepcopy(base)
    for k, v in (user or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path=None):
    cfg = copy.deepcopy(DEFAULTS)
    try:
        with open(path or CONFIG_PATH, "r", encoding="utf-8") as f:
            user = json.load(f)
        if isinstance(user, dict):
            cfg = _deep_merge(cfg, user)
    except FileNotFoundError:
        pass
    except Exception as e:  # never echo file content (may hold passwords)
        print(f"[bridge] config.json error ({type(e).__name__}) - using defaults")
    # Backward compat: old flat keys win over scale.* only when the file
    # has no explicit scale section values differing from defaults is hard
    # to know; rule: flat mode/listen/connect/unit always mirror into
    # scale.* UNLESS scale.transport was explicitly set in the file.
    raw = {}
    try:
        with open(path or CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f) or {}
    except Exception:
        raw = {}
    if not (isinstance(raw.get("scale"), dict) and "transport" in raw["scale"]):
        cfg["scale"]["transport"] = cfg.get("mode", "listen")
        cfg["scale"]["listen_port"] = cfg.get("listen_port", 15131)
        cfg["scale"]["connect_host"] = cfg.get("connect_host", "192.168.1.50")
        cfg["scale"]["connect_port"] = cfg.get("connect_port", 1701)
        cfg["scale"]["connect_command"] = cfg.get("connect_command", "")
        cfg["scale"]["unit"] = cfg.get("unit", "kg")
    return cfg


def save_config(cfg, path=None):
    path = path or CONFIG_PATH
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def redact_config(cfg):
    """Config safe to show in GUI / API: passwords removed, URL userinfo cut."""
    out = copy.deepcopy(cfg)
    for cam in out.get("cameras") or []:
        cam["password_set"] = bool(cam.pop("password", ""))
        for key in ("snapshot_url", "rtsp_url"):
            cam[key] = strip_url_userinfo(cam.get(key, ""))
    return out


def strip_url_userinfo(url):
    if not url:
        return ""
    try:
        p = urllib.parse.urlsplit(url)
        if p.username or p.password:
            host = p.hostname or ""
            if p.port:
                host += f":{p.port}"
            return urllib.parse.urlunsplit((p.scheme, host, p.path, p.query, ""))
    except Exception:
        return ""
    return url


# ---------------------------------------------------------------- parsing
# MT Continuous Output frame:
#   STX(0x02) SWA SWB SWC <weight 6 chars> <tare 6 chars> CR [checksum]
# MT Continuous Extended adds extra fields after tare.
# Status bytes are 0x20-based bit fields. Motion = SWB bit 3 (0x08),
# negative = SWB bit 1 (0x02), net mode = SWB bit 0 (0x01),
# decimal places = SWA bits 0-2. Safety net: unchanged weight across
# >=3 frames / >=1s also counts as stable (see ScaleState).

def _num(field, dp=0):
    field = field.strip()
    if not field or not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", field):
        return None
    v = float(field)
    if "." not in field and dp:
        v = v / (10 ** dp)
    return v


def _result(kg, fmt, stable=True, tare=None, net=None, unit_hint=None):
    return {"kg_raw": kg, "tare_kg_raw": tare, "stable": bool(stable),
            "motion": not bool(stable), "net_mode": net, "format": fmt,
            "unit_hint": unit_hint}


def parse_mt_frame(data):
    """MT Continuous / Extended (IND570, Toledo continuous). Simulate-verified."""
    if len(data) < 5 or data[0] != 0x02:
        return None
    body = data[1:]
    if body.endswith(b"\r"):
        body = body[:-1]
    if len(body) < 9:  # 3 status + 6 weight minimum
        return None
    swa, swb, _swc = body[0], body[1], body[2]
    rest = body[3:].decode("ascii", "replace")
    dp = swa & 0x07
    if dp > 4:
        dp = 0
    weight = _num(rest[0:6], dp)
    if weight is None:
        return None
    tare = _num(rest[6:12], dp) if len(rest) >= 12 else None
    if swb & 0x02 and weight > 0:
        weight = -weight
    return {
        "kg_raw": weight, "tare_kg_raw": tare,
        "stable": not bool(swb & 0x08), "motion": bool(swb & 0x08),
        "net_mode": bool(swb & 0x01),
        "format": "mt-continuous-extended" if len(rest) > 12 else "mt-continuous",
    }


_UNIT = r"(kg|t|lb|lbs|g)"
_NUM = r"([+-]?\d+(?:\.\d+)?)"


def parse_ascii_line(line, protocol="auto"):
    """Parse one ASCII line. protocol only labels/tunes; auto tries all.

    Shapes (parser-only except SICS/generic, see module docstring):
      SICS        S S  12500.0 kg      / S D 12480 kg
      CAS/generic ST,GS,  12500 kg     / US,NT, 8500 kg
      Rice Lake   12500 kg G           /  8500 kg N  (M = motion on some)
      Avery       12500 kg             with ST/US or G/N markers, or
                  <status chars>12500kg style continuous text
      Toledo      MT frame (binary, parse_mt_frame) or plain number+unit
      Generic     any number with optional unit; US/motion = unstable
    """
    s = (line or "").strip().strip("\x02\x03")
    if not s:
        return None
    proto = (protocol or "auto").lower()

    # SICS
    m = re.match(r"^S\s+([SDI])\s+" + _NUM + r"\s*([a-zA-Z]*)", s)
    if m:
        return _result(float(m.group(2)), "sics", stable=(m.group(1) == "S"),
                       unit_hint=(m.group(3) or "").lower() or None)

    # CAS / generic ST,GS / US,NT
    m = re.match(r"^(ST|US|OL)\s*,\s*(GS|NT|TR)\s*,\s*" + _NUM + r"\s*" + _UNIT + r"?\b",
                 s, re.I)
    if m:
        fmt = "cas" if proto == "cas" else "ascii-st-gs"
        return _result(float(m.group(3)), fmt, stable=(m.group(1).upper() == "ST"),
                       net=(m.group(2).upper() == "NT"),
                       unit_hint=(m.group(4) or "").lower() or None)

    # Rice Lake style: number unit G/N, optional motion/stable marker
    m = re.match(r"^" + _NUM + r"\s*" + _UNIT + r"\s+([GN])\b(.*)$", s, re.I)
    if m:
        tail = m.group(4) or ""
        stable = not re.search(r"\b(M|motion|unstable)\b", tail, re.I)
        fmt = "rice-lake" if proto in ("rice-lake", "auto") else "ascii"
        return _result(float(m.group(1)), fmt, stable=stable,
                       net=(m.group(3).upper() == "N"),
                       unit_hint=m.group(2).lower())

    # Avery-style labelled: GROSS/NET 12500 kg, or WT: 12500 kg ST
    m = re.search(r"\b(GROSS|NET|WT|WEIGHT)\b[:\s]*" + _NUM + r"\s*" + _UNIT + r"?\b",
                  s, re.I)
    if m:
        stable = not re.search(r"\bUS\b|motion|unstable", s, re.I)
        fmt = "avery" if proto == "avery" else "ascii-labelled"
        return _result(float(m.group(2)), fmt, stable=stable,
                       net=(m.group(1).upper() == "NET"),
                       unit_hint=(m.group(3) or "").lower() or None)

    # Generic: first number with optional unit
    m = re.search(_NUM + r"\s*" + _UNIT + r"?\b", s, re.I)
    if not m:
        return None
    stable = not re.search(r"\bUS\b|motion|unstable", s, re.I)
    if re.match(r"^\s*ST\b", s, re.I):
        stable = True
    fmt = {"toledo": "toledo-ascii", "avery": "avery",
           "cas": "cas", "rice-lake": "rice-lake"}.get(proto, "ascii")
    return _result(float(m.group(1)), fmt, stable=stable,
                   unit_hint=(m.group(2) or "").lower() or None)


def to_kg(v, unit):
    if v is None:
        return None
    u = (unit or "kg").lower()
    if u == "t":
        return v * 1000.0
    if u in ("lb", "lbs"):
        return v * 0.45359237
    if u == "g":
        return v / 1000.0
    return v


class ScaleState:
    def __init__(self, unit="kg"):
        self.lock = threading.Lock()
        self.unit = unit
        self.kg = None
        self.tare_kg = None
        self.stable = False
        self.raw = ""
        self.ts = 0.0
        self.connected = False
        self.format = None
        self.transport = None
        self.error = None
        self._last_kg = None
        self._same_since = 0.0
        self._same_count = 0

    def update(self, parsed, raw_text):
        now = time.time()
        unit = parsed.get("unit_hint") or self.unit
        kg = round(to_kg(parsed["kg_raw"], unit), 2)
        tare = to_kg(parsed.get("tare_kg_raw"), unit)
        if tare is not None:
            tare = round(tare, 2)
        with self.lock:
            if kg == self._last_kg:
                self._same_count += 1
            else:
                self._last_kg = kg
                self._same_since = now
                self._same_count = 1
            repeat_stable = self._same_count >= 3 and (now - self._same_since) >= 1.0
            self.kg = kg
            self.tare_kg = tare
            self.stable = bool(parsed.get("stable")) or repeat_stable
            if parsed.get("motion") and not repeat_stable:
                self.stable = False
            self.raw = raw_text
            self.ts = now
            self.connected = True
            self.format = parsed.get("format")
            self.error = None

    def set_connected(self, on, error=None):
        with self.lock:
            self.connected = bool(on)
            if error is not None:
                self.error = error
            if not on:
                self.stable = False

    def snapshot(self):
        with self.lock:
            age = time.time() - self.ts if self.ts else None
            fresh = age is not None and age <= 3.0
            return {
                "kg": self.kg if fresh else None,
                "tare_kg": self.tare_kg if fresh else None,
                "stable": bool(self.stable and fresh),
                "unit": "kg",
                "raw": self.raw,
                "ts": self.ts or None,
                "age_s": round(age, 2) if age is not None else None,
                "connected": bool(self.connected and fresh),
                "format": self.format,
                "transport": self.transport,
                "error": self.error,
            }


class ScanState:
    """Last RFID/barcode scan (serial reader or GUI wedge test box)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.code = None
        self.ts = 0.0
        self.source = None
        self.error = None

    def update(self, code, source):
        with self.lock:
            self.code = code
            self.ts = time.time()
            self.source = source
            self.error = None

    def snapshot(self):
        with self.lock:
            return {"code": self.code, "ts": self.ts or None,
                    "source": self.source, "error": self.error}


def feed_bytes(state, buf, protocol="auto"):
    """Split a byte stream into MT frames / ASCII lines. Returns leftover."""
    while buf:
        if buf[0] == 0x02:  # STX: MT frame ends at CR (+optional checksum)
            idx = buf.find(b"\r")
            if idx == -1:
                return b"" if len(buf) > 128 else buf
            frame, rest = buf[:idx + 1], buf[idx + 1:]
            if rest and rest[0] != 0x02 and len(rest) >= 2 and rest[1] == 0x02:
                rest = rest[1:]  # checksum byte before next STX
            elif rest and len(rest) == 1 and rest[0] not in (0x02, 0x0A):
                parsed = parse_mt_frame(frame) or parse_ascii_line(
                    frame.decode("ascii", "replace"), protocol)
                if parsed:
                    state.update(parsed, frame.decode("ascii", "replace").strip())
                return rest
            parsed = parse_mt_frame(frame) or parse_ascii_line(
                frame.decode("ascii", "replace"), protocol)
            if parsed:
                state.update(parsed, frame.decode("ascii", "replace").strip())
            buf = rest
        else:
            m = re.search(rb"[\r\n]", buf)
            if not m:
                return b"" if len(buf) > 256 else buf
            line = buf[:m.start()].decode("ascii", "replace")
            buf = buf[m.end():]
            if line.strip():
                parsed = parse_ascii_line(line, protocol)
                if parsed:
                    state.update(parsed, line.strip())
    return buf


# ---------------------------------------------------------------- transports
def _decode_command(command):
    if not command:
        return b""
    return command.encode("ascii", "replace").decode("unicode_escape").encode("latin-1")


def run_listen(state, port, protocol="auto", stop=None):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(2)
    srv.settimeout(1)
    state.transport = "listen"
    print(f"[bridge] Scale LISTEN: indicator Print Client -> this PC TCP {port}")
    print("[bridge] IND570: Print Client server IP = this PC, "
          f"port = {port}, Continuous Output")
    while not (stop and stop.is_set()):
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        print(f"[bridge] Scale connected from {addr[0]}:{addr[1]}")
        state.set_connected(True)
        buf = b""
        try:
            conn.settimeout(30)
            while not (stop and stop.is_set()):
                data = conn.recv(4096)
                if not data:
                    break
                buf = feed_bytes(state, buf + data, protocol)
        except Exception as e:
            print(f"[bridge] Scale connection ended: {type(e).__name__}")
        finally:
            state.set_connected(False)
            try:
                conn.close()
            except Exception:
                pass
            print("[bridge] Scale disconnected - waiting again")
    srv.close()


def run_connect(state, host, port, command, protocol="auto", stop=None):
    state.transport = "connect"
    print(f"[bridge] Scale CONNECT (experimental on IND570 :1701): {host}:{port}")
    delay = 2
    while not (stop and stop.is_set()):
        try:
            with socket.create_connection((host, port), timeout=10) as conn:
                print("[bridge] Connected to scale indicator")
                state.set_connected(True)
                delay = 2
                if command:
                    conn.sendall(_decode_command(command))
                buf = b""
                conn.settimeout(30)
                while not (stop and stop.is_set()):
                    data = conn.recv(4096)
                    if not data:
                        break
                    buf = feed_bytes(state, buf + data, protocol)
        except Exception as e:
            state.set_connected(False, error=f"connect {host}:{port}: {type(e).__name__}")
            print(f"[bridge] Scale connect failed/ended: {type(e).__name__} "
                  f"- retry in {delay}s")
        if stop and stop.wait(delay):
            break
        if not stop:
            time.sleep(delay)
        delay = min(delay * 2, 30)


def _import_serial():
    try:
        import serial  # pyserial, optional
        return serial
    except Exception:
        return None


def run_serial_scale(state, scfg, stop=None):
    state.transport = "serial"
    serial = _import_serial()
    if serial is None:
        msg = ("pyserial not installed - serial COM scale unavailable. "
               "Double-click 'Install Optional Serial Support.bat' "
               "(needs internet once), or use Ethernet listen/connect.")
        print(f"[bridge] {msg}")
        state.set_connected(False, error=msg)
        return
    port, baud = scfg.get("serial_port", "COM3"), int(scfg.get("baudrate", 9600))
    protocol = scfg.get("protocol", "auto")
    delay = 2
    while not (stop and stop.is_set()):
        try:
            with serial.Serial(port, baud, bytesize=int(scfg.get("bytesize", 8)),
                               parity=str(scfg.get("parity", "N")),
                               stopbits=int(scfg.get("stopbits", 1)),
                               timeout=1) as ser:
                print(f"[bridge] Serial scale open: {port} @ {baud}")
                state.set_connected(True)
                delay = 2
                buf = b""
                while not (stop and stop.is_set()):
                    data = ser.read(4096)
                    if data:
                        buf = feed_bytes(state, buf + data, protocol)
        except Exception as e:
            state.set_connected(False, error=f"serial {port}: {type(e).__name__}")
            print(f"[bridge] Serial scale error ({type(e).__name__}) retry {delay}s")
        if stop and stop.wait(delay):
            break
        if not stop:
            time.sleep(delay)
        delay = min(delay * 2, 30)


def run_serial_rfid(scan, rcfg, stop=None):
    serial = _import_serial()
    if serial is None:
        scan.error = ("pyserial not installed - serial RFID unavailable. "
                      "Keyboard-wedge readers need no driver/software.")
        print(f"[bridge] {scan.error}")
        return
    port, baud = rcfg.get("serial_port", "COM4"), int(rcfg.get("baudrate", 9600))
    while not (stop and stop.is_set()):
        try:
            with serial.Serial(port, baud, timeout=1) as ser:
                print(f"[bridge] Serial RFID/barcode open: {port} @ {baud}")
                buf = b""
                while not (stop and stop.is_set()):
                    data = ser.read(1024)
                    if not data:
                        continue
                    buf += data
                    while b"\n" in buf or b"\r" in buf:
                        m = re.search(rb"[\r\n]", buf)
                        line = buf[:m.start()].decode("ascii", "replace").strip()
                        buf = buf[m.end():]
                        if line:
                            scan.update(line, f"serial:{port}")
        except Exception as e:
            scan.error = f"serial RFID {port}: {type(e).__name__}"
            print(f"[bridge] {scan.error}")
        if stop and stop.wait(5):
            break
        if not stop:
            time.sleep(5)


def run_simulate(state, stop=None):
    print("[bridge] SIMULATE: fake weights, no scale. Ctrl+C to stop.")
    state.transport = "simulate"
    state.set_connected(True)
    seq = [(0, True)] * 3 + [(12480, False), (12495, False), (12500, False)] \
        + [(12500, True)] * 6 + [(0, False), (0, True)] * 2
    i = 0
    while not (stop and stop.is_set()):
        kg, stable = seq[i % len(seq)]
        i += 1
        state.update({"kg_raw": float(kg), "tare_kg_raw": None,
                      "stable": stable, "motion": not stable,
                      "format": "simulate"}, f"SIM {kg} kg {'ST' if stable else 'US'}")
        if stop:
            if stop.wait(0.5):
                break
        else:
            time.sleep(0.5)


# ---------------------------------------------------------------- cameras
def find_camera(cfg, name):
    cams = cfg.get("cameras") or []
    if name:
        for c in cams:
            if c.get("name") == name:
                return c
        return None
    return cams[0] if cams else None


def fetch_snapshot(cam, timeout=8):
    """GET snapshot_url with basic/digest auth. Returns (bytes, ctype).
    Password is used only in the auth header/handler, never logged."""
    url = (cam.get("snapshot_url") or "").strip()
    if not url:
        raise ValueError("camera snapshot_url is empty in config.json")
    user, pw = cam.get("username") or "", cam.get("password") or ""
    # Credentials embedded in the URL are honoured but stripped from logs.
    p = urllib.parse.urlsplit(url)
    if p.username:
        user = urllib.parse.unquote(p.username)
        pw = urllib.parse.unquote(p.password or "")
        url = strip_url_userinfo(url)
    req = urllib.request.Request(url, headers={"User-Agent": "QuaysideDeviceBridge/1.0"})
    if user:
        token = base64.b64encode(f"{user}:{pw}".encode()).decode()
        req.add_header("Authorization", f"Basic {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(10 * 1024 * 1024), r.headers.get_content_type() or "image/jpeg"
    except urllib.error.HTTPError as e:
        if e.code != 401 or not user:
            raise
        # Digest (Hikvision/Dahua default on many models): retry properly.
        mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        mgr.add_password(None, url, user, pw)
        opener = urllib.request.build_opener(
            urllib.request.HTTPDigestAuthHandler(mgr),
            urllib.request.HTTPBasicAuthHandler(mgr))
        req2 = urllib.request.Request(url, headers={"User-Agent": "QuaysideDeviceBridge/1.0"})
        with opener.open(req2, timeout=timeout) as r:
            return r.read(10 * 1024 * 1024), r.headers.get_content_type() or "image/jpeg"


def ffmpeg_path(cfg):
    configured = (cfg.get("ffmpeg_path") or "").strip()
    if configured:
        return configured if os.path.exists(configured) else None
    return shutil.which("ffmpeg")


# ---------------------------------------------------------------- printer
def escpos_bytes(text, cut=True):
    body = (text or "").replace("\r\n", "\n").encode("cp437", "replace")
    out = b"\x1b@" + body  # ESC @ initialise
    if not body.endswith(b"\n"):
        out += b"\n"
    out += b"\n\n\n"
    if cut:
        out += b"\x1dV\x00"  # GS V full cut (ignored by printers without cutter)
    return out


def print_network(host, port, text, timeout=8):
    data = escpos_bytes(text)
    with socket.create_connection((host, int(port)), timeout=timeout) as s:
        s.sendall(data)
    return len(data)


# ---------------------------------------------------------------- HTTP / GUI
GUI_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Quayside Device Bridge</title>
<style>body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:24px;max-width:900px}
.card{border:1px solid #ccc;border-radius:10px;padding:16px;margin:14px 0}
label{display:block;margin:8px 0 2px;font-size:13px;color:#444}
input,select,textarea{width:100%;padding:8px;box-sizing:border-box}
button{padding:9px 16px;margin:8px 8px 0 0;cursor:pointer}
pre{background:#111;color:#d6ffd6;padding:12px;border-radius:8px;overflow:auto;max-height:300px}
img{max-width:100%;border:1px solid #ccc;border-radius:8px}.muted{color:#666;font-size:13px}</style>
</head><body>
<h1>Quayside Device Bridge <span class="muted">v__VERSION__</span></h1>
<p class="muted">This page is only on this PC (127.0.0.1). Keep the black
bridge window open while weighing / using cameras. Camera passwords are
never shown here; leave a password box blank to keep the saved one.</p>
<div class="card"><h2>Status</h2><pre id="status">loading...</pre>
<button onclick="refresh()">Refresh status</button>
<button onclick="snapshot()">Test camera snapshot</button>
<button onclick="printerTest()">Test printer</button>
<p><img id="cam" alt="Camera snapshot will appear here"></p></div>
<div class="card"><h2>RFID / barcode test (keyboard-wedge)</h2>
<p class="muted">Click the box, scan a card/barcode. Wedge readers type
like a keyboard + Enter - no driver needed.</p>
<input id="scan" placeholder="Scan here" autocomplete="off">
<pre id="scanout"></pre></div>
<div class="card"><h2>Config</h2><div id="form"></div>
<button onclick="save()">Save config</button>
<p class="muted" id="savemsg">After saving scale transport/port changes,
close and restart the bridge. Camera/printer changes apply immediately.</p></div>
<script>
let cfg=null;
async function j(u,o){const r=await fetch(u,o);return r.json()}
async function refresh(){document.getElementById('status').textContent=
 JSON.stringify(await j('/devices'),null,2)}
async function snapshot(){const n=(cfg.cameras[0]||{}).name||'gate1';
 document.getElementById('cam').src='/camera/snapshot?name='+encodeURIComponent(n)+'&t='+Date.now()}
async function printerTest(){alert(JSON.stringify(await j('/printer/test',{method:'POST'})))}
document.getElementById('scan').addEventListener('keydown',async e=>{
 if(e.key==='Enter'){const code=e.target.value.trim();e.target.value='';
  document.getElementById('scanout').textContent=JSON.stringify(
   await j('/rfid/scan',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({code})}),null,2);refresh()}});
function field(id,label,val,type){return `<label>${label}</label>
 <input id="${id}" type="${type||'text'}" value="${String(val??'').replace(/"/g,'&quot;')}">`}
async function load(){cfg=await j('/config');const s=cfg.scale,c=cfg.cameras[0]||{},p=cfg.printer;
 document.getElementById('form').innerHTML=
 field('transport','Scale transport: listen / connect / serial / off',s.transport)+
 field('protocol','Scale protocol: auto / mt / sics / toledo / avery / cas / rice-lake / generic',s.protocol)+
 field('listen','Listen port (IND570 Print Client -> this PC)',s.listen_port,'number')+
 field('chost','Connect host (indicator IP, connect mode)',s.connect_host)+
 field('cport','Connect port (IND570 1701 experimental)',s.connect_port,'number')+
 field('serial','Serial COM port (serial mode)',s.serial_port)+
 field('baud','Serial baud rate',s.baudrate,'number')+
 field('camname','Camera name',c.name)+
 field('snap','Camera snapshot URL',c.snapshot_url)+
 field('rtsp','Camera RTSP URL (stream, needs ffmpeg)',c.rtsp_url)+
 field('camuser','Camera username',c.username)+
 field('campw','Camera password (blank = keep saved)','','password')+
 field('printhost','Printer IP (ESC/POS network, port 9100)',p.host)+
 field('printport','Printer port',p.port,'number')+
 field('origins','Allowed Quayside site origins (comma separated)',(cfg.allowed_origins||[]).join(','));}
async function save(){const v=id=>document.getElementById(id).value.trim();
 const body={scale:{transport:v('transport'),protocol:v('protocol'),
  listen_port:+v('listen'),connect_host:v('chost'),connect_port:+v('cport'),
  serial_port:v('serial'),baudrate:+v('baud')},
  cameras:[{name:v('camname')||'gate1',snapshot_url:v('snap'),rtsp_url:v('rtsp'),
  username:v('camuser'),password:v('campw')}],
  printer:{enabled:!!v('printhost'),host:v('printhost'),port:+v('printport')||9100},
  allowed_origins:v('origins').split(',').map(x=>x.trim()).filter(Boolean)};
 const r=await j('/config',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify(body)});
 document.getElementById('savemsg').textContent=JSON.stringify(r);load();refresh()}
load();refresh();setInterval(refresh,3000);
</script></body></html>"""


class Bridge:
    """Holds live state so tests can build a bridge without main()."""

    def __init__(self, cfg, config_path=None):
        self.cfg = cfg
        self.config_path = config_path or CONFIG_PATH
        self.scale = ScaleState(unit=(cfg.get("scale") or {}).get("unit", "kg"))
        self.scan = ScanState()
        self.stop = threading.Event()

    def devices(self):
        cfg = self.cfg
        ff = ffmpeg_path(cfg)
        return {
            "ok": True, "bridge": "quayside-device-bridge", "version": VERSION,
            "scale": dict(self.scale.snapshot(),
                          transport=(cfg.get("scale") or {}).get("transport"),
                          protocol=(cfg.get("scale") or {}).get("protocol"),
                          serial_available=_import_serial() is not None),
            "cameras": [{"name": c.get("name"),
                         "snapshot_url": strip_url_userinfo(c.get("snapshot_url", "")),
                         "rtsp_url": strip_url_userinfo(c.get("rtsp_url", "")),
                         "username": c.get("username", ""),
                         "password_set": bool(c.get("password"))}
                        for c in cfg.get("cameras") or []],
            "camera_stream": {"ffmpeg_found": bool(ff),
                              "note": "RTSP->MJPEG via ffmpeg" if ff else
                              "snapshot-only: install ffmpeg for /camera/stream"},
            "printer": dict(cfg.get("printer") or {}),
            "rfid": dict(cfg.get("rfid") or {}, last=self.scan.snapshot(),
                         serial_available=_import_serial() is not None,
                         note="keyboard-wedge needs no driver"),
        }

    def start_workers(self, simulate=False):
        cfg, scfg = self.cfg, self.cfg.get("scale") or {}
        threads = []
        if simulate:
            t = threading.Thread(target=run_simulate, args=(self.scale, self.stop),
                                 daemon=True)
            t.start(); threads.append(t)
        elif scfg.get("enabled", True):
            transport = str(scfg.get("transport", "listen")).lower()
            protocol = scfg.get("protocol", "auto")
            if transport == "listen":
                t = threading.Thread(target=run_listen,
                                     args=(self.scale, int(scfg.get("listen_port", 15131)),
                                           protocol, self.stop), daemon=True)
            elif transport == "connect":
                t = threading.Thread(target=run_connect,
                                     args=(self.scale, scfg.get("connect_host", ""),
                                           int(scfg.get("connect_port", 1701)),
                                           scfg.get("connect_command", ""),
                                           protocol, self.stop), daemon=True)
            elif transport == "serial":
                t = threading.Thread(target=run_serial_scale,
                                     args=(self.scale, scfg, self.stop), daemon=True)
            else:
                t = None
                self.scale.transport = "off"
            if t:
                t.start(); threads.append(t)
        if str((cfg.get("rfid") or {}).get("mode", "")).lower() == "serial":
            t = threading.Thread(target=run_serial_rfid,
                                 args=(self.scan, cfg.get("rfid") or {}, self.stop),
                                 daemon=True)
            t.start(); threads.append(t)
        return threads


def make_http(bridge):
    """Handler factory. Accepts a Bridge (v1) or (state, cfg) (v32 compat)."""
    if not isinstance(bridge, Bridge):
        state, cfg = bridge, make_http._cfg  # pragma: no cover - compat shim
        bridge = Bridge(cfg)
        bridge.scale = state

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # never log URLs/headers (may carry camera credentials)

        # -- helpers -------------------------------------------------
        def _cors(self):
            allowed = bridge.cfg.get("allowed_origins") or []
            origin = self.headers.get("Origin", "")
            if origin and (origin in allowed or "*" in allowed):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            elif not origin:
                self.send_header("Access-Control-Allow-Origin", "*")
            # Chrome Private Network Access: public HTTPS -> localhost
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")

        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self._cors()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body_json(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 65536:
                raise ValueError("body too large")
            raw = self.rfile.read(n) if n else b"{}"
            return json.loads(raw.decode("utf-8", "replace") or "{}")

        def do_OPTIONS(self):
            self._send(204, {})

        # -- GET -----------------------------------------------------
        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(u.query)
            path = u.path.rstrip("/") or "/"
            try:
                if path == "/":
                    body = GUI_HTML.replace("__VERSION__", VERSION).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self._cors()
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif path == "/health":
                    snap = bridge.scale.snapshot()
                    self._send(200, {"ok": True, "bridge": "quayside-device-bridge",
                                     "version": VERSION,
                                     "connected": snap["connected"],
                                     "mode": (bridge.cfg.get("scale") or {}).get("transport")})
                elif path == "/weight":
                    self._send(200, bridge.scale.snapshot())
                elif path == "/devices":
                    self._send(200, bridge.devices())
                elif path == "/config":
                    self._send(200, redact_config(bridge.cfg))
                elif path == "/rfid/last":
                    self._send(200, bridge.scan.snapshot())
                elif path == "/camera/snapshot":
                    cam = find_camera(bridge.cfg, (q.get("name") or [""])[0])
                    if not cam:
                        return self._send(404, {"ok": False, "error": "camera not in config"})
                    data, ctype = fetch_snapshot(cam)
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Cache-Control", "no-store")
                    self._cors()
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif path == "/camera/stream":
                    self._stream((q.get("name") or [""])[0])
                else:
                    self._send(404, {"ok": False, "error":
                                     "use /, /health, /weight, /devices, "
                                     "/camera/snapshot, /camera/stream, "
                                     "/printer/print, /rfid/last"})
            except Exception as e:
                self._send(502, {"ok": False, "error": f"{type(e).__name__}: "
                                 "device request failed (check config/IP/auth)"})

        def _stream(self, name):
            cam = find_camera(bridge.cfg, name)
            if not cam:
                return self._send(404, {"ok": False, "error": "camera not in config"})
            ff = ffmpeg_path(bridge.cfg)
            rtsp = (cam.get("rtsp_url") or "").strip()
            if not ff:
                return self._send(501, {"ok": False, "error":
                                        "snapshot-only: ffmpeg not found on this PC. "
                                        "Install ffmpeg for RTSP stream, or use "
                                        "/camera/snapshot."})
            if not rtsp:
                return self._send(400, {"ok": False, "error": "rtsp_url empty in config"})
            # Inject credentials for ffmpeg only; never logged/returned.
            if cam.get("username") and "@" not in urllib.parse.urlsplit(rtsp).netloc:
                p = urllib.parse.urlsplit(rtsp)
                auth = (urllib.parse.quote(cam["username"], safe="") + ":" +
                        urllib.parse.quote(cam.get("password") or "", safe=""))
                rtsp = urllib.parse.urlunsplit(
                    (p.scheme, f"{auth}@{p.netloc}", p.path, p.query, ""))
            cmd = [ff, "-rtsp_transport", "tcp", "-i", rtsp, "-an",
                   "-f", "mpjpeg", "-q:v", "5", "-r", "5", "pipe:1"]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL)
            try:
                self.send_response(200)
                self.send_header("Content-Type",
                                 "multipart/x-mixed-replace; boundary=ffmpeg")
                self.send_header("Cache-Control", "no-store")
                self._cors()
                self.end_headers()
                while True:
                    chunk = proc.stdout.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                try:
                    proc.kill()
                except Exception:
                    pass

        # -- POST ----------------------------------------------------
        def do_POST(self):
            path = urllib.parse.urlsplit(self.path).path.rstrip("/") or "/"
            try:
                if path == "/printer/test":
                    pcfg = bridge.cfg.get("printer") or {}
                    n = print_network(pcfg.get("host", ""), pcfg.get("port", 9100),
                                      "Quayside Device Bridge\nPrinter test OK\n")
                    self._send(200, {"ok": True, "bytes": n,
                                     "printer": f"{pcfg.get('host')}:{pcfg.get('port', 9100)}"})
                elif path == "/printer/print":
                    data = self._body_json()
                    text = str(data.get("text") or "")
                    if not text:
                        return self._send(400, {"ok": False, "error": "text required"})
                    pcfg = bridge.cfg.get("printer") or {}
                    # Host/port from local config ONLY (no LAN print relay).
                    n = print_network(pcfg.get("host", ""), pcfg.get("port", 9100), text)
                    self._send(200, {"ok": True, "bytes": n})
                elif path == "/rfid/scan":
                    code = str(self._body_json().get("code") or "").strip()
                    if not code:
                        return self._send(400, {"ok": False, "error": "code required"})
                    bridge.scan.update(code[:256], "keyboard-wedge-gui")
                    self._send(200, {"ok": True, **bridge.scan.snapshot()})
                elif path == "/config":
                    self._save_config(self._body_json())
                else:
                    self._send(404, {"ok": False, "error": "unknown POST path"})
            except Exception as e:
                self._send(502, {"ok": False, "error": f"{type(e).__name__}: "
                                 "request failed (check device config/IP)"})

        def _save_config(self, incoming):
            if not isinstance(incoming, dict):
                return self._send(400, {"ok": False, "error": "JSON object required"})
            new = _deep_merge(bridge.cfg, incoming)
            # Password rule: blank/missing in the form = keep saved one,
            # matched by camera name. Passwords are never echoed back.
            old = {c.get("name"): c.get("password", "")
                   for c in bridge.cfg.get("cameras") or []}
            for cam in new.get("cameras") or []:
                if not cam.get("password"):
                    cam["password"] = old.get(cam.get("name"), "")
            # Keep flat v32 keys mirrored for older tooling.
            scfg = new.get("scale") or {}
            new["mode"] = scfg.get("transport", new.get("mode", "listen"))
            new["listen_port"] = scfg.get("listen_port", new.get("listen_port", 15131))
            new["connect_host"] = scfg.get("connect_host", new.get("connect_host", ""))
            new["connect_port"] = scfg.get("connect_port", new.get("connect_port", 1701))
            save_config(new, bridge.config_path)
            bridge.cfg = new
            self._send(200, {"ok": True,
                             "note": "saved. Restart bridge after scale "
                                     "transport/port changes."})

    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(description="Quayside Device Bridge")
    ap.add_argument("--simulate", action="store_true", help="fake weights for testing")
    ap.add_argument("--config", default=None,
                    help="config.json path (default: beside the .exe, "
                         "else %%ProgramData%%\\Quayside\\DeviceBridge)")
    ap.add_argument("--version", action="store_true", help="print version")
    args = ap.parse_args(argv)
    if args.version:
        print(f"Quayside Device Bridge v{VERSION}")
        return
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW(
                "Quayside Device Bridge - keep this window open")
        except Exception:
            pass
    config_path = resolve_config_path(args.config)
    first_run = not os.path.exists(config_path)
    cfg = load_config(config_path)
    if first_run:
        try:
            save_config(cfg, config_path)  # seed editable config.json
        except Exception as e:
            print(f"[bridge] could not create config ({type(e).__name__})")
    bridge = Bridge(cfg, config_path=config_path)
    port = int(cfg.get("http_port", 8787))
    try:
        http = ThreadingHTTPServer(("127.0.0.1", port), make_http(bridge))
    except OSError:
        # Single instance: port already bound = bridge already running.
        print(f"[bridge] Already running? Port {port} is in use.")
        print(f"[bridge] Open http://127.0.0.1:{port}/ - if that page "
              "loads, this second copy is not needed; closing it.")
        return
    threading.Thread(target=http.serve_forever, daemon=True).start()
    print(f"[bridge] Quayside Device Bridge v{VERSION}"
          + (" (simulate)" if args.simulate else ""))
    print(f"[bridge] Config file: {config_path}")
    print(f"[bridge] GUI/config:  http://127.0.0.1:{port}/")
    print(f"[bridge] Weight JSON: http://127.0.0.1:{port}/weight")
    print("[bridge] Keep this window open. Ctrl+C to stop.")
    bridge.start_workers(simulate=args.simulate)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\n[bridge] Stopped.")
        bridge.stop.set()
        http.shutdown()


if __name__ == "__main__":
    main()
