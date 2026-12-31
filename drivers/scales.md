# Weighbridge Indicators / Scales

No Windows driver for Ethernet indicators — the Device Bridge talks
to them directly. Serial indicators need a COM port
(see [serial-usb.md](serial-usb.md)) + optional pyserial.

| Indicator | Bridge setup | Vendor |
|---|---|---|
| Mettler Toledo IND570 (Ethernet) | transport `listen`, Print Client Continuous Output → PC:15131. Experimental: `connect` :1701 SICS | https://www.mt.com/ — IND570 manuals + **InSite** configuration software from Mettler Toledo |
| Mettler Toledo (serial/SICS) | transport `serial` or `connect`, protocol `sics` | https://www.mt.com/ |
| Avery Weigh-Tronix | `listen`/`connect`/`serial`, protocol `avery` or `auto` — **parser-only, verify raw frame** | https://www.averyweigh-tronix.com/ |
| CAS | protocol `cas` (ST,GS / US,NT) — **parser-only, verify** | https://www.cas-usa.com/ (or your regional CAS site) |
| Rice Lake | protocol `rice-lake` — **parser-only, verify** | https://www.ricelake.com/ |
| Toledo / other continuous | MT frame = `mt`; ASCII = `toledo`/`generic` — **parser-only, verify** | vendor site for your model |

Before live weighing: compare bridge `/weight` `kg` + `raw` with the
indicator display at zero, with a known load, and while moving
(stable flag). Parser-only means the frame shape is implemented and
synthetic-tested, not proven on that model.
