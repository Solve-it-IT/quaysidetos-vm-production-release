# IP Cameras (gate / weighbridge photos)

No driver needed. The Device Bridge proxies the camera snapshot
(basic/digest auth) so Quayside in the browser can use it, and can
stream RTSP→MJPEG if ffmpeg (https://ffmpeg.org/) is on the PC.
Without ffmpeg: snapshot-only (enough for gate photos).

| Brand | Official site | Typical snapshot path (verify in manual) |
|---|---|---|
| Hikvision | https://www.hikvision.com/ | `/ISAPI/Streaming/channels/101/picture` |
| Dahua | https://www.dahuasecurity.com/ | `/cgi-bin/snapshot.cgi?channel=1` |
| ONVIF cameras | https://www.onvif.org/ | snapshot URI from the camera's ONVIF/web page |

Setup: give the camera a fixed IP → test its snapshot URL + login in
the browser first → put URL/username/password in the Device Bridge
GUI → **Test camera snapshot**. Vendor config tools (Hikvision SADP,
Dahua ConfigTool etc.) come from the vendor sites above — we do not
redistribute them. Change default camera passwords; keep cameras on
the terminal LAN, never port-forward them to the internet.
