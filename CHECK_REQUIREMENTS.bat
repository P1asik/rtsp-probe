@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo RTSP Probe - requirements check
echo.

set "ERR=0"

call :check_python
call :check_vlc
call :check_ffprobe
call :check_ffmpeg

echo.
if "%ERR%"=="0" (
  echo OK: dependencies are ready.
) else (
  echo Some dependencies are missing. Run INSTALL_WINDOWS.bat.
)
pause
exit /b %ERR%

:check_python
if exist "%~dp0python\python.exe" (
  "%~dp0python\python.exe" --version
  exit /b 0
)
if exist "%~dp0runtime\python.exe" (
  "%~dp0runtime\python.exe" --version
  exit /b 0
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 --version
  exit /b 0
)
where python >nul 2>nul
if not errorlevel 1 (
  python --version
  exit /b 0
)
echo Python: missing
set "ERR=1"
exit /b 0

:check_vlc
if exist "%~dp0bin\vlc.exe" (
  "%~dp0bin\vlc.exe" --version | findstr /B /C:"VLC"
  exit /b 0
)
if exist "%ProgramFiles%\VideoLAN\VLC\vlc.exe" (
  "%ProgramFiles%\VideoLAN\VLC\vlc.exe" --version | findstr /B /C:"VLC"
  exit /b 0
)
if exist "%ProgramFiles(x86)%\VideoLAN\VLC\vlc.exe" (
  "%ProgramFiles(x86)%\VideoLAN\VLC\vlc.exe" --version | findstr /B /C:"VLC"
  exit /b 0
)
call :check_vlc_registry
if "%VLC_OK%"=="1" exit /b 0
where vlc >nul 2>nul
if not errorlevel 1 (
  vlc --version | findstr /B /C:"VLC"
  exit /b 0
)
echo VLC: missing
set "ERR=1"
exit /b 0

:check_vlc_registry
set "VLC_OK="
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

:check_ffprobe
if exist "%~dp0bin\ffprobe.exe" (
  "%~dp0bin\ffprobe.exe" -version | findstr /B /C:"ffprobe version"
  exit /b 0
)
where ffprobe >nul 2>nul
if not errorlevel 1 (
  ffprobe -version | findstr /B /C:"ffprobe version"
  exit /b 0
)
echo ffprobe: missing
set "ERR=1"
exit /b 0


:check_ffmpeg
if exist "%~dp0bin\ffmpeg.exe" (
  "%~dp0bin\ffmpeg.exe" -version | findstr /B /C:"ffmpeg version"
  exit /b 0
)
where ffmpeg >nul 2>nul
if not errorlevel 1 (
  ffmpeg -version | findstr /B /C:"ffmpeg version"
  exit /b 0
)
echo FFmpeg: missing
set "ERR=1"
exit /b 0
