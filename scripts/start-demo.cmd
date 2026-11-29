@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
set "PELAB_MODE=demo"
set "HF_HUB_OFFLINE=1"
set "HF_HUB_DISABLE_TELEMETRY=1"
if not exist "frontend\dist\index.html" (
  echo Chưa có frontend build. Chạy scripts\build.cmd trên máy phát triển.
  exit /b 3
)
call scripts\venv-python.cmd
if errorlevel 1 exit /b %errorlevel%
"%PELAB_RUN_PYTHON%" -m research.cli serve --mode demo
exit /b %errorlevel%
