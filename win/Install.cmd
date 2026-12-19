@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
rem Optional explicit Python executable. Never use an unvalidated Store alias.
if not "%~1"=="" (
    set "MIKAMEMORY_PYTHON=%~1"
)
if defined MIKAMEMORY_PYTHON goto explicit
py -3.12 -c "import sys; assert sys.version_info >= (3,12)" >nul 2>nul
if not errorlevel 1 (
    py -3.12 -m venv .venv
    goto install
)
python -c "import sys; assert sys.version_info >= (3,12)" >nul 2>nul
if not errorlevel 1 (
    python -m venv .venv
    goto install
)
echo Python 3.12 or newer is required. Install Python or run Install.cmd with the full path to python.exe.
goto failed
:explicit
"%MIKAMEMORY_PYTHON%" -c "import sys; assert sys.version_info >= (3,12)" >nul 2>nul
if errorlevel 1 goto failed
"%MIKAMEMORY_PYTHON%" -m venv .venv
:install
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import mcp, uvicorn, httpx, pypdf, pypdfium2, PIL; import ControlCenter.WebAdapter; print('MikaMemory dependencies verified')"
if errorlevel 1 goto failed
echo Installation complete. Double-click MikaMemory.exe in the win folder.
pause
exit /b 0
:failed
echo Installation failed. See the messages above.
pause
exit /b 1
