<#
.SYNOPSIS
  Builds RepoGuardian.exe (PyInstaller, one folder) and, if Inno Setup is installed, a one-file Windows installer.
.DESCRIPTION
  Output:
    dist\RepoGuardian\RepoGuardian.exe              portable build; copy the whole folder anywhere
    dist\RepoGuardian-AI-Setup-<version>.exe        installer (per-user, no administrator rights)  [needs Inno Setup 6]
  The build needs Python 3.12+ and internet access to PyPI. The finished exe does NOT need Python.
  It bundles the UI and Ruff. It does NOT bundle Bandit (scans report it as unavailable) or Ollama (optional, separate).
  A smoke test runs the freshly built exe and checks that it serves the UI and finds the bundled Ruff. If it fails,
  this script stops with an error instead of leaving you a broken exe.
  Run for one process only if scripts are blocked:
      powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-exe.ps1
  STATUS: written on Linux; NEVER RUN on Windows. The launcher it packages was tested on Linux only.
#>
[CmdletBinding()]
param(
  [switch]$SkipInstaller,
  [switch]$SkipSmokeTest
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $root '.venv\Scripts\python.exe'
$dist = Join-Path $root 'dist'
$work = Join-Path $root 'build\pyinstaller'

if (-not (Test-Path $venvPython)) {
  Write-Host 'No virtual environment yet; running setup first ...'
  & (Join-Path $PSScriptRoot 'setup.ps1') -SkipDev
}
$version = (Select-String -Path (Join-Path $root 'backend\repoguardian\__init__.py') -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value

Write-Host 'Installing build tools (pyinstaller) ...'
& $venvPython -m pip install --upgrade pyinstaller
if ($LASTEXITCODE -ne 0) { Write-Error 'Could not install PyInstaller.' }

$ruff = Join-Path $root '.venv\Scripts\ruff.exe'
if (-not (Test-Path $ruff)) { Write-Error "ruff.exe not found at $ruff. Re-run scripts\setup.ps1." }

Write-Host "Building RepoGuardian $version ..."
Remove-Item -Recurse -Force (Join-Path $dist 'RepoGuardian') -ErrorAction SilentlyContinue
& $venvPython -m PyInstaller --noconfirm --clean --onedir --console --name RepoGuardian `
  --distpath $dist --workpath $work --specpath $work `
  --paths (Join-Path $root 'backend') `
  --add-data "$(Join-Path $root 'frontend');frontend" `
  --add-data "$(Join-Path $root 'backend\repoguardian\storage\migrations');repoguardian\storage\migrations" `
  --add-binary "$ruff;bin" `
  --collect-submodules uvicorn --collect-submodules anyio --collect-submodules repoguardian `
  --hidden-import python_multipart --hidden-import multipart `
  (Join-Path $root 'backend\repoguardian\launcher.py')
if ($LASTEXITCODE -ne 0) { Write-Error 'PyInstaller failed.' }

$exe = Join-Path $dist 'RepoGuardian\RepoGuardian.exe'
if (-not (Test-Path $exe)) { Write-Error "Build finished but $exe is missing." }

if (-not $SkipSmokeTest) {
  Write-Host 'Smoke-testing the built exe ...'
  $port = 8791
  $tmpData = Join-Path ([IO.Path]::GetTempPath()) ("rg-smoke-" + [Guid]::NewGuid().ToString('N'))
  $env:REPOGUARDIAN_DATA_DIR = $tmpData
  $proc = Start-Process -FilePath $exe -ArgumentList @('--no-browser', '--port', $port) -PassThru -WindowStyle Hidden
  Remove-Item Env:\REPOGUARDIAN_DATA_DIR
  try {
    $ready = $false
    for ($i = 0; $i -lt 120 -and -not $ready; $i++) {
      if ($proc.HasExited) { Write-Error "The built exe exited early (code $($proc.ExitCode)). Run it from a terminal to see the error: $exe" }
      try { Invoke-RestMethod "http://127.0.0.1:$port/api/v1/health" -TimeoutSec 2 | Out-Null; $ready = $true } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) { Write-Error 'The built exe did not start serving within 60 seconds.' }
    $page = Invoke-WebRequest "http://127.0.0.1:$port/" -UseBasicParsing -TimeoutSec 10
    if ($page.Content -notmatch 'RepoGuardian AI') { Write-Error 'The exe is running but does not serve the web UI (frontend not bundled?).' }
    $status = Invoke-RestMethod "http://127.0.0.1:$port/api/v1/system/status" -TimeoutSec 60
    $ruffStatus = $status.analyzers | Where-Object { $_.name -eq 'ruff' }
    if (-not $ruffStatus -or -not $ruffStatus.available) { Write-Error 'The bundled Ruff was not found by the exe, so scans would not work.' }
    Write-Host "Smoke test passed (UI served, Ruff $($ruffStatus.version) available)." -ForegroundColor Green
  } finally {
    if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
    Remove-Item -Recurse -Force $tmpData -ErrorAction SilentlyContinue
  }
}

if (-not $SkipInstaller) {
  $iscc = @(
    (Get-Command iscc -ErrorAction SilentlyContinue).Source,
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
  ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
  if ($iscc) {
    Write-Host 'Building the installer ...'
    & $iscc "/DAppVersion=$version" (Join-Path $root 'installer\RepoGuardian.iss')
    if ($LASTEXITCODE -ne 0) { Write-Error 'Inno Setup failed.' }
    Write-Host "Installer: $(Join-Path $dist "RepoGuardian-AI-Setup-$version.exe")" -ForegroundColor Green
  } else {
    Write-Host 'Inno Setup 6 was not found, so no installer was built. Install it (winget install JRSoftware.InnoSetup) and re-run, or just use the portable folder.' -ForegroundColor Yellow
  }
}
Write-Host "`nPortable build: $exe  (double-click it; close its window to stop RepoGuardian)"
