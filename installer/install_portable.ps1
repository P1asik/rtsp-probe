$ErrorActionPreference = "Stop"

$testMode = $env:RTSP_SETUP_TEST -eq "1"
$appDir = if ($testMode) {
  Join-Path $env:TEMP "RTSP_Probe_Setup_Test"
} else {
  Join-Path $env:LOCALAPPDATA "RTSP_Probe"
}
$payload = Join-Path $PSScriptRoot "payload.zip"

Add-Type -AssemblyName PresentationFramework

if (-not (Test-Path -LiteralPath $payload)) {
  [System.Windows.MessageBox]::Show("В установщике не найден payload.zip.", "RTSP Probe", "OK", "Error") | Out-Null
  exit 1
}

New-Item -ItemType Directory -Force -Path $appDir | Out-Null
Expand-Archive -LiteralPath $payload -DestinationPath $appDir -Force

if ($testMode) {
  Set-Content -LiteralPath (Join-Path $appDir "setup-test-ok.txt") -Value "ok" -Encoding ASCII
  exit 0
}

$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath("Desktop")
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
foreach ($folder in @($desktop, $startMenu)) {
  $shortcut = $shell.CreateShortcut((Join-Path $folder "RTSP Probe.lnk"))
  $shortcut.TargetPath = Join-Path $appDir "RTSP_Probe.vbs"
  $shortcut.WorkingDirectory = $appDir
  $shortcut.IconLocation = Join-Path $env:SystemRoot "System32\shell32.dll,177"
  $shortcut.Description = "Локальная диагностика RTSP, ping, портов, DNS и маршрута"
  $shortcut.Save()
}

function Find-Python {
  $candidates = @(
    (Join-Path $appDir "python\python.exe"),
    (Join-Path $appDir "runtime\python.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe")
  )
  foreach ($candidate in $candidates) {
    if (Test-Path -LiteralPath $candidate) { return $candidate }
  }
  foreach ($name in "py.exe", "python.exe") {
    $command = Get-Command $name -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
  }
  return $null
}

function Find-MediaTool([string]$name) {
  $candidates = @(
    (Join-Path $appDir "bin\$name.exe"),
    (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\$name.exe"),
    (Join-Path $env:ProgramFiles "ffmpeg\bin\$name.exe"),
    "C:\ffmpeg\bin\$name.exe"
  )
  foreach ($candidate in $candidates) {
    if (Test-Path -LiteralPath $candidate) { return $candidate }
  }
  $command = Get-Command "$name.exe" -ErrorAction SilentlyContinue
  if ($command) { return $command.Source }
  $packages = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
  if (Test-Path -LiteralPath $packages) {
    $match = Get-ChildItem -Path $packages -Filter "$name.exe" -File -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($match) { return $match.FullName }
  }
  return $null
}

function Find-Vlc {
  $candidates = @(
    (Join-Path $appDir "bin\vlc.exe"),
    (Join-Path $env:ProgramFiles "VideoLAN\VLC\vlc.exe"),
    (Join-Path ${env:ProgramFiles(x86)} "VideoLAN\VLC\vlc.exe")
  )
  $registryPaths = @(
    "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\vlc.exe",
    "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\vlc.exe",
    "HKCU:\SOFTWARE\VideoLAN\VLC",
    "HKLM:\SOFTWARE\VideoLAN\VLC",
    "HKLM:\SOFTWARE\WOW6432Node\VideoLAN\VLC"
  )
  foreach ($registryPath in $registryPaths) {
    if (-not (Test-Path $registryPath)) { continue }
    $item = Get-ItemProperty $registryPath -ErrorAction SilentlyContinue
    foreach ($value in @($item.'(default)', $item.Path, $item.InstallDir, $item.InstallLocation, $item.DisplayIcon)) {
      if (-not $value) { continue }
      $candidate = [string]$value
      $candidate = $candidate.Trim('"').Split(',')[0]
      if (Test-Path -LiteralPath $candidate -PathType Container) {
        $candidate = Join-Path $candidate "vlc.exe"
      }
      $candidates += $candidate
    }
  }
  $command = Get-Command "vlc.exe" -ErrorAction SilentlyContinue
  if ($command) { $candidates += $command.Source }
  foreach ($candidate in $candidates) {
    if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) { return $candidate }
  }
  return $null
}

$missing = @()
if (-not (Find-Python)) { $missing += @{ Id = "Python.Python.3.12"; Name = "Python 3.12" } }
if (-not (Find-MediaTool "ffprobe") -or -not (Find-MediaTool "ffmpeg")) { $missing += @{ Id = "Gyan.FFmpeg"; Name = "FFmpeg" } }
if (-not (Find-Vlc)) { $missing += @{ Id = "VideoLAN.VLC"; Name = "VLC" } }

if ($missing.Count -gt 0) {
  $winget = Get-Command "winget.exe" -ErrorAction SilentlyContinue
  if (-not $winget) {
    [System.Windows.MessageBox]::Show(
      "Файлы программы установлены, но отсутствуют зависимости: $($missing.Name -join ', ').`n`nУстановите Microsoft App Installer (winget) и запустите установщик снова.",
      "RTSP Probe",
      "OK",
      "Warning"
    ) | Out-Null
    exit 2
  }
  foreach ($item in $missing) {
    $arguments = @(
      "install", "--id", $item.Id, "-e",
      "--accept-package-agreements", "--accept-source-agreements",
      "--silent", "--disable-interactivity"
    )
    Start-Process -FilePath $winget.Source -ArgumentList $arguments -Wait
  }
}

$python = Find-Python
if (-not $python) {
  [System.Windows.MessageBox]::Show("Python не найден после установки. Перезапустите Windows и запустите RTSP Probe с ярлыка.", "RTSP Probe", "OK", "Warning") | Out-Null
  exit 3
}

Start-Process -FilePath $python -WorkingDirectory $appDir -ArgumentList @("server.py", "--open")
[System.Windows.MessageBox]::Show(
  "RTSP Probe установлен.`n`nЯрлык добавлен на рабочий стол. Программа откроется в браузере.",
  "RTSP Probe",
  "OK",
  "Information"
) | Out-Null
