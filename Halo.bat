@echo off
rem Starts Halo with a double click on Windows, and installs it before if needed.
setlocal
cd /d "%~dp0"

call py -3.12 -c "" >nul 2>nul
if errorlevel 1 (
    echo Halo needs Python 3.12. Install it from https://www.python.org/downloads/
    echo and start Halo again.
    pause
    exit /b 1
)

rem Smart App Control blocks uv.exe, but not uv as a Python module.
call py -3.12 -m uv --version >nul 2>nul
if errorlevel 1 (
    echo Installing uv ...
    call py -3.12 -m pip install --user uv
)

rem --inexact keeps optional packages such as OpenVINO.
echo Checking the packages. The first time, this takes several minutes ...
call py -3.12 -m uv sync --frozen --inexact --no-dev
if not errorlevel 1 goto start

".venv\Scripts\python.exe" -c "import halo.app"
if errorlevel 1 (
    echo.
    echo Halo could not be installed. The first start needs internet.
    echo The messages above say what went wrong.
    pause
    exit /b 1
)
echo The packages could not be checked. Starting what is installed.

:start
rem Writes the shortcut with the icon of Halo. Halo also starts without it.
".venv\Scripts\python.exe" -m halo.tools.shortcut >nul 2>nul
".venv\Scripts\python.exe" -m halo
if errorlevel 1 (
    pause
    exit /b 1
)
