@echo off
setlocal
cd /d "%~dp0..\frontend"
call npm.cmd run build
exit /b %errorlevel%
