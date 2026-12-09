@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "NOC_PY="
if exist ".venv\Scripts\python.exe" set "NOC_PY=.venv\Scripts\python.exe"
if not defined NOC_PY if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\NOC_VENV\Scripts\python.exe" set "NOC_PY=%LOCALAPPDATA%\NOC_VENV\Scripts\python.exe"
if not defined NOC_PY set "NOC_PY=python"
"%NOC_PY%" "REPAIR_NAMES.py"
echo.
pause
popd
