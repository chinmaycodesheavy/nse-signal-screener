<#
.SYNOPSIS
    Registers a Windows Task Scheduler job (`NSESignalScreenerSync`) that runs
    sync_supabase.ps1 every 30 minutes automatically whenever your PC is on.
#>

$ErrorActionPreference = "Stop"
$SyncScript = Join-Path $PSScriptRoot "sync_supabase.ps1"
$TaskName = "NSESignalScreenerSync"

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$SyncScript`" -Limit 30"

$trigger = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 30) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Syncs latest NSE filings + NSE MCP data to live Supabase Postgres every 30 minutes." `
    -Force | Out-Null

Write-Output "Registered Windows Scheduled Task '$TaskName' (runs every 30 minutes)."
Write-Output "To remove it later: Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
