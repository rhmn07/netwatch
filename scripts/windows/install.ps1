# Installs NetWatch on this Windows PC and starts it automatically when you log in.
# Run from the netwatch folder:
#   powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root
$TaskName = "NetWatch"

Write-Host "NetWatch folder: $Root"

# 1. Python
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Error "Python not found. Install Python 3.12+ from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this again."
}

# 2. Virtual environment + packages
if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment..."
    py -3 -m venv .venv
}
Write-Host "Installing packages..."
& .venv\Scripts\python.exe -m pip install --quiet --upgrade pip
& .venv\Scripts\python.exe -m pip install --quiet -r requirements.txt

# 3. Config check
if (-not (Test-Path "devices.yaml")) {
    Write-Error "devices.yaml is missing. Copy devices.example.yaml to devices.yaml and fill in your IPs."
}
& .venv\Scripts\python.exe -c "from netwatch.config import load_config; c = load_config('devices.yaml'); print('Config OK:', ', '.join(d.name for d in c.devices))"
if ($LASTEXITCODE -ne 0) { Write-Error "devices.yaml has a problem (see above)." }
if (-not (Test-Path ".env")) {
    Write-Warning "No .env file: alerts will only go to netwatch.log, not Discord. See docs\store-setup.md step 4."
}

# 4. Scheduled task: run in the background (pythonw = no window) at every login, restart if it crashes
$action = New-ScheduledTaskAction -Execute (Join-Path $Root ".venv\Scripts\pythonw.exe") `
    -Argument "-m netwatch.run --config devices.yaml" -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "NetWatch store network monitor" -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

Start-Sleep -Seconds 5
try {
    Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/healthz | Out-Null
    Write-Host ""
    Write-Host "NetWatch is running. Dashboard: http://localhost:8000" -ForegroundColor Green
    Start-Process "http://localhost:8000"
} catch {
    Write-Warning "NetWatch did not answer yet. Check netwatch.log in $Root for errors."
}
Write-Host "It will start automatically every time you log in to this PC."
Write-Host "To remove it: powershell -ExecutionPolicy Bypass -File scripts\windows\uninstall.ps1"
