rem NOTE: with QuaysideDeviceBridge-Setup.exe, tick "Start automatically"
rem in the installer instead. This .bat is for the portable zip / .py.
@echo off
title Quayside Device Bridge - auto-start
cd /d "%~dp0"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
> "%STARTUP%\Quayside Device Bridge.bat" echo @echo off
>> "%STARTUP%\Quayside Device Bridge.bat" echo cd /d "%~dp0"
>> "%STARTUP%\Quayside Device Bridge.bat" echo start "Quayside Device Bridge" /min cmd /c "Start Quayside Device Bridge.bat"
echo Auto-start installed: bridge starts (minimised) when Windows logs in.
echo To remove: delete "Quayside Device Bridge.bat" from shell:startup
pause >nul
