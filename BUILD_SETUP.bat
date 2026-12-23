@echo off
setlocal
cd /d "%~dp0"

echo ===============================================
echo RTSP Probe - setup builder
echo ===============================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\build_setup.ps1"
set "ERR=%ERRORLEVEL%"

echo.
if "%ERR%"=="0" (
  echo Ready: dist\RTSP_Probe_Setup.exe
) else (
  echo Build failed. Error code: %ERR%
)
pause
exit /b %ERR%
