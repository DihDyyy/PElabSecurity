@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
call scripts\venv-python.cmd
if errorlevel 1 exit /b %errorlevel%
"%PELAB_RUN_PYTHON%" -m pytest %*
if errorlevel 1 exit /b %errorlevel%
cd frontend
call npm.cmd test
if errorlevel 1 exit /b %errorlevel%
call npm.cmd run build
exit /b %errorlevel%
