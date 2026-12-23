$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Dist = Join-Path $Root "dist"
$BuildRoot = Join-Path $Root ".build\installer"
$Stage = Join-Path $BuildRoot "payload"
$PayloadZip = Join-Path $BuildRoot "payload.zip"
$SetupExe = Join-Path $Dist "RTSP_Probe_Setup.exe"
$SedPath = Join-Path $BuildRoot "setup.sed"
$InstallScript = Join-Path $Root "installer\install_portable.ps1"

function Assert-InRoot {
  param([string]$Path)
  $rootFull = [System.IO.Path]::GetFullPath($Root)
  $pathFull = [System.IO.Path]::GetFullPath($Path)
  if (-not $pathFull.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to touch path outside project: $pathFull"
  }
}

Assert-InRoot $Dist
Assert-InRoot $BuildRoot

if (-not (Test-Path -LiteralPath $InstallScript)) {
  throw "Missing installer script: $InstallScript"
}

if (Test-Path -LiteralPath $BuildRoot) {
  Remove-Item -LiteralPath $BuildRoot -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $Dist, $Stage | Out-Null

$requiredItems = @(
  "static",
  "assets",
  "server.py",
  "README.md",
  "README.en.md",
  "CHECK_REQUIREMENTS.bat",
  "INSTALL_WINDOWS.bat",
  "RTSP_Probe.bat",
  "RTSP_Probe.vbs",
  "start_rtsp_probe.bat",
  "stop_rtsp_probe.bat"
)

$optionalItems = @(
  "python",
  "runtime",
  "bin"
)

foreach ($item in $requiredItems) {
  $source = Join-Path $Root $item
  if (-not (Test-Path -LiteralPath $source)) {
    throw "Missing required item: $item"
  }
  $destination = Join-Path $Stage $item
  Copy-Item -LiteralPath $source -Destination $destination -Recurse -Force
}

foreach ($item in $optionalItems) {
  $source = Join-Path $Root $item
  if (Test-Path -LiteralPath $source) {
    $destination = Join-Path $Stage $item
    Copy-Item -LiteralPath $source -Destination $destination -Recurse -Force
  }
}

if (Test-Path -LiteralPath $PayloadZip) {
  Remove-Item -LiteralPath $PayloadZip -Force
}

$payloadItems = Get-ChildItem -LiteralPath $Stage -Force | ForEach-Object { $_.FullName }
Compress-Archive -LiteralPath $payloadItems -DestinationPath $PayloadZip -Force
Copy-Item -LiteralPath $InstallScript -Destination (Join-Path $BuildRoot "install_portable.ps1") -Force

if (Test-Path -LiteralPath $SetupExe) {
  Remove-Item -LiteralPath $SetupExe -Force
}

$iexpress = Join-Path $env:WINDIR "System32\iexpress.exe"
if (-not (Test-Path -LiteralPath $iexpress)) {
  throw "iexpress.exe was not found. This builder requires Windows IExpress."
}

$sed = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=0
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$SetupExe
FriendlyName=RTSP Probe Setup
AppLaunched=%INSTALL%
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles
[SourceFiles]
SourceFiles0=$BuildRoot\
[SourceFiles0]
%FILE0%=
%FILE1%=
[Strings]
INSTALL=powershell.exe -NoProfile -ExecutionPolicy Bypass -File install_portable.ps1
FILE0=install_portable.ps1
FILE1=payload.zip
"@

Set-Content -LiteralPath $SedPath -Value $sed -Encoding ASCII
& $iexpress /N /Q $SedPath

for ($i = 0; $i -lt 20 -and -not (Test-Path -LiteralPath $SetupExe); $i++) {
  Start-Sleep -Milliseconds 250
}

if (-not (Test-Path -LiteralPath $SetupExe)) {
  throw "Setup executable was not created: $SetupExe"
}

$sizeMb = [Math]::Round((Get-Item -LiteralPath $SetupExe).Length / 1MB, 2)
Write-Host "Created: $SetupExe ($sizeMb MB)"
