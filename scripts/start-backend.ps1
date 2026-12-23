<#
.SYNOPSIS
  Starts the RepoGuardian API (and the bundled web UI) on 127.0.0.1 only.
.DESCRIPTION
  The server listens on the loopback address only, so other computers cannot reach it. The web UI is served by the
  same process, so there is nothing else to start: open http://127.0.0.1:<Port>/ in a browser.
  Variables from an optional .env file in the project root are loaded into THIS process only.
  STATUS: written on Linux and NOT yet run on Windows.
#>
[CmdletBinding()]
param([int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) { Write-Error 'Virtual environment not found. Run scripts\setup.ps1 first.' }

$envFile = Join-Path $root '.env'
if (Test-Path $envFile) {
  foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$' -and -not $line.TrimStart().StartsWith('#')) {
      [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process')
    }
  }
  Write-Host "Loaded settings from .env (process scope only)."
}

Push-Location (Join-Path $root 'backend')
try {
  Write-Host "RepoGuardian AI: http://127.0.0.1:$Port/   (Ctrl+C to stop)"
  & $venvPython -m repoguardian.cli serve --port $Port
} finally { Pop-Location }
