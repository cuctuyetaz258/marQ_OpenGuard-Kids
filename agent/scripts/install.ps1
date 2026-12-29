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
.PARAMETER Resume
  Tiếp tục bước 4 và 5 nếu đã ghép máy và đã đăng ký service nhưng chưa khởi động được.
#>
param(
    [string]$Server = "https://localhost:8443",
    [string]$ChildAccount,
    [string]$ServerCert,
    [int]$DnsPort = 15353,
    [switch]$EnableAppEnforcement,
    [switch]$Resume
)
$ErrorActionPreference = "Stop"
# Chỉ đặt mã hóa cho phiên cài đặt. Không thay đổi cấu hình Windows.
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
$env:PYTHONUTF8 = '1'
$source = Split-Path $PSScriptRoot -Parent
$repo = Split-Path $source -Parent
$target = Join-Path $env:ProgramFiles "OpenGuardKids"
$agent = Join-Path $target "agent"
$venv = Join-Path $target ".venv"
$python = Join-Path $venv "Scripts\python.exe"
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
function Assert-StandardChildAccount([string]$ChildSid) {
    # Kiểm tra tài khoản đích, không dùng token của quản trị viên chạy bộ cài.
    try {
        $child = Get-LocalUser -SID $ChildSid -ErrorAction Stop
        $admins = @(Get-LocalGroupMember -SID "S-1-5-32-544" -ErrorAction Stop)
    } catch {
        throw "Không xác minh được quyền tài khoản trẻ. Hãy chọn tài khoản Windows cục bộ Standard User."
    }
    if (-not $child.Enabled) { throw "Tài khoản Windows của trẻ không hoạt động." }
    if ($ChildSid -in $admins.SID.Value) {
        throw "Tài khoản của trẻ thuộc nhóm Administrators. Hãy chọn tài khoản Standard User."
    }
}

