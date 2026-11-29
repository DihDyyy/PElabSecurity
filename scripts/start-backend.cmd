@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
set "PELAB_MODE=development"
set "HF_HUB_OFFLINE=1"
set "HF_HUB_DISABLE_TELEMETRY=1"
call scripts\venv-python.cmd
if errorlevel 1 exit /b %errorlevel%
"%PELAB_RUN_PYTHON%" -m research.cli serve --mode development
exit /b %errorlevel%
