<#
.SYNOPSIS
  Opens the RepoGuardian web UI in your default browser once the backend is running.
.DESCRIPTION
  The UI is plain HTML/CSS/JavaScript served by the backend, so there is no separate frontend server or build step.
  This script only checks that the backend answers and then opens the page. Start the backend first with
  scripts\start-backend.ps1.
  STATUS: written on Linux and NOT yet run on Windows.
#>
[CmdletBinding()]
param([int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$base = "http://127.0.0.1:$Port"
try {
  $health = Invoke-RestMethod -Uri "$base/api/v1/health" -TimeoutSec 5
} catch {
  Write-Error "The backend is not answering at $base. Start it first with scripts\start-backend.ps1 (in another window)."
}
Write-Host "Backend OK (version $($health.version)). Opening $base/ ..."
Start-Process "$base/"
