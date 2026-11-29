@echo off
chcp 65001 >nul
rem Gọi bằng CALL; chỉ đặt biến cho tiến trình script hiện tại, không sửa PATH.
if not defined PELAB_VENV set "PELAB_VENV=.venv"
set "PELAB_RUN_PYTHON=%PELAB_VENV%\Scripts\python.exe"
if not exist "%PELAB_RUN_PYTHON%" (
  echo Chưa có venv. Chạy scripts\setup.cmd dev hoặc runtime. Có thể chọn PELAB_VENV khác để giữ môi trường cũ.
  exit /b 3
)
"%PELAB_RUN_PYTHON%" -m scripts.python_env --venv "%PELAB_VENV%"
exit /b %errorlevel%
