@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
call scripts\bootstrap-python.cmd
if errorlevel 1 exit /b %errorlevel%
"%PELAB_BOOTSTRAP_PYTHON%" -m scripts.setup %*
exit /b %errorlevel%
