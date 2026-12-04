@echo off
cd /d "%~dp0"
if not exist .venv-run\Scripts\python.exe (
  uv venv .venv-run --python 3.12
  if errorlevel 1 exit /b 1
)
uv pip install --python .venv-run\Scripts\python.exe --link-mode copy -e ".[test]"
if errorlevel 1 exit /b 1
cd frontend
call npm ci
if errorlevel 1 exit /b 1
call npm run build
