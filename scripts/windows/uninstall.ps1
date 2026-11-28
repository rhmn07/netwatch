# Stops NetWatch and removes the auto-start task. Your data (netwatch.db) and logs are kept.
$TaskName = "NetWatch"
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "NetWatch stopped and removed from startup."
} else {
    Write-Host "NetWatch is not installed as a scheduled task."
}
