<#
.SYNOPSIS
  Gỡ OpenGuard Kids khỏi máy của trẻ. Phải nhập đúng tài khoản và mật khẩu phụ huynh.
.DESCRIPTION
  Server kiểm tra mật khẩu và ghi sự kiện gỡ vào nhật ký. Sai mật khẩu hoặc không gặp được server thì
  không thay đổi gì trên máy. Đúng thì: trả lại DNS, dừng và gỡ service, bỏ lối tắt, xóa ứng dụng trong
  Program Files và dữ liệu trên máy. Mã nguồn dự án và dữ liệu trên server được giữ nguyên.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
#>
$ErrorActionPreference = "Stop"
$agent = Split-Path $PSScriptRoot -Parent
$repo = Split-Path $agent -Parent
$dataDir = Join-Path $env:ProgramData "OpenGuardKids"
$target = Join-Path $env:ProgramFiles "OpenGuardKids"
$python = Join-Path $target ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = Join-Path $repo ".venv\Scripts\python.exe" }   # bản cài cũ, chạy tại thư mục dự án
if (-not (Test-Path $python)) { $python = "python" }
Set-Location $env:SystemRoot   # không đứng trong thư mục sắp xóa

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

foreach ($task in "OpenGuardKidsVisibleTray", "OpenGuardKidsStartService") {
    if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $task -Confirm:$false }
}
# Chỉ đóng đúng biểu tượng khay của ứng dụng này
$trays = (Join-Path $target "agent\tray.py"), (Join-Path $agent "tray.py")
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $line = $_.CommandLine; $line -and ($trays | Where-Object { $line.Contains($_) }) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

$link = Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs\OpenGuard Kids.lnk"
foreach ($path in $link, $dataDir, $target) {
    foreach ($try in 1..5) {   # service vừa dừng có thể còn giữ tệp vài giây
        if (-not (Test-Path $path)) { break }
        Remove-Item $path -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path $path) { Start-Sleep 2 }
    }
    if (Test-Path $path) { Write-Warning "Chưa xóa hết $path. Khởi động lại máy rồi xóa thư mục này." }
}
Write-Host "Đã gỡ OpenGuard Kids khỏi máy này." -ForegroundColor Green
