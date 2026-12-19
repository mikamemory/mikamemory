@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Run win\Install.cmd first.
    pause
    exit /b 1
)
if /i "%~1"=="--stop" goto shutdown
if /i "%~1"=="--url" goto url
if /i "%~1"=="--foreground" goto foreground
if not exist ".venv\Scripts\pythonw.exe" goto foreground
start "" ".venv\Scripts\pythonw.exe" -m ControlCenter --gui-errors web
exit /b %errorlevel%
:foreground
".venv\Scripts\python.exe" -m ControlCenter web
exit /b %errorlevel%
:url
".venv\Scripts\python.exe" -m ControlCenter web-url
exit /b %errorlevel%
:shutdown
".venv\Scripts\python.exe" -m ControlCenter shutdown
exit /b %errorlevel%
