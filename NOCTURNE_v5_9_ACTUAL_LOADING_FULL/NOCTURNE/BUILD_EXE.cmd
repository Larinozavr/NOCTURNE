@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || goto :path_error
set "NOC_PY="
if exist ".venv\Scripts\python.exe" set "NOC_PY=.venv\Scripts\python.exe"
if not defined NOC_PY if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\NOC_VENV\Scripts\python.exe" set "NOC_PY=%LOCALAPPDATA%\NOC_VENV\Scripts\python.exe"
if not defined NOC_PY goto :not_installed
"%NOC_PY%" -m pip install pyinstaller
if errorlevel 1 goto :build_error
"%NOC_PY%" -m PyInstaller --noconfirm --clean --windowed --onefile --name NOCTURNE --paths "source" --add-data "Документация/Руководство оператора.md;help/Документация" --add-data "Документация/Скриншоты;help/Документация/Скриншоты" --add-data "source\templates;templates" --add-data "source\svg_layout.json;." --add-data "source\dxf_geometry.json;." --add-data "source\dxf_layout.json;." --add-data "Бункеры_V2.xlsx;." "source\vampire_app.py"
if errorlevel 1 goto :build_error
for %%F in (*.xlsx) do copy /Y "%%F" "dist\" >nul
echo [OK] Generated: dist\NOCTURNE.exe
pause
popd
exit /b 0
:not_installed
echo [ERROR] Python environment not found. Run INSTALL_NOCTURNE.cmd.
goto :fail
:build_error
echo [ERROR] Build failed. Read the message above.
goto :fail
:path_error
echo [ERROR] Cannot open application folder.
:fail
pause
popd
exit /b 1
