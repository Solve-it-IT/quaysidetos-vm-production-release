#!/usr/bin/env python3
"""Parser tests: python test_bridge.py"""
import scale_bridge as b

fails = []
count = [0]


def check(name, cond):
    count[0] += 1
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def mt(weight, tare="000000", swa=0x20, swb=0x20, swc=0x20, extra=b"", checksum=False):
    frame = bytes([0x02, swa, swb, swc]) + weight.encode() + tare.encode() + extra + b"\r"
    if checksum:
        frame += bytes([(-sum(frame)) & 0x7F or 0x01])
    return frame


# Stable gross 12,500 kg (no dp)
p = b.parse_mt_frame(mt(" 12500"))
check("mt stable weight", p and p["kg_raw"] == 12500 and p["stable"] and not p["motion"])

# Motion bit SWB 0x08
p = b.parse_mt_frame(mt(" 12500", swb=0x28))
check("mt motion", p and p["motion"] and not p["stable"])

# Negative (sign bit SWB 0x02)
p = b.parse_mt_frame(mt("   120", swb=0x22))
check("mt negative", p and p["kg_raw"] == -120)

# Decimal places SWA low bits = 1 -> 125005 means 12500.5
p = b.parse_mt_frame(mt("125005", swa=0x21))
check("mt decimal", p and abs(p["kg_raw"] - 12500.5) < 0.001)

# Tare present + net mode bit
p = b.parse_mt_frame(mt("  8500", tare="  4000", swb=0x21))
check("mt tare+net", p and p["kg_raw"] == 8500 and p["tare_kg_raw"] == 4000 and p["net_mode"])

# Extended frame (extra fields after tare)
p = b.parse_mt_frame(mt(" 12500", extra=b"EXTRA123"))
check("mt extended", p and p["kg_raw"] == 12500 and p["format"] == "mt-continuous-extended")

# Stream feed: checksum on, two frames back to back
st = b.ScaleState()
buf = b.feed_bytes(st, mt(" 10000", checksum=True) + mt(" 10000", checksum=True))
snap = st.snapshot()
check("stream checksum frames", snap["kg"] == 10000 and snap["connected"])

# Stream feed: frame split across packets
st = b.ScaleState()
f = mt("  7777")
buf = b.feed_bytes(st, f[:5])
buf = b.feed_bytes(st, buf + f[5:])
check("stream split frame", st.snapshot()["kg"] == 7777)

# SICS stable / dynamic
p = b.parse_ascii_line("S S      12500.0 kg")
check("sics stable", p and p["kg_raw"] == 12500.0 and p["stable"])
p = b.parse_ascii_line("S D       12480 kg")
check("sics dynamic", p and p["motion"] and not p["stable"])

# Generic ASCII
p = b.parse_ascii_line("ST,GS,  12500 kg")
check("ascii ST", p and p["kg_raw"] == 12500 and p["stable"])
p = b.parse_ascii_line("US,GS,  12480 kg")
check("ascii US", p and not p["stable"])

# Unit conversion
check("tonnes to kg", b.to_kg(12.5, "t") == 12500)
check("lb to kg", abs(b.to_kg(100, "lb") - 45.359) < 0.01)

# Stale snapshot hides weight
st = b.ScaleState()
st.update({"kg_raw": 5000.0, "tare_kg_raw": None, "stable": True,
           "motion": False, "format": "test"}, "x")
st.ts -= 10
snap = st.snapshot()
check("stale offline", snap["kg"] is None and not snap["connected"])

print(f"\n{count[0] - len(fails)}/{count[0]} passed" if not fails else f"\nFAILED: {fails}")
raise SystemExit(1 if fails else 0)
