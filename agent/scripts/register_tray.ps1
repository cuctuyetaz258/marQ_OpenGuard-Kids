param(
  [Parameter(Mandatory=$true)][string]$ChildAccount,
  [Parameter(Mandatory=$true)][string]$PythonExe,
  [Parameter(Mandatory=$true)][string]$AgentFolder
)
$ErrorActionPreference = 'Stop'
# Run only on the isolated Windows lab, after enrollment and SCM installation.
$pythonPath = (Resolve-Path -LiteralPath $PythonExe).Path
$agentPath = (Resolve-Path -LiteralPath $AgentFolder).Path
$tray = Join-Path $agentPath 'tray.py'
if (-not (Test-Path -LiteralPath $tray -PathType Leaf)) {throw 'tray.py not found'}
if (-not (Get-Service -Name OpenGuardKids -ErrorAction SilentlyContinue)) {throw 'Install the service first'}
$action = New-ScheduledTaskAction -Execute $pythonPath -Argument ('"' + $tray + '"') -WorkingDirectory $agentPath
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $ChildAccount
$principal = New-ScheduledTaskPrincipal -UserId $ChildAccount -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Seconds 0)
Register-ScheduledTask -TaskName 'OpenGuardKidsVisibleTray' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Visible OpenGuard Kids tray with privacy notice' -ErrorAction Stop
# Service startup is manual because it must never enforce without a visible tray.
Write-Host 'Task registered for the specified lab account. Start OpenGuardKids service when ready.'
