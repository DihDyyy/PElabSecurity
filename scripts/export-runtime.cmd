@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
call scripts\venv-python.cmd
if errorlevel 1 exit /b %errorlevel%
"%PELAB_RUN_PYTHON%" -m research.cli export-runtime %*
exit /b %errorlevel%
