@echo off
title Quayside Device Bridge - SIMULATE
cd /d "%~dp0"
echo Fake weights for testing the app side. No real scale needed.
echo Open http://127.0.0.1:8787/weight - kg should change.
where python >nul 2>nul
if %errorlevel%==0 ( python scale_bridge.py --simulate ) else ( py scale_bridge.py --simulate )
pause >nul
