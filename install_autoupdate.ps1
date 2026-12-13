# Registers the background watcher that publishes the site whenever products.csv is saved, and starts it now.
# Run once (PowerShell):  F:\Development\Projects\snsaarogya-site\install_autoupdate.ps1
# Remove it:              Unregister-ScheduledTask -TaskName "Snsaarogya site auto-update" -Confirm:$false
$site = $PSScriptRoot
$pyw  = "F:\Development\Projects\Amazon-FBA\.venv\Scripts\pythonw.exe"
$name = "Snsaarogya site auto-update"
$action   = New-ScheduledTaskAction -Execute $pyw -Argument "`"$site\autoupdate.py`"" -WorkingDirectory $site
$trigger  = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
            -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description "Rebuilds, tests and publishes the Snsaarogya site when products.csv is saved ($site)" | Out-Null
Start-ScheduledTask -TaskName $name
Get-ScheduledTask -TaskName $name | Select-Object TaskName, State
