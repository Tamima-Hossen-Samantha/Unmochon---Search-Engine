@echo off
rem Once on a new computer: Python packages, search index, PDFs and settings (scripts\setup.py). See README.md.
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv 2>nul
if not exist .venv\Scripts\python.exe py -3.11 -m venv .venv 2>nul
if not exist .venv\Scripts\python.exe python -m venv .venv
if not exist .venv\Scripts\python.exe (
  echo STOP: Python was not found. Install Python 3.12 from python.org, then start setup.bat again.
  pause
  exit /b 1
)
.venv\Scripts\python.exe scripts\setup.py
pause
