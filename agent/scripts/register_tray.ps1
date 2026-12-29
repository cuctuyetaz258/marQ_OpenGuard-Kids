<#
.SYNOPSIS
  Khi tài khoản của trẻ đăng nhập: mở biểu tượng khay (quyền của trẻ) và bật service (quyền SYSTEM).
  Service không đặt tự khởi động cùng Windows, vì nó chỉ được chạy khi trẻ thấy biểu tượng khay.
#>
param(
    [Parameter(Mandatory = $true)][string]$ChildAccount,
    [Parameter(Mandatory = $true)][string]$PythonExe,
    [Parameter(Mandatory = $true)][string]$AgentFolder
)
$ErrorActionPreference = "Stop"
$pythonPath = (Resolve-Path -LiteralPath $PythonExe).Path
$agentPath = (Resolve-Path -LiteralPath $AgentFolder).Path
$tray = Join-Path $agentPath "tray.py"
if (-not (Test-Path -LiteralPath $tray -PathType Leaf)) { throw "Không thấy tray.py" }
if (-not (Get-Service -Name OpenGuardKids -ErrorAction SilentlyContinue)) { throw "Cần cài service trước" }
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $ChildAccount
# Trẻ quay lại phiên cũ (mở khóa, đổi tài khoản) không phải là đăng nhập mới: service đã dừng thì phải bật lại
$stateChange = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskSessionStateChangeTrigger
$back = foreach ($state in 1, 3, 8) {   # nối lại tại máy, nối lại từ xa, mở khóa
    New-CimInstance -CimClass $stateChange -ClientOnly -Property @{ StateChange = [uint32]$state; UserId = $ChildAccount; Enabled = $true }
}
$triggers = @($trigger) + $back
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "OpenGuardKidsVisibleTray" -Force -Trigger $triggers -Settings $settings `
    -Action (New-ScheduledTaskAction -Execute $pythonPath -Argument ('"' + $tray + '"') -WorkingDirectory $agentPath) `
    -Principal (New-ScheduledTaskPrincipal -UserId $ChildAccount -LogonType Interactive -RunLevel Limited) `
    -Description "Biểu tượng khay OpenGuard Kids, kèm thông báo quyền riêng tư" -ErrorAction Stop | Out-Null
Register-ScheduledTask -TaskName "OpenGuardKidsStartService" -Force -Trigger $triggers -Settings $settings `
    -Action (New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\sc.exe" -Argument "start OpenGuardKids") `
    -Principal (New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount) `
    -Description "Bật service OpenGuard Kids khi trẻ đăng nhập hoặc quay lại phiên" -ErrorAction Stop | Out-Null
Write-Host "Đã đặt tự mở khi '$ChildAccount' đăng nhập."
