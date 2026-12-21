@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_CMD="
call :find_python
if defined PYTHON_CMD goto launch

echo Python 3.9 or newer with venv was not found. Python 3.12 is recommended.
where winget >nul 2>&1
if errorlevel 1 goto manual_install
choice /C YN /N /M "Install Python 3.12 using winget? [Y/N] "
if errorlevel 2 goto manual_install
winget install --id Python.Python.3.12 --exact --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto install_failed
call :find_python
if defined PYTHON_CMD goto launch
echo Python was installed but is not available in this terminal yet.
echo Close this window and run this file again.
pause
exit /b 1

:launch
echo Using %PYTHON_CMD%
%PYTHON_CMD% launch.py
if errorlevel 1 (
  echo Startup failed. See the error above.
  pause
  exit /b 1
)
exit /b 0

:manual_install
echo Install Python from https://www.python.org/downloads/windows/
echo Enable Add Python to PATH during installation, then run this file again.
pause
exit /b 1

:install_failed
echo Python installation failed. Install Python from python.org and try again.
pause
exit /b 1

:find_python
call :probe py -3
if defined PYTHON_CMD exit /b
call :probe python
if defined PYTHON_CMD exit /b
call :probe python3
if defined PYTHON_CMD exit /b
call :probe "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PYTHON_CMD exit /b
call :probe "%ProgramFiles%\Python312\python.exe"
exit /b

:probe
%* -c "import sys, venv, ensurepip; sys.exit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
if not errorlevel 1 set "PYTHON_CMD=%*"
exit /b
