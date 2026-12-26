<#
.SYNOPSIS
  Gỡ OpenGuard Kids khỏi máy của trẻ. Phải nhập đúng tài khoản và mật khẩu phụ huynh.
.DESCRIPTION
  Server kiểm tra mật khẩu và ghi sự kiện gỡ vào nhật ký. Sai mật khẩu hoặc không gặp được server thì
  không thay đổi gì trên máy. Đúng thì: trả lại DNS, dừng và gỡ service, bỏ lối tắt, xóa dữ liệu trên máy.
  Mã nguồn dự án và dữ liệu trên server được giữ nguyên.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
#>
$ErrorActionPreference = "Stop"
$agent = Split-Path $PSScriptRoot -Parent
$repo = Split-Path $agent -Parent
$dataDir = Join-Path $env:ProgramData "OpenGuardKids"
$python = Join-Path $repo ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

function Stop-Here([string]$text) { Write-Host "DỪNG: $text" -ForegroundColor Red; exit 1 }
function Test-Admin {
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not (Test-Admin)) { Stop-Here "Hãy mở PowerShell bằng 'Run as administrator'." }

if (Test-Path (Join-Path $dataDir "private\device.dpapi")) {
    & $python (Join-Path $agent "uninstall.py")
    if ($LASTEXITCODE -ne 0) { Stop-Here "Chưa gỡ. Máy vẫn được quản lý như cũ." }
} else {
    Write-Host "Máy chưa ghép với phụ huynh nào nên không cần mật khẩu."
}

# Trả DNS trước khi tắt bộ lọc, nếu không máy sẽ mất mạng
$dns = @(Get-DnsClientServerAddress -ErrorAction SilentlyContinue | ForEach-Object { $_.ServerAddresses })
if ((Test-Path (Join-Path $dataDir "dns_backup.json")) -or $dns -contains "127.0.0.1" -or $dns -contains "::1") {
    & (Join-Path $PSScriptRoot "dns_disable.ps1")
}

if (Get-Service OpenGuardKids -ErrorAction SilentlyContinue) {
    Stop-Service OpenGuardKids -Force -ErrorAction SilentlyContinue
    & $python (Join-Path $agent "service.py") remove
    if ($LASTEXITCODE -ne 0) { Stop-Here "Không gỡ được service. Đóng cửa sổ Services rồi chạy lại script này." }
}

if (Get-ScheduledTask -TaskName OpenGuardKidsVisibleTray -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName OpenGuardKidsVisibleTray -Confirm:$false
}
# Chỉ đóng đúng biểu tượng khay của ứng dụng này
$tray = Join-Path $agent "tray.py"
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains($tray) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

$link = Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs\OpenGuard Kids.lnk"
foreach ($path in $link, $dataDir) {
    if (Test-Path $path) { Remove-Item $path -Recurse -Force }
}
Write-Host "Đã gỡ OpenGuard Kids khỏi máy này." -ForegroundColor Green
