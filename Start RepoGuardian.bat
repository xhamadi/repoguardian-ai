@echo off
rem Double-click to run RepoGuardian from this folder (needs Python 3.12+ installed; no exe required).
rem Not yet run on Windows. First launch installs dependencies and needs internet access to PyPI.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up RepoGuardian AI ...
  powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\setup.ps1" -SkipDev
  if errorlevel 1 (
    echo.
    echo Setup failed. See the messages above.
    pause
    exit /b 1
  )
)
cd backend
"..\.venv\Scripts\python.exe" -m repoguardian.launcher
if errorlevel 1 pause
