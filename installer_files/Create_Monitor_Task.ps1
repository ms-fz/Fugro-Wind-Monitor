$TaskName = "Fugro Wind Monitor - Installed"
$MonitorExe = Join-Path $PSScriptRoot "Monitor\FugroWindMonitor.exe"

$Action = New-ScheduledTaskAction -Execute $MonitorExe

$Trigger = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 30) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Description "Automatically monitor Fugro Metis Wind at 160 m every 30 minutes." `
    -Force

Write-Host "Fugro Wind Monitor scheduled task created successfully."
