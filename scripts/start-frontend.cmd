@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\frontend"
set "DO_NOT_TRACK=1"
if not exist "node_modules\vite\bin\vite.js" (
  echo Chưa cài frontend. Chạy scripts\setup.cmd dev từ thư mục gốc.
  exit /b 3
)
call npm.cmd run dev
exit /b %errorlevel%
