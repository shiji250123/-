@echo off
cd /d "%~dp0"
py -3 "%~dp0serve_dashboard.py"
if errorlevel 1 pause
