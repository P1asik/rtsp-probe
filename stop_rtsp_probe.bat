@echo off
setlocal
cd /d "%~dp0"
if not exist ".rtsp_probe.pid" (
  echo RTSP Probe is not running or the PID file is missing.
  exit /b 0
)
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $n=[int](Get-Content -LiteralPath '.rtsp_probe.pid' -Raw); $proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+$n); if ($proc -and $proc.Name -match '^python(w)?[.]exe$' -and $proc.CommandLine -match 'server[.]py') { Stop-Process -Id $n; Write-Host 'RTSP Probe stopped.' } elseif ($proc) { Write-Error 'PID does not match RTSP Probe.' }"
if errorlevel 1 exit /b 1
del ".rtsp_probe.pid" >nul 2>nul
