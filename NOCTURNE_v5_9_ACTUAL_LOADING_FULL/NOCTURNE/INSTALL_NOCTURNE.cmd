@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || goto :path_error
set "NOC_ENV=%LOCALAPPDATA%\NOC_VENV"
if not defined LOCALAPPDATA set "NOC_ENV=%TEMP%\NOC_VENV"
set "NOC_PY=%NOC_ENV%\Scripts\python.exe"
echo.
echo ==============================================
echo NOCTURNE - installer with short Python path
echo ==============================================
echo.
echo Environment: "%NOC_ENV%"
if exist "%NOC_PY%" goto :packages
echo [1/3] Creating Python environment...
py -3 -m venv "%NOC_ENV%"
if not errorlevel 1 goto :packages
echo [INFO] Python launcher failed; trying python command...
python -m venv "%NOC_ENV%"
if errorlevel 1 goto :python_error
:packages
echo [2/3] Installing dependencies...
"%NOC_PY%" -m pip install --disable-pip-version-check --prefer-binary -r "requirements.txt"
if errorlevel 1 goto :pip_error
echo [3/3] Checking Qt and PDF modules...
"%NOC_PY%" -c "from PySide6.QtWidgets import QApplication; import fitz; print('PySide6 and PyMuPDF: OK')"
if errorlevel 1 goto :pip_error
echo.
echo [OK] Installation finished. Run START_NOCTURNE.cmd
pause
popd
exit /b 0
:python_error
echo [ERROR] Python 3.11+ is required. Check Python installation.
goto :fail
:pip_error
echo [ERROR] Dependency installation failed. See lines above.
goto :fail
:path_error
echo [ERROR] Cannot open the application folder.
:fail
pause
popd
exit /b 1
