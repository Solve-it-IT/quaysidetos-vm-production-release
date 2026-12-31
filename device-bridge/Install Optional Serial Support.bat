rem NOTE: QuaysideDeviceBridge.exe already includes serial (pyserial) support.
rem This .bat is ONLY for developer mode running scale_bridge.py.
@echo off
title Quayside Device Bridge - optional serial support
cd /d "%~dp0"
echo This installs pyserial (needed ONLY for serial COM scale / RFID).
echo Ethernet IND570, camera snapshot and network printer do NOT need it.
echo Internet is needed once. Press Ctrl+C to cancel, or
pause
where python >nul 2>nul
if %errorlevel%==0 (
  python -m pip install -r requirements-optional.txt
) else (
  py -m pip install -r requirements-optional.txt
)
echo.
echo Done. Start the bridge again.
pause >nul
