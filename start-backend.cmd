@echo off
cd /d "%~dp0"
.venv-run\Scripts\python.exe -m uvicorn bdr_assistant.app:app --host 127.0.0.1 --port 8080
