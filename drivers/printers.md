# ESC/POS Ticket / Gate-Pass Printers

| Connection | What you need |
|---|---|
| Network (Ethernet, port 9100) | Nothing extra — set printer IP in Device Bridge GUI, **Test printer** |
| USB only | Vendor Windows driver + browser/Windows printing; bridge does not print USB directly. Or use a network print server |
| Serial | COM port (see serial-usb.md); not currently a bridge print target — ask support |

Official vendor sites (drivers, utilities, manuals):
- Epson POS: https://epson.com/ (support section, TM series)
- Star Micronics: https://www.starmicronics.com/
- Xprinter / other ESC/POS: use the seller/vendor site for your exact
  model; most accept raw ESC/POS on :9100 in network mode.

Give network printers a fixed IP. If the test print is garbled,
check the printer is in ESC/POS (not page/Windows-only) mode in its
vendor utility.
