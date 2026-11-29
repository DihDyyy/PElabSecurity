@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
call scripts\bootstrap-python.cmd --control
if errorlevel 1 exit /b %errorlevel%
"%PELAB_CONTROL_PYTHON%" -m scripts.runtime311 %*
exit /b %errorlevel%
