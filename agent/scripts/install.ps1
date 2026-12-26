<#
.SYNOPSIS
  Cài OpenGuard Kids trên máy của trẻ: gom các bước trong agent/README.md thành một lệnh.
.DESCRIPTION
  1. Cài thư viện Python.  2. Tạo thư mục dữ liệu, chỉ SYSTEM/Administrators được ghi.
  3. Chép chứng chỉ server và ghép máy bằng mã 8 ký tự.  4. Cài service.
  5. Tạo lối tắt Start Menu và mở biểu tượng khay khi trẻ đăng nhập.
  Script KHÔNG đổi DNS của Windows và KHÔNG tự đóng ứng dụng (trừ khi có -EnableAppEnforcement).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -Server https://localhost:8443 -ChildAccount "$env:COMPUTERNAME\Child"
#>
param(
    [Parameter(Mandatory = $true)][string]$Server,
    [Parameter(Mandatory = $true)][string]$ChildAccount,
    [string]$ServerCert,
    [int]$DnsPort = 15353,
    [switch]$EnableAppEnforcement
)
$ErrorActionPreference = "Stop"
$agent = Split-Path $PSScriptRoot -Parent
$repo = Split-Path $agent -Parent
$dataDir = Join-Path $env:ProgramData "OpenGuardKids"
$private = Join-Path $dataDir "private"
if (-not $ServerCert) { $ServerCert = Join-Path $repo ".lab-tls\server.pem" }

function Step([string]$text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Stop-Here([string]$text) { Write-Host "DỪNG: $text" -ForegroundColor Red; exit 1 }
function Test-Admin {
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

Step "Kiểm tra"
if (-not (Test-Admin)) { Stop-Here "Hãy mở PowerShell bằng 'Run as administrator'." }
if ($repo -match '[^\x20-\x7E]') { Stop-Here "Đường dẫn '$repo' có dấu tiếng Việt. Hãy chép dự án sang nơi khác, ví dụ C:\OpenGuardKids." }
if (-not (Test-Path $ServerCert)) { Stop-Here "Không thấy chứng chỉ server: $ServerCert. Chép tệp server.pem từ máy chủ rồi thêm -ServerCert." }
if ((Test-Path (Join-Path $private "device.dpapi")) -or (Get-Service OpenGuardKids -ErrorAction SilentlyContinue)) {
    Stop-Here "Máy này đã cài rồi. Muốn cài lại thì chạy uninstall.ps1 trước."
}
try { $sid = (New-Object Security.Principal.NTAccount $ChildAccount).Translate([Security.Principal.SecurityIdentifier]).Value }
catch { Stop-Here "Không có tài khoản Windows '$ChildAccount'. Viết theo dạng TENMAY\TenTre." }
Write-Host "Server: $Server | Tài khoản của trẻ: $ChildAccount"

Step "1/5. Cài thư viện Python"
$python = Join-Path $repo ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) { Stop-Here "Chưa có Python. Cài từ python.org, nhớ chọn 'Add python.exe to PATH'." }
    python -c "import sys; sys.exit(sys.version_info < (3, 11))"
    if ($LASTEXITCODE -ne 0) { Stop-Here "Cần Python 3.11 trở lên (python.org, chọn 'Add python.exe to PATH')." }
    python -m venv (Join-Path $repo ".venv")
    if ($LASTEXITCODE -ne 0) { Stop-Here "Không tạo được môi trường .venv." }
}
# Python cài riêng cho một người thì tài khoản khác không đọc được, trẻ sẽ không mở được biểu tượng khay
$base = "$(& $python -c 'import sys; print(sys.base_prefix)')".Trim()
$me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
if ($base -like "$env:SystemDrive\Users\*" -and $sid -ne $me) {
    Stop-Here "Python đang cài riêng cho một tài khoản ($base) nên '$ChildAccount' không dùng được. Cài lại Python, chọn 'Install Python for all users', rồi xóa thư mục .venv."
}
& $python -m pip install -q -r (Join-Path $agent "requirements.txt")
if ($LASTEXITCODE -ne 0) { Stop-Here "Cài thư viện thất bại. Kiểm tra kết nối mạng." }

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
& $python @enrollArgs
if ($LASTEXITCODE -ne 0) { Stop-Here "Chưa ghép được. Sửa lỗi ở trên rồi chạy lại script này." }

Step "4/5. Cài service"
& $python (Join-Path $agent "service.py") install
if ($LASTEXITCODE -ne 0 -or -not (Get-Service OpenGuardKids -ErrorAction SilentlyContinue)) {
    Stop-Here "Không cài được service. Chạy uninstall.ps1 để dọn, rồi thử lại."
}

Step "5/5. Lối tắt và biểu tượng khay"
$pythonw = Join-Path $repo ".venv\Scripts\pythonw.exe"
$tray = Join-Path $agent "tray.py"
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut(
    (Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs\OpenGuard Kids.lnk"))
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = "`"$tray`""
$shortcut.WorkingDirectory = $agent
$shortcut.Description = "OpenGuard Kids"
$shortcut.Save()
& (Join-Path $PSScriptRoot "register_tray.ps1") -ChildAccount $ChildAccount -PythonExe $pythonw -AgentFolder $agent

Write-Host ""
Write-Host "XONG. Còn hai việc:" -ForegroundColor Green
Write-Host "  1. Trong tài khoản của trẻ, mở 'OpenGuard Kids' từ Start Menu (lần đăng nhập sau sẽ tự mở)."
Write-Host "  2. Khi đã thấy biểu tượng ở khay, chạy ở cửa sổ này:  Start-Service OpenGuardKids"
Write-Host "Service chỉ chạy khi biểu tượng đang hiện, để trẻ luôn biết máy đang được quản lý."
