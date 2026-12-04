@echo off
cd /d "%~dp0"
.venv-run\Scripts\python.exe -m pytest -q
if errorlevel 1 exit /b 1
.venv-run\Scripts\python.exe scripts\run_evals.py
