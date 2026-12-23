<#
.SYNOPSIS
  Runs RepoGuardian's own checks: lint (ruff) and the backend test suite (pytest).
.DESCRIPTION
  Add -E2E to also run the browser end-to-end checks. That needs Node.js 18+ and Playwright, which this script does
  NOT install for you:   npm install --no-save playwright
  An installed Chrome or Edge is used if Playwright's own Chromium is missing, so no browser download is needed.
  The tests never execute imported repository code. The AI tests use a test-only stub server, not a real model.
  Exit code is non-zero if any check fails.
  STATUS: run on Windows 11.
#>
[CmdletBinding()]
param([switch]$E2E)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Error 'Virtual environment not found. Run scripts\setup.ps1 first.' }
$failed = $false

Push-Location (Join-Path $root 'backend')
try {
  Write-Host '== ruff =='
  & $py -m ruff check .
  if ($LASTEXITCODE -ne 0) { $failed = $true }
  Write-Host '== pytest =='
  & $py -m pytest -q
  if ($LASTEXITCODE -ne 0) { $failed = $true }
} finally { Pop-Location }

if ($E2E) {
  if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Write-Error 'Node.js was not found; it is required for -E2E.' }
  $work = Join-Path ([IO.Path]::GetTempPath()) ("rg-e2e-" + [Guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Path $work | Out-Null
  $servers = @()
  try {
    Write-Host '== browser e2e =='
    $serve = Join-Path $root 'e2e\serve_e2e.py'
    $backendDir = Join-Path $root 'backend'
    # Start-Process does not quote its arguments, so paths with spaces need explicit quotes.
    $servers += Start-Process -FilePath $py -ArgumentList @("`"$serve`"", '--port', '8801', '--workdir', "`"$(Join-Path $work 'ai')`"", '--ai') -WorkingDirectory $backendDir -PassThru -WindowStyle Hidden
    $servers += Start-Process -FilePath $py -ArgumentList @("`"$serve`"", '--port', '8802', '--workdir', "`"$(Join-Path $work 'noai')`"") -WorkingDirectory $backendDir -PassThru -WindowStyle Hidden
    foreach ($p in 8801, 8802) {
      $ready = $false
      for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
        try { Invoke-RestMethod "http://127.0.0.1:$p/api/v1/health" -TimeoutSec 2 | Out-Null; $ready = $true } catch { Start-Sleep -Milliseconds 500 }
      }
      if (-not $ready) { Write-Error "Test server on port $p did not start." }
    }
    & node (Join-Path $root 'e2e\e2e.js') 'http://127.0.0.1:8801' 'http://127.0.0.1:8802' (Join-Path $work 'ai\fixture.zip') (Join-Path $work 'out')
    if ($LASTEXITCODE -ne 0) { $failed = $true }
  } finally {
    foreach ($s in $servers) { if ($s -and -not $s.HasExited) { Stop-Process -Id $s.Id -Force } }
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
  }
}

if ($failed) { Write-Host 'One or more checks FAILED.' -ForegroundColor Red; exit 1 }
Write-Host 'All requested checks passed.' -ForegroundColor Green
