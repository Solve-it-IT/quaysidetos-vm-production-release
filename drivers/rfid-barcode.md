# RFID / Barcode Readers

| Reader type | Driver | Quayside use |
|---|---|---|
| USB keyboard-wedge (most barcode + many RFID) | Usually none — Windows sees a keyboard (HID) | Click the Quayside field, scan; reader types code + Enter. Test box in Device Bridge GUI |
| Serial (RS-232) | COM port; USB-serial cable driver if applicable (serial-usb.md) | Device Bridge `rfid.mode: serial` + pyserial; last scan at `/rfid/last` |
| Vendor SDK / UHF reader | Vendor software from the reader maker only | Not built into the bridge — wedge/serial mode preferred |

Configure the reader (vendor manual/barcode sheet) to send an Enter
suffix, and the same code format your cards/tags use. If scans land
in the wrong field, the wedge is typing wherever focus is — click
the target field first.
