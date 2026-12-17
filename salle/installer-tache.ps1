# Tâche planifiée « Basalte_Salle » : la Salle de réunion vocale démarre à l'ouverture de session
# du compte AI (comme Hermes_Gateway) et redémarre si elle tombe. À lancer sur PC-NVIDIA.
$ErrorActionPreference = "Stop"
$ici = Split-Path -Parent $MyInvocation.MyCommand.Path
$moi = "$env:COMPUTERNAME\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute (Join-Path $ici "venv\Scripts\pythonw.exe") `
    -Argument ('"' + (Join-Path $ici "salle.py") + '"') -WorkingDirectory $ici
$quand = New-ScheduledTaskTrigger -AtLogOn -User $moi
$reglages = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$qui = New-ScheduledTaskPrincipal -UserId $moi -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "Basalte_Salle" -Action $action -Trigger $quand -Settings $reglages -Principal $qui `
    -Description "Salle de réunion vocale de Basalte Lab (salle.py)" -Force | Out-Null
Start-ScheduledTask -TaskName "Basalte_Salle"
Write-Host "Tâche Basalte_Salle créée et lancée. Journal : $ici\salle.log"
