#!/usr/bin/env python3
"""Device Bridge tests: python test_device_bridge.py
Mock camera + mock printer included. No real device needed.
Parser-only protocols are synthetic-tested here, NOT device-tested.
"""
import base64
import json
import os
import socket
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import scale_bridge as b

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def mt(weight, tare="000000", swa=0x20, swb=0x20, swc=0x20, extra=b"", checksum=False):
    frame = bytes([0x02, swa, swb, swc]) + weight.encode() + tare.encode() + extra + b"\r"
    if checksum:
        frame += bytes([(-sum(frame)) & 0x7F or 0x01])
    return frame


# --- MT / IND570 (simulate-verified shape, real IND570 untested) ---
p = b.parse_mt_frame(mt(" 12500"))
check("mt stable", p and p["kg_raw"] == 12500 and p["stable"])
check("mt motion", b.parse_mt_frame(mt(" 12500", swb=0x28))["motion"])
check("mt negative", b.parse_mt_frame(mt("   120", swb=0x22))["kg_raw"] == -120)
check("mt decimal", abs(b.parse_mt_frame(mt("125005", swa=0x21))["kg_raw"] - 12500.5) < 1e-9)
p = b.parse_mt_frame(mt("  8500", tare="  4000", swb=0x21))
check("mt tare+net", p["tare_kg_raw"] == 4000 and p["net_mode"])
check("mt extended", b.parse_mt_frame(mt(" 12500", extra=b"EXTRA123"))["format"]
      == "mt-continuous-extended")
st = b.ScaleState()
b.feed_bytes(st, mt(" 10000", checksum=True) + mt(" 10000", checksum=True))
check("stream checksum", st.snapshot()["kg"] == 10000)
st = b.ScaleState()
f = mt("  7777")
buf = b.feed_bytes(st, f[:5])
b.feed_bytes(st, buf + f[5:])
check("stream split", st.snapshot()["kg"] == 7777)

# --- ASCII parsers (SICS/generic simulate-verified; rest parser-only) ---
check("sics stable", b.parse_ascii_line("S S      12500.0 kg")["stable"])
check("sics dynamic", b.parse_ascii_line("S D       12480 kg")["motion"])
p = b.parse_ascii_line("ST,GS,  12500 kg", "cas")
check("cas ST,GS", p["kg_raw"] == 12500 and p["stable"] and p["format"] == "cas")
check("cas US,NT unstable+net",
      (lambda p: not p["stable"] and p["net_mode"])(
          b.parse_ascii_line("US,NT,  8500 kg", "cas")))
p = b.parse_ascii_line("12500 kg G", "rice-lake")
check("rice-lake gross", p["kg_raw"] == 12500 and p["format"] == "rice-lake")
check("rice-lake net", b.parse_ascii_line("8500 kg N", "rice-lake")["net_mode"])
p = b.parse_ascii_line("GROSS 12500 kg", "avery")
check("avery labelled", p["kg_raw"] == 12500 and p["format"] == "avery")
check("toledo ascii", b.parse_ascii_line("12500 kg", "toledo")["format"] == "toledo-ascii")
check("generic ST", b.parse_ascii_line("ST,GS,  12500 kg")["stable"])
check("generic US", not b.parse_ascii_line("US,GS,  12480 kg")["stable"])
check("tonnes", b.to_kg(12.5, "t") == 12500)
check("lb", abs(b.to_kg(100, "lb") - 45.359) < 0.01)
st = b.ScaleState()
st.update({"kg_raw": 5000.0, "tare_kg_raw": None, "stable": True,
           "motion": False, "format": "test"}, "x")
st.ts -= 10
check("stale hides kg", st.snapshot()["kg"] is None)

# --- Mock camera (basic auth) + mock printer (TCP 9100 shape) ---
JPEG = b"\xff\xd8fake-jpeg\xff\xd9"


class CamHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        want = "Basic " + base64.b64encode(b"admin:testpw").decode()
        if self.headers.get("Authorization") != want:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="cam"')
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(JPEG)))
        self.end_headers()
        self.wfile.write(JPEG)


cam_srv = ThreadingHTTPServer(("127.0.0.1", 0), CamHandler)
threading.Thread(target=cam_srv.serve_forever, daemon=True).start()
cam_port = cam_srv.server_address[1]

printed = []
print_srv = socket.socket()
print_srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
print_srv.bind(("127.0.0.1", 0))
print_srv.listen(5)
print_port = print_srv.getsockname()[1]


def printer_loop():
    while True:
        try:
            conn, _ = print_srv.accept()
        except OSError:
            return
        with conn:
            data = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
            printed.append(data)


threading.Thread(target=printer_loop, daemon=True).start()

# --- Bridge HTTP endpoints ---
cfg = json.loads(json.dumps(b.DEFAULTS))
cfg["cameras"] = [{"name": "gate1",
                   "snapshot_url": f"http://127.0.0.1:{cam_port}/snap.jpg",
                   "rtsp_url": "rtsp://127.0.0.1:554/stream",
                   "username": "admin", "password": "testpw"}]
