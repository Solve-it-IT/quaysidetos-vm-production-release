@echo off
title Quayside Device Bridge
cd /d "%~dp0"
echo Starting Quayside Device Bridge...
echo Config page: http://127.0.0.1:8787/
echo Keep this window open while weighing / using cameras.
echo.
where python >nul 2>nul
if %errorlevel%==0 (
  python scale_bridge.py
) else (
  where py >nul 2>nul
  if %errorlevel%==0 (
    py scale_bridge.py
  ) else (
    echo Python 3 not found. Install it from https://www.python.org/downloads/
    echo Tick "Add python.exe to PATH" during install, then try again.
  )
)
echo.
echo Bridge stopped. Press any key to close.
pause >nul
