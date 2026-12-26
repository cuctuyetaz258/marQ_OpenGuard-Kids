<#
.SYNOPSIS
  Cài OpenGuard Kids cho tài khoản của trẻ. 2_CAI_MAY_TRE.bat gọi tệp này.
.DESCRIPTION
  1. Chép agent và Python vào Program Files, nơi trẻ đọc được nhưng không sửa được, và cài thư viện.
  2. Tạo thư mục dữ liệu, chỉ SYSTEM/Administrators được ghi.
  3. Chép chứng chỉ server và ghép máy bằng mã 8 ký tự.
  4. Cài service và chạy thử.
  5. Tạo lối tắt Start Menu; khi trẻ đăng nhập, Windows mở biểu tượng khay và bật service.
  Script KHÔNG đổi DNS của Windows và KHÔNG tự đóng ứng dụng (trừ khi có -EnableAppEnforcement).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -ChildAccount Child
#>
param(
    [string]$Server = "https://localhost:8443",
    [string]$ChildAccount,
    [string]$ServerCert,
    [int]$DnsPort = 15353,
    [switch]$EnableAppEnforcement
)
$ErrorActionPreference = "Stop"
$source = Split-Path $PSScriptRoot -Parent
$repo = Split-Path $source -Parent
$target = Join-Path $env:ProgramFiles "OpenGuardKids"
$agent = Join-Path $target "agent"
$venv = Join-Path $target ".venv"
$pythonHome = Join-Path $target "python"
$dataDir = Join-Path $env:ProgramData "OpenGuardKids"
$private = Join-Path $dataDir "private"
if (-not $ServerCert) { $ServerCert = Join-Path $repo ".lab-tls\server.pem" }