cfg["printer"] = {"enabled": True, "host": "127.0.0.1", "port": print_port}
cfg["ffmpeg_path"] = "/nonexistent/ffmpeg"  # force snapshot-only path
tmp = tempfile.mkdtemp()
cfg_path = os.path.join(tmp, "config.json")
bridge = b.Bridge(cfg, config_path=cfg_path)
bridge.scale.update({"kg_raw": 12500.0, "tare_kg_raw": None, "stable": True,
                     "motion": False, "format": "simulate"}, "SIM")
srv = ThreadingHTTPServer(("127.0.0.1", 0), b.make_http(bridge))
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"


def get(path, raw=False):
    with urllib.request.urlopen(base + path, timeout=5) as r:
        data = r.read()
        return data if raw else json.loads(data)


def post(path, obj=None):
    req = urllib.request.Request(
        base + path, data=json.dumps(obj or {}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


check("gui page", b"Quayside Device Bridge" in get("/", raw=True))
check("health", get("/health")["ok"] and get("/health")["connected"])
check("weight", get("/weight")["kg"] == 12500)
dev = get("/devices")
check("devices no password", "testpw" not in json.dumps(dev)
      and dev["cameras"][0]["password_set"] is True)
check("devices ffmpeg honest", dev["camera_stream"]["ffmpeg_found"] is False)
check("config redacted", "testpw" not in json.dumps(get("/config")))
check("snapshot proxy + basic auth", get("/camera/snapshot?name=gate1", raw=True) == JPEG)
try:
    get("/camera/snapshot?name=nope")
    check("snapshot unknown camera 404", False)
except urllib.error.HTTPError as e:
    check("snapshot unknown camera 404", e.code == 404)
try:
    get("/camera/stream?name=gate1")
    check("stream snapshot-only 501", False)
except urllib.error.HTTPError as e:
    check("stream snapshot-only 501", e.code == 501
          and b"snapshot-only" in e.read())
check("printer test", post("/printer/test")["ok"])
import time
time.sleep(0.3)
check("printer escpos bytes", printed and printed[-1].startswith(b"\x1b@")
      and b"Printer test OK" in printed[-1] and printed[-1].endswith(b"\x1dV\x00"))
check("printer print", post("/printer/print", {"text": "Gate Pass GP-1"})["ok"])
time.sleep(0.3)
check("printer text sent", b"Gate Pass GP-1" in printed[-1])
check("rfid wedge scan", post("/rfid/scan", {"code": "CARD-123"})["code"] == "CARD-123")
check("rfid last", get("/rfid/last")["code"] == "CARD-123")
# Config save: blank password keeps the saved one, never echoes it
r = post("/config", {"cameras": [{"name": "gate1",
                                  "snapshot_url": cfg["cameras"][0]["snapshot_url"],
                                  "rtsp_url": "", "username": "admin",
                                  "password": ""}]})
saved = json.load(open(cfg_path))
check("config save keeps password", r["ok"]
      and saved["cameras"][0]["password"] == "testpw")
check("snapshot still works after save",
      get("/camera/snapshot?name=gate1", raw=True) == JPEG)


# --- Mock camera (digest auth, Hikvision/Dahua style) ---
class DigestCam(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Digest") and "admin" in auth:
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(JPEG)))
            self.end_headers()
            self.wfile.write(JPEG)
        else:
            self.send_response(401)
            self.send_header("WWW-Authenticate",
                             'Digest realm="cam", nonce="abc123", qop="auth", algorithm=MD5')
            self.end_headers()


dcam = ThreadingHTTPServer(("127.0.0.1", 0), DigestCam)
threading.Thread(target=dcam.serve_forever, daemon=True).start()
data, _ = b.fetch_snapshot({"snapshot_url":
                            f"http://127.0.0.1:{dcam.server_address[1]}/snap",
                            "username": "admin", "password": "testpw"})
check("snapshot digest auth", data == JPEG)
dcam.shutdown()

# --- downloads.json manifest (in public repo root, one level up) ---
manifest = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "downloads.json")
if os.path.exists(manifest):
    m = json.load(open(manifest))
    check("manifest valid + urls", bool(m.get("downloads")) and all(
        d["url"].startswith(("https://github.com/Solve-it-IT/"
                             "quaysidetos-vm-production-release/",
                             "https://raw.githubusercontent.com/Solve-it-IT/"
                             "quaysidetos-vm-production-release/"))
        for d in m["downloads"])
        and any(d["id"] == "device-bridge"
                and d["file"].endswith(".zip")
                and d.get("requires_python") is False
                for d in m["downloads"]))
else:
    print("SKIP manifest (not in repo layout)")

srv.shutdown()
cam_srv.shutdown()
print_srv.close()
total = "all"
print(f"\n{'FAILED: ' + str(fails) if fails else 'ALL TESTS PASSED'}")
raise SystemExit(1 if fails else 0)
