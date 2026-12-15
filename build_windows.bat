@echo off
setlocal
cd /d "%~dp0"

set "PY=python"
where py >nul 2>nul && set "PY=py -3"

echo [1/4] Checking Python...
%PY% --version
if errorlevel 1 goto :fail

echo [2/4] Installing PyInstaller...
%PY% -m pip install -r requirements-build.txt
if errorlevel 1 goto :fail

echo [3/4] Running tests...
%PY% -m unittest discover -s tests -v
if errorlevel 1 goto :fail

echo [4/4] Building BootManager.exe...
%PY% -m PyInstaller --noconfirm --clean BootManager.spec
if errorlevel 1 goto :fail

echo.
echo Built dist\BootManager.exe
exit /b 0

:fail
echo.
echo Build failed. Nothing was changed on this PC.
exit /b 1
