@echo off
chcp 65001 >nul
rem Control Python chỉ chạy stdlib thiết lập; không được dùng thay runtime ML 3.11.
set "PELAB_BOOTSTRAP_PYTHON="
set "PELAB_CONTROL_PYTHON="
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
if defined PELAB_SETUP_PYTHON goto configured_control
if defined PELAB_PYTHON if exist "%PELAB_PYTHON%" set "PELAB_CONTROL_PYTHON=%PELAB_PYTHON%"
if defined PELAB_CONTROL_PYTHON goto control_found
for /f "delims=" %%P in ('py -3 -I -c "import sys; print(sys.executable)" 2^>nul') do if exist "%%P" set "PELAB_CONTROL_PYTHON=%%P"
if defined PELAB_CONTROL_PYTHON goto control_found
for /f "delims=" %%P in ('python -I -c "import sys; print(sys.executable)" 2^>nul') do if exist "%%P" set "PELAB_CONTROL_PYTHON=%%P"
goto control_found
:configured_control
if not exist "%PELAB_SETUP_PYTHON%" goto no_control
set "PELAB_CONTROL_PYTHON=%PELAB_SETUP_PYTHON%"
:control_found
if /i "%~1"=="--control" goto control_only
if defined PELAB_PYTHON if not exist "%PELAB_PYTHON%" goto missing_explicit
if not defined PELAB_CONTROL_PYTHON goto no_control
for /f "delims=" %%P in ('""%PELAB_CONTROL_PYTHON%" -m scripts.python_env --resolve"') do if exist "%%P" set "PELAB_BOOTSTRAP_PYTHON=%%P"
if defined PELAB_BOOTSTRAP_PYTHON exit /b 0
echo BLOCKED_ENVIRONMENT: Chưa có runtime 3.11 x64 đã xác minh. Dùng install-python311.cmd --installer với bộ cài cục bộ hoặc đặt PELAB_PYTHON.
exit /b 3
:control_only
if not defined PELAB_CONTROL_PYTHON goto no_control
exit /b 0
:missing_explicit
echo BLOCKED_ENVIRONMENT: PELAB_PYTHON không tồn tại. Giữ môi trường cũ và sửa đường dẫn, không fallback sang Python khác.
exit /b 3
:no_control
echo BLOCKED_ENVIRONMENT: Chưa có Python để chạy công cụ thiết lập stdlib. Cài full CPython 3.11 x64 trực tiếp từ bộ cài python.org hoặc Add-AppxPackage cho MSIX chính thức.
exit /b 3
