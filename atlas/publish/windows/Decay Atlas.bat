@echo off
rem Opens the offline Decay Atlas in your web browser. Keep the small window open while you use the map;
rem close it to stop. Nothing is installed and nothing leaves this computer.
cd /d "%~dp0"
start "Decay Atlas (close this window to stop)" /min powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0serve.ps1"
