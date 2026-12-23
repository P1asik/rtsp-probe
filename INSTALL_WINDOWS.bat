@echo off
setlocal
cd /d "%~dp0"

echo ===============================================
echo RTSP Probe - Windows dependency installer
echo ===============================================
echo.
echo This script checks Python 3.12+ and FFmpeg/ffprobe.
echo If they are missing, it tries to install them through winget.
echo.

call :check_python
call :check_ffprobe
call :check_vlc

if "%PY_OK%"=="1" if "%FF_OK%"=="1" if "%VLC_OK%"=="1" (
  echo All dependencies are ready.
  echo You can run RTSP_Probe.bat or RTSP_Probe.vbs.
  pause
  exit /b 0
)

where winget >nul 2>nul
if not %ERRORLEVEL%==0 (
  echo winget was not found.
  echo Install Python 3.12+ and FFmpeg manually, then run this script again.
  echo.
  echo Python: https://www.python.org/downloads/windows/
  echo FFmpeg: https://www.gyan.dev/ffmpeg/builds/
  pause
  exit /b 1
)

if not "%PY_OK%"=="1" (
  echo Installing Python 3.12 through winget...
  winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
)

if not "%FF_OK%"=="1" (
  echo Installing FFmpeg through winget...
  winget install --id Gyan.FFmpeg -e --accept-package-agreements --accept-source-agreements
)

if not "%VLC_OK%"=="1" (
  echo Installing VLC through winget...
  winget install --id VideoLAN.VLC -e --accept-package-agreements --accept-source-agreements
)

echo.
echo Re-checking dependencies...
set "PY_OK="
set "FF_OK="
set "VLC_OK="
call :check_python
call :check_ffprobe
call :check_vlc

if "%PY_OK%"=="1" if "%FF_OK%"=="1" if "%VLC_OK%"=="1" (
  echo.
  echo Ready. Now run RTSP_Probe.bat or RTSP_Probe.vbs.
  pause
  exit /b 0
)

echo.
echo Something is still missing. Restart the terminal or PC and run INSTALL_WINDOWS.bat again.
pause
exit /b 1

:check_python
if exist "%~dp0python\python.exe" (
  set "PY_OK=1"
  echo Python: local portable Python found.
  exit /b 0
)
if exist "%~dp0runtime\python.exe" (
  set "PY_OK=1"
  echo Python: local runtime Python found.
  exit /b 0
)
where py >nul 2>nul
if %ERRORLEVEL%==0 (
  set "PY_OK=1"
  echo Python: system py launcher found.
  exit /b 0
)
where python >nul 2>nul
if %ERRORLEVEL%==0 (
  set "PY_OK=1"
  echo Python: system python found.
  exit /b 0
)
echo Python: missing.
exit /b 0

:check_ffprobe
if exist "%~dp0bin\ffprobe.exe" (
  set "FF_OK=1"
  echo FFprobe: local bin\ffprobe.exe found.
  exit /b 0
)
where ffprobe >nul 2>nul
if %ERRORLEVEL%==0 (
  set "FF_OK=1"
  echo FFprobe: system ffprobe found.
  exit /b 0
)
echo FFprobe: missing.
exit /b 0


:check_vlc
if exist "%~dp0bin\vlc.exe" (
  set "VLC_OK=1"
  echo VLC: local bin\vlc.exe found.
  exit /b 0
)
if exist "%ProgramFiles%\VideoLAN\VLC\vlc.exe" (
  set "VLC_OK=1"
  echo VLC: installed in Program Files.
  exit /b 0
)
if exist "%ProgramFiles(x86)%\VideoLAN\VLC\vlc.exe" (
  set "VLC_OK=1"
  echo VLC: installed in Program Files x86.
  exit /b 0
)
call :check_vlc_registry
if "%VLC_OK%"=="1" exit /b 0
where vlc >nul 2>nul
if %ERRORLEVEL%==0 (
  set "VLC_OK=1"
  echo VLC: system vlc found.
  exit /b 0
)
echo VLC: missing.
exit /b 0

:check_vlc_registry
for %%K in (
  "HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\vlc.exe"
  "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\vlc.exe"
  "HKCU\SOFTWARE\VideoLAN\VLC"
  "HKLM\SOFTWARE\VideoLAN\VLC"
  "HKLM\SOFTWARE\WOW6432Node\VideoLAN\VLC"
) do (
  reg query %%K >nul 2>nul
  if not errorlevel 1 (
    set "VLC_OK=1"
    echo VLC: found in registry.
    exit /b 0
  )
)
exit /b 0
