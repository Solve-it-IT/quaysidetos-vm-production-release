# Quayside TOS — Device Drivers Guide

We do **not** redistribute vendor drivers here (licensing + they go
stale). This folder tells you which official driver each device needs
and where the vendor publishes it. Download only from the vendor site,
match your exact model + Windows version, and prefer the driver that
came with the device if the vendor page is unclear.

| Your device | Guide | Driver usually needed? |
|---|---|---|
| USB-serial scale/RFID cable (FTDI, Prolific, CH340) | [serial-usb.md](serial-usb.md) | Yes — chip vendor driver, then a COM port appears |
| RS-232 scale straight to PC COM port | [scales.md](scales.md) | No |
| Mettler Toledo IND570 Ethernet | [scales.md](scales.md) | No — network + Device Bridge |
| Avery / CAS / Rice Lake / Toledo indicator | [scales.md](scales.md) | No (Ethernet/serial + Device Bridge) |
| Hikvision / Dahua / ONVIF IP camera | [cameras.md](cameras.md) | No — snapshot/RTSP via Device Bridge |
| Epson / Star ESC/POS printer (network) | [printers.md](printers.md) | No for bridge printing (:9100); vendor driver for Windows printing |
| ESC/POS printer (USB only) | [printers.md](printers.md) | Yes — vendor Windows driver |
| RFID / barcode keyboard-wedge (USB) | [rfid-barcode.md](rfid-barcode.md) | Usually no (HID keyboard) |
| RFID / barcode serial | [rfid-barcode.md](rfid-barcode.md) | Serial cable driver if USB-serial |

Rule of thumb: if Windows Device Manager shows the device with a
yellow warning, install the chip/vendor driver first, note the COM
port number, then configure the Device Bridge GUI
(http://127.0.0.1:8787/).
