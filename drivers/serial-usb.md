# USB-Serial Drivers (scale / RFID cables)

A USB-to-RS232 cable needs its **chip** driver before Windows shows a
COM port. Check the cable/packaging or Device Manager hardware ID:

| Chip | Official vendor site |
|---|---|
| FTDI (FT232 etc.) | https://ftdichip.com/ — Drivers section |
| Prolific (PL2303 etc.) | https://www.prolific.com.tw/ — support/downloads |
| WCH CH340 / CH341 | https://www.wch-ic.com/ — downloads |
| Silicon Labs CP210x | https://www.silabs.com/ — USB-to-UART bridge drivers |

Steps (GUI): install driver → plug cable → Device Manager → Ports
(COM & LPT) → note `COMx` → Device Bridge GUI: transport `serial`,
that COM port, baud rate from the indicator manual (often 9600).
Also double-click **Install Optional Serial Support.bat** in the
Device Bridge folder once (pyserial).

Warnings: clone Prolific/FTDI chips may be rejected by the newest
official drivers — if so, use the driver disc/link from the cable
seller, or replace with a genuine FTDI cable (most reliable for
weighbridges). Never download drivers from random "driver updater"
sites.