Step "Kiểm tra"
if (-not (Test-Admin)) { Stop-Here "Hãy mở PowerShell bằng 'Run as administrator'." }
if (-not (Test-Path $ServerCert)) { Stop-Here "Không thấy chứng chỉ server ($ServerCert). Hãy chạy 1_BAT_SERVER.bat trước." }
if ($Resume) {
    # Hỏi trực tiếp SCM. Truy vấn Win32_Service qua WMI có thể đứng ở bước kiểm tra.
    $svc = Get-Service -Name OpenGuardKids -ErrorAction SilentlyContinue
    $image = Get-ItemPropertyValue -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Services\OpenGuardKids' -Name ImagePath -ErrorAction SilentlyContinue
    if (-not $svc -or $svc.Status -ne 'Stopped' -or -not $image -or $image.Trim('"') -ne (Join-Path $venv 'pythonservice.exe')) {
        Stop-Here "Chỉ tiếp tục được khi đúng service của bản cài này đã đăng ký và đang dừng."
    }
    if (-not $ChildAccount -or -not (Test-Path (Join-Path $private 'device.dpapi'))) {
        Stop-Here "Thiếu tài khoản trẻ hoặc thông tin ghép máy."
    }
    $scheduler = New-Object -ComObject 'Schedule.Service'
    $scheduler.Connect()
    if ($scheduler.GetFolder('\').GetTasks(1) | Where-Object { $_.Name -in 'OpenGuardKidsStartService','OpenGuardKidsVisibleTray' }) {
        Stop-Here "Đã có tác vụ OpenGuard Kids. Không ghi đè bản cài đang sử dụng."
    }
} elseif ((Test-Path (Join-Path $private "device.dpapi")) -or (Get-Service OpenGuardKids -ErrorAction SilentlyContinue)) {
    Stop-Here "Máy này đã cài rồi. Muốn cài lại thì chạy agent\scripts\uninstall.ps1 trước."
}
if (-not $Resume) {
    if (Get-Command python -ErrorAction SilentlyContinue) { python -c "import sys; sys.exit(sys.version_info < (3, 11))" }
    else { $global:LASTEXITCODE = 1 }
    if ($LASTEXITCODE -ne 0) { Stop-Here "Cần Python 3.11 trở lên. Cài từ python.org, chọn 'Add python.exe to PATH' và 'Install Python for all users'." }
}

if (-not $ChildAccount) {
    $ChildAccount = Read-Host "Tên tài khoản Windows của trẻ (bấm Enter để dùng tên Child)"
    if (-not $ChildAccount) { $ChildAccount = "Child" }
}
if ($ChildAccount -notlike "*\*") { $ChildAccount = "$env:COMPUTERNAME\$ChildAccount" }
$sid = Get-Sid $ChildAccount
if (-not $sid) {
    if ($Resume) { Stop-Here "Không tìm thấy tài khoản trẻ đã ghép." }
    $name = $ChildAccount.Split("\")[-1]
    if ((Read-Host "Chưa có tài khoản '$name'. Tạo tài khoản thường mới? (C/K)") -ne "C") { Stop-Here "Chưa có tài khoản cho trẻ." }
    New-LocalUser -Name $name -Password (Read-Host "Đặt mật khẩu Windows cho '$name'" -AsSecureString) | Out-Null
    Add-LocalGroupMember -SID "S-1-5-32-545" -Member $name
    $sid = Get-Sid $ChildAccount
    if (-not $sid) { Stop-Here "Không tạo được tài khoản '$name'." }
}
try { Assert-StandardChildAccount $sid } catch { Stop-Here $_.Exception.Message }
Write-Host "Server: $Server | Tài khoản của trẻ: $ChildAccount"

if ($Resume) {
    Step "Xác minh hồ sơ đã ghép"
    # Chỉ so khớp, không in hoặc lưu thông tin xác thực của thiết bị.
    $verifyPair = @'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from device_identity import load_identity
identity = load_identity(Path(sys.argv[2]) / "device.dpapi")
ok = (identity["server"] == sys.argv[3] and identity["lab_username"].casefold() == sys.argv[4].casefold())
sys.exit(0 if ok else 1)
'@
    $verifyPair | & $python -I -B - $agent $private $Server $ChildAccount
    if ($LASTEXITCODE -ne 0) { Stop-Here "Không xác minh được máy đã ghép với đúng tài khoản và server." }
    Write-Host "Tiếp tục bản đã ghép. Không cần nhập lại mã."
} else {
    $base = "$(python -c 'import sys; print(sys.base_prefix)')".Trim()
    Step "1/5. Chép ứng dụng vào $target"
    if (Test-Path $target) { Remove-Item $target -Recurse -Force }   # còn sót từ lần cài dở
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Copy-Item $source $target -Recurse
    # Dùng bản Python riêng: bản gốc có thể nằm ở nơi trẻ sửa được, còn service chạy bằng quyền SYSTEM
    & (Join-Path $PSScriptRoot "copy_python.ps1") -Source $base -Target $pythonHome
    if ($LASTEXITCODE -ne 0) { Stop-Here "Không chép được Python từ $base." }
    & (Join-Path $pythonHome "python.exe") -m venv $venv
    if ($LASTEXITCODE -ne 0) { Stop-Here "Không tạo được $venv." }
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
}

Step "4/5. Cài service và chạy thử"
if (-not $Resume) {
    & $python (Join-Path $agent "service.py") install
    if ($LASTEXITCODE -ne 0 -or -not (Get-Service OpenGuardKids -ErrorAction SilentlyContinue)) {
        Stop-Here "Không cài được service. Chạy agent\scripts\uninstall.ps1 để dọn, rồi thử lại."
    }
}
# pythonservice.exe nằm ở gốc .venv, không cùng chỗ với Scripts\python.exe.
# Đặt đường dẫn riêng cho host để nó nạp được win32\servicemanager.pyd.
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "pythonservice._pth") -Destination $venv -Force
# Service bị tắt đột ngột thì Windows bật lại sau 5 giây. Service tự dừng đúng cách (mất biểu tượng khay) thì không.
sc.exe failure OpenGuardKids reset= 86400 actions= restart/5000/restart/5000/restart/5000 | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Here "Không đặt được chế độ tự khởi động lại của service. Chạy agent\scripts\uninstall.ps1 để dọn." }
try { Start-Service OpenGuardKids -ErrorAction Stop } catch {
    Stop-Here "SERVICE START FAILED. $($_.Exception.Message) Xem Event Viewer > Application > Python Service. Giữ bản đã ghép để dùng -Resume."
}
Start-Sleep 3
if ("$((Get-Service OpenGuardKids).Status)" -ne "Running") {
    Stop-Here "Service đã dừng. Xem Event Viewer > Application > Python Service. Giữ bản đã ghép để dùng -Resume."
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
# Trẻ có thể đã đăng nhập ở một phiên khác trước khi đăng ký tác vụ.
# Principal Interactive chỉ chạy được trong phiên của chính trẻ.
try {
    Start-ScheduledTask -TaskName OpenGuardKidsVisibleTray -ErrorAction Stop
} catch {
    Write-Warning "Chưa mở được khay trong phiên của trẻ. Tác vụ sẽ thử lại khi trẻ đăng nhập hoặc mở khóa."
}
Write-Host "XONG. Chuyển sang '$ChildAccount' và kiểm tra biểu tượng OpenGuard Kids. Giữ cửa sổ server đang mở." -ForegroundColor Green
Write-Host "Từ giờ mỗi khi tài khoản này đăng nhập, thời gian dùng máy được tính theo quy tắc của phụ huynh."
