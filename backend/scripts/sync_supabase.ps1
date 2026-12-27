<#
.SYNOPSIS
    Syncs latest NSE corporate announcements + Gemini extractions + NSE MCP market
    context directly into your live Supabase Postgres database from your local India IP.
    Reads PROD_DATABASE_URL and GEMINI_API_KEY from gitignored backend\.env.
#>

param(
    [int]$Limit = 30
)

$ErrorActionPreference = "Stop"
$BackendDir = Split-Path -Parent $PSScriptRoot
$EnvFile = Join-Path $BackendDir ".env"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$IngestScript = Join-Path $PSScriptRoot "run_ingest.py"
$LogFile = Join-Path $BackendDir "sync_supabase.log"

if (-not (Test-Path $EnvFile)) {
    throw "Missing $EnvFile. Create it from .env.example and set PROD_DATABASE_URL + GEMINI_API_KEY."
}

# Parse PROD_DATABASE_URL from .env
$prodUrl = $null
Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -match "^PROD_DATABASE_URL=(.+)$") {
        $prodUrl = $Matches[1].Trim().Trim('"').Trim("'")
    }
}

if (-not $prodUrl) {
    throw "PROD_DATABASE_URL is not set in $EnvFile."
}

$env:DATABASE_URL = $prodUrl
$env:EXTRACTOR_MODEL = "gemini-3.5-flash-lite"

$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $LogFile -Value "=== Sync started at $stamp ==="

# Python logging writes INFO lines to stderr; don't let PowerShell 5.1 treat stderr as fatal
$ErrorActionPreference = "Continue"
& $PythonExe $IngestScript --limit $Limit *>> $LogFile
$exitCode = $LASTEXITCODE
Get-Content $LogFile -Tail 12
if ($exitCode -ne 0) {
    throw "Ingestion exited with code $exitCode"
}
