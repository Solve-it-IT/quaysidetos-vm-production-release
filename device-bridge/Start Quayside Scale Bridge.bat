@echo off
title Quayside Device Bridge
cd /d "%~dp0"
echo Starting Quayside Device Bridge...
echo Config page: http://127.0.0.1:8787/
echo Keep this window open while weighing / using cameras.
echo.
if exist "QuaysideDeviceBridge.exe" (
  QuaysideDeviceBridge.exe %*
) else if exist "..\QuaysideDeviceBridge.exe" (
  "..\QuaysideDeviceBridge.exe" %*
) else (
  echo NOTE: QuaysideDeviceBridge.exe not found - developer mode, using Python.
  echo Customers: download the Windows zip / Setup from GitHub Releases;
  echo no Python install is needed with the .exe.
  where python >nul 2>nul
  if %errorlevel%==0 (
    python scale_bridge.py %*
  ) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
      py scale_bridge.py %*
    ) else (
      echo No .exe and no Python found. Download
      echo quayside-device-bridge-windows-v1.0.0.zip from GitHub Releases.
    )
  )
)
echo.
echo Bridge stopped. Press any key to close.
pause >nul
