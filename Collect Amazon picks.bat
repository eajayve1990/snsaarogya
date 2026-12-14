@echo off
rem Double-click to collect Amazon product links you copy in your browser (see collect.py).
cd /d "%~dp0"
"F:\Development\Projects\Amazon-FBA\.venv\Scripts\python.exe" collect.py
echo.
pause
