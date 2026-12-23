@echo off
setlocal
cd /d "%~dp0"
set "APP_ARGS=--open"

if exist "%~dp0python\python.exe" (
  "%~dp0python\python.exe" server.py %APP_ARGS%
  exit /b %ERRORLEVEL%
)

if exist "%~dp0runtime\python.exe" (
  "%~dp0runtime\python.exe" server.py %APP_ARGS%
  exit /b %ERRORLEVEL%
)

if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" server.py %APP_ARGS%
  exit /b %ERRORLEVEL%
)

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  py -3 server.py %APP_ARGS%
  exit /b %ERRORLEVEL%
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python server.py %APP_ARGS%
  exit /b %ERRORLEVEL%
)

echo Python not found.
echo Put portable Python into ".\python\" or install Python 3.12+.
pause