function Step([string]$text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Stop-Here([string]$text) { Write-Host "DỪNG: $text" -ForegroundColor Red; exit 1 }
function Test-Admin {
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Get-Sid([string]$name) {
    try { return (New-Object Security.Principal.NTAccount $name).Translate([Security.Principal.SecurityIdentifier]).Value } catch { return $null }
}

Step "Kiểm tra"
if (-not (Test-Admin)) { Stop-Here "Hãy mở PowerShell bằng 'Run as administrator'." }
if (-not (Test-Path $ServerCert)) { Stop-Here "Không thấy chứng chỉ server ($ServerCert). Hãy chạy 1_BAT_SERVER.bat trước." }
if ((Test-Path (Join-Path $private "device.dpapi")) -or (Get-Service OpenGuardKids -ErrorAction SilentlyContinue)) {
    Stop-Here "Máy này đã cài rồi. Muốn cài lại thì chạy agent\scripts\uninstall.ps1 trước."
}
if (Get-Command python -ErrorAction SilentlyContinue) { python -c "import sys; sys.exit(sys.version_info < (3, 11))" }
else { $global:LASTEXITCODE = 1 }
if ($LASTEXITCODE -ne 0) { Stop-Here "Cần Python 3.11 trở lên. Cài từ python.org, chọn 'Add python.exe to PATH' và 'Install Python for all users'." }

if (-not $ChildAccount) {
    $ChildAccount = Read-Host "Tên tài khoản Windows của trẻ (bấm Enter để dùng tên Child)"
    if (-not $ChildAccount) { $ChildAccount = "Child" }
}
if ($ChildAccount -notlike "*\*") { $ChildAccount = "$env:COMPUTERNAME\$ChildAccount" }
$sid = Get-Sid $ChildAccount
if (-not $sid) {
    $name = $ChildAccount.Split("\")[-1]
    if ((Read-Host "Chưa có tài khoản '$name'. Tạo tài khoản thường mới? (C/K)") -ne "C") { Stop-Here "Chưa có tài khoản cho trẻ." }
    New-LocalUser -Name $name -Password (Read-Host "Đặt mật khẩu Windows cho '$name'" -AsSecureString) | Out-Null
    Add-LocalGroupMember -SID "S-1-5-32-545" -Member $name
    $sid = Get-Sid $ChildAccount
    if (-not $sid) { Stop-Here "Không tạo được tài khoản '$name'." }
}
if (Get-LocalGroupMember -SID "S-1-5-32-544" -ErrorAction SilentlyContinue | Where-Object { "$($_.SID)" -eq $sid }) {
    Write-Warning "'$ChildAccount' là quản trị viên nên có thể tự dừng ứng dụng. Chỉ nên dùng như vậy khi thử nghiệm."
}
$base = "$(python -c 'import sys; print(sys.base_prefix)')".Trim()
$me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
Write-Host "Server: $Server | Tài khoản của trẻ: $ChildAccount"

Step "1/5. Chép ứng dụng vào $target"
if (Test-Path $target) { Remove-Item $target -Recurse -Force }   # còn sót từ lần cài dở
New-Item -ItemType Directory -Force -Path $target | Out-Null
Copy-Item $source $target -Recurse
# Dùng bản Python riêng: bản gốc có thể nằm ở nơi trẻ sửa được, còn service chạy bằng quyền SYSTEM
& (Join-Path $PSScriptRoot "copy_python.ps1") -Source $base -Target $pythonHome
if ($LASTEXITCODE -ne 0) { Stop-Here "Không chép được Python từ $base." }
& (Join-Path $pythonHome "python.exe") -m venv $venv
if ($LASTEXITCODE -ne 0) { Stop-Here "Không tạo được $venv." }
$python = Join-Path $venv "Scripts\python.exe"
$used = "$(& $python -c 'import sys; print(sys.base_prefix)')".Trim()
if ($used -ne $pythonHome) { Stop-Here "Môi trường Python trỏ ra ngoài thư mục ứng dụng ($used)." }
& $python -m pip install -q --disable-pip-version-check -r (Join-Path $agent "requirements.txt")
if ($LASTEXITCODE -ne 0) { Stop-Here "Cài thư viện thất bại. Kiểm tra kết nối mạng." }
# pythonservice.exe chạy bằng SYSTEM từ thư mục .venv nên cần các DLL này nằm cạnh nó
Copy-Item (Join-Path $pythonHome "python3*.dll"), (Join-Path $pythonHome "vcruntime140*.dll"), (Join-Path $venv "Lib\site-packages\pywin32_system32\*.dll") $venv -Force

Step "2/5. Tạo thư mục dữ liệu"
New-Item -ItemType Directory -Force -Path $dataDir, $private | Out-Null
icacls $dataDir /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*${sid}:(OI)(CI)RX" | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Here "Không đặt được quyền cho $dataDir." }
icacls $private /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Here "Không đặt được quyền cho $private." }

Step "3/5. Ghép với tài khoản phụ huynh"
Copy-Item $ServerCert (Join-Path $private "server.pem") -Force
Write-Host "Trên trang phụ huynh: chọn trẻ, bấm '+ Ghép thiết bị', rồi nhập mã vào đây (mã không hiện khi gõ)."
$enrollArgs = @((Join-Path $agent "enroll.py"), $Server, "--enable-filters", "--dns-port", $DnsPort, "--lab-username", $ChildAccount)
if ($EnableAppEnforcement) { $enrollArgs += "--enable-app-enforcement" }
foreach ($try in 1..3) {
    & $python @enrollArgs
    if ($LASTEXITCODE -eq 0) { break }
    if ($try -eq 3) { Stop-Here "Chưa ghép được. Kiểm tra server đang chạy, rồi mở lại tệp này." }
    Write-Host "Thử lại (lần $($try + 1)/3)." -ForegroundColor Yellow
}

Step "4/5. Cài service và chạy thử"
& $python (Join-Path $agent "service.py") install
if ($LASTEXITCODE -ne 0 -or -not (Get-Service OpenGuardKids -ErrorAction SilentlyContinue)) {
    Stop-Here "Không cài được service. Chạy agent\scripts\uninstall.ps1 để dọn, rồi thử lại."
}
# Service bị tắt đột ngột thì Windows bật lại sau 5 giây. Service tự dừng đúng cách (mất biểu tượng khay) thì không.
sc.exe failure OpenGuardKids reset= 86400 actions= restart/5000/restart/5000/restart/5000 | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Here "Không đặt được chế độ tự khởi động lại của service. Chạy agent\scripts\uninstall.ps1 để dọn." }
Start-Service OpenGuardKids -ErrorAction SilentlyContinue
Start-Sleep 3
if ("$((Get-Service OpenGuardKids).Status)" -ne "Running") {
    Stop-Here "Service không chạy được. Xem Event Viewer > Windows Logs > Application, nguồn OpenGuardKids. Chạy agent\scripts\uninstall.ps1 để dọn."
}
Write-Host "Service chạy được."

Step "5/5. Lối tắt và tự mở khi trẻ đăng nhập"
$pythonw = Join-Path $venv "Scripts\pythonw.exe"
$tray = Join-Path $agent "tray.py"
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut(
    (Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs\OpenGuard Kids.lnk"))
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = "`"$tray`""
$shortcut.WorkingDirectory = $agent
$shortcut.Description = "OpenGuard Kids"
$shortcut.Save()
& (Join-Path $agent "scripts\register_tray.ps1") -ChildAccount $ChildAccount -PythonExe $pythonw -AgentFolder $agent

Write-Host ""
if ($sid -eq $me) {
    Start-ScheduledTask -TaskName OpenGuardKidsVisibleTray
    Write-Host "XONG. OpenGuard Kids đang chạy trong tài khoản này." -ForegroundColor Green
} else {
    Write-Host "XONG. Hãy đăng nhập vào tài khoản '$ChildAccount' (Switch user, giữ cửa sổ server): OpenGuard Kids sẽ tự mở." -ForegroundColor Green
}
Write-Host "Từ giờ mỗi khi tài khoản này đăng nhập, thời gian dùng máy được tính theo quy tắc của phụ huynh."
