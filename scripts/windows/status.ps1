# Shows whether NetWatch is running and the last lines of its log.
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Get-ScheduledTask -TaskName "NetWatch" -ErrorAction SilentlyContinue | Select-Object TaskName, State
try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/healthz | Out-Null; Write-Host "Dashboard: up (http://localhost:8000)" -ForegroundColor Green }
catch { Write-Host "Dashboard: not responding" -ForegroundColor Red }
$log = Join-Path $Root "netwatch.log"
if (Test-Path $log) { Write-Host "`nLast log lines:"; Get-Content $log -Tail 15 }
