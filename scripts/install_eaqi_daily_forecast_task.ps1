$ErrorActionPreference = "Stop"
$Root = "D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform-v2"
$Python = "D:\Anaconda\python.exe"
$Script = Join-Path $Root "scripts\publish_daily_eaqi_five_day_forecast.py"
if (-not (Test-Path $Python)) { throw "Python executable not found: $Python" }
if (-not (Test-Path $Script)) { throw "Publisher script not found: $Script" }
$TaskName = "EAQI Daily Five-Day Research Forecast"
$Action = New-ScheduledTaskAction -Execute $Python -Argument ('"{0}"' -f $Script) -WorkingDirectory $Root
$Triggers = @(
    (New-ScheduledTaskTrigger -Daily -At "6:30AM"),
    (New-ScheduledTaskTrigger -Daily -At "7:30AM"),
    (New-ScheduledTaskTrigger -Daily -At "8:30AM")
)
$Principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2) -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Principal $Principal -Settings $Settings -Description "Generate and publish the next five Cairo-local forecast days into the EAQI Streamlit research dashboard; retry at 07:30 and 08:30 if the first run cannot fetch a complete GFS cycle." -Force | Out-Null
$Task = Get-ScheduledTask -TaskName $TaskName
$Info = Get-ScheduledTaskInfo -TaskName $TaskName
[pscustomobject]@{ TaskName=$Task.TaskName; State=$Task.State; User=$Task.Principal.UserId; Schedule="Daily at 06:30, 07:30 and 08:30 Cairo time (skip if today's batch already published)"; NextRunTime=$Info.NextRunTime } | Format-List
