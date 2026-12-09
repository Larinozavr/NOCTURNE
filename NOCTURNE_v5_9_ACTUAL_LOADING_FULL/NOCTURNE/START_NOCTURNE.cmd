@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || goto :path_error
set "NOC_PY="
if exist ".venv\Scripts\python.exe" set "NOC_PY=.venv\Scripts\python.exe"
if defined NOC_PY goto :launch
if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\NOC_VENV\Scripts\python.exe" set "NOC_PY=%LOCALAPPDATA%\NOC_VENV\Scripts\python.exe"
if defined NOC_PY goto :launch
if defined TEMP if exist "%TEMP%\NOC_VENV\Scripts\python.exe" set "NOC_PY=%TEMP%\NOC_VENV\Scripts\python.exe"
if not defined NOC_PY goto :not_installed
:launch
if not exist "source\vampire_app.py" goto :missing_source
"%NOC_PY%" "source\vampire_app.py"
if errorlevel 1 goto :app_error
popd
exit /b 0
:not_installed
echo [ERROR] Python environment was not found.
echo Install dependencies with INSTALL_NOCTURNE.cmd or your existing installer.
goto :fail
:missing_source
echo [ERROR] source\vampire_app.py was not found.
echo Put this launcher next to the source folder.
goto :fail
:app_error
echo.
echo [ERROR] The application has exited with an error.
echo Please send the Python error message shown above.
goto :fail
:path_error
echo [ERROR] Cannot open the application folder.
:fail
pause
popd
exit /b 1
