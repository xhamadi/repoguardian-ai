<#
.SYNOPSIS
  One-time setup for RepoGuardian AI on Windows 10/11 (no Docker, WSL or admin rights needed).
.DESCRIPTION
  Creates a virtual environment in .venv, installs the Python dependencies, applies database migrations and
  prints a health report. It does NOT change system-wide settings (execution policy, PATH, registry, services).
  If PowerShell refuses to run this file, run it for this one process only:
      powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1
  STATUS: written on Linux and NOT yet run on Windows. Report problems before relying on it.
#>
[CmdletBinding()]
param(
  [switch]$SkipDev  # skip test dependencies (pytest)
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $root '.venv'
$venvPython = Join-Path $venv 'Scripts\python.exe'

function Test-Python([string]$exe, [string[]]$prefix) {
  try {
    $out = & $exe @prefix -c "import sys; print(int(sys.version_info >= (3, 12)))" 2>$null
    return ($LASTEXITCODE -eq 0 -and "$out".Trim() -eq '1')
  } catch { return $false }
}

if (-not (Test-Path $venvPython)) {
  $candidates = @(
    @{ exe = 'py';     prefix = @('-3.12') },
    @{ exe = 'py';     prefix = @('-3.13') },
    @{ exe = 'py';     prefix = @('-3') },
    @{ exe = 'python'; prefix = @() }
  )
  $found = $null
  foreach ($c in $candidates) { if (Test-Python $c.exe $c.prefix) { $found = $c; break } }
  if (-not $found) {
    Write-Error "Python 3.12 or newer was not found. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH' or use the py launcher), then re-run this script."
  }
  Write-Host "Creating virtual environment in $venv ..."
  & $found.exe @($found.prefix) -m venv $venv
  if ($LASTEXITCODE -ne 0) { Write-Error 'Could not create the virtual environment.' }
} else {
  Write-Host "Using existing virtual environment: $venv"
}

$req = if ($SkipDev) { 'requirements.txt' } else { 'requirements-dev.txt' }
Write-Host "Installing $req (needs internet access to PyPI) ..."
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r (Join-Path $root "backend\$req")
if ($LASTEXITCODE -ne 0) { Write-Error 'Dependency installation failed. Check your connection or proxy settings.' }

Push-Location (Join-Path $root 'backend')
try {
  & $venvPython -m repoguardian.cli migrate
  if ($LASTEXITCODE -ne 0) { Write-Error 'Database migration failed.' }
  Write-Host "`nHealth report:"
  & $venvPython -m repoguardian.cli doctor
} finally { Pop-Location }

Write-Host "`nSetup finished. Next: scripts\start-backend.ps1, then open http://127.0.0.1:8000/"
Write-Host "Optional AI: install Ollama from https://ollama.com and run:  ollama pull qwen2.5-coder:1.5b"
