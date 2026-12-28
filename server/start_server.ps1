<#
.SYNOPSIS
  Bật server OpenGuard Kids trên máy lab. 1_BAT_SERVER.bat gọi tệp này.
.DESCRIPTION
  Lần đầu: cài thư viện, tạo chứng chỉ TLS và khóa mã hóa, đặt tên đăng nhập và mật khẩu phụ huynh. Lần sau chỉ bật server.
  Khóa nằm trong .lab-tls, dữ liệu nằm trong openguard.sqlite; cả hai không đưa lên Git.
  Mặc định chỉ máy này mở được trang phụ huynh. Có -Lan thì điện thoại và máy khác cùng Wi-Fi cũng mở được.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File server\start_server.ps1 -Lan
#>
param([switch]$Lan)
$ErrorActionPreference = "Stop"
$repo = Split-Path $PSScriptRoot -Parent
Set-Location $repo
$url = "https://localhost:8443"
$bind = if ($Lan) { "0.0.0.0" } else { "127.0.0.1" }
$python = Join-Path $repo ".venv\Scripts\python.exe"

function Step([string]$text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Stop-Here([string]$text) { Write-Host "DỪNG: $text" -ForegroundColor Red; exit 1 }

if (Get-NetTCPConnection -LocalPort 8443 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "Server đang chạy rồi. Mở $url" -ForegroundColor Green
    if ($Lan) { Write-Host "Muốn mở bằng điện thoại: đóng cửa sổ server đang chạy, rồi chạy lại với -Lan." -ForegroundColor Yellow }
    Start-Process $url
    exit 0
}

if (-not (Test-Path $python)) {
    Step "Cài thư viện (lần đầu, khoảng 1 phút)"
    if (Get-Command python -ErrorAction SilentlyContinue) { python -c "import sys; sys.exit(sys.version_info < (3, 11))" }
    else { $global:LASTEXITCODE = 1 }
    if ($LASTEXITCODE -ne 0) {
        Stop-Here "Cần Python 3.11 trở lên. Cài từ python.org, chọn 'Add python.exe to PATH' và 'Install Python for all users', rồi mở lại tệp này."
    }
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { Stop-Here "Không tạo được thư mục .venv." }
}
& $python -m pip install -q --disable-pip-version-check -r server\requirements.txt
if ($LASTEXITCODE -ne 0) { Stop-Here "Cài thư viện thất bại. Kiểm tra kết nối mạng rồi mở lại tệp này." }

$env:OGK_SERVER_HOST = "localhost"
$env:OGK_DB_PATH = Join-Path $repo "openguard.sqlite"
$keyFile = Join-Path $repo ".lab-tls\master.key"
if (-not (Test-Path ".lab-tls\server.pem")) {
    Step "Tạo chứng chỉ TLS cho localhost"
    & $python -m server.lab_tls --host localhost
    if ($LASTEXITCODE -ne 0) { Stop-Here "Không tạo được chứng chỉ." }
}
if (-not (Test-Path $keyFile)) {
    if (Test-Path $env:OGK_DB_PATH) { Stop-Here "Có dữ liệu cũ (openguard.sqlite) nhưng không thấy khóa $keyFile. Chép lại khóa, hoặc đổi tên tệp dữ liệu để tạo mới." }
    & $python -c "import secrets; print(secrets.token_hex(32))" | Set-Content -Encoding ascii $keyFile
}
$env:OGK_MASTER_KEY = (Get-Content $keyFile).Trim()

$cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2 (Join-Path $repo ".lab-tls\server.pem")
if ($cert.NotAfter -lt (Get-Date)) {
    Stop-Here "Chứng chỉ lab đã hết hạn. Xóa .lab-tls\server.pem và .lab-tls\server.key (GIỮ master.key), mở lại tệp này, rồi cài lại Agent."
}

$listParents = "from server.models import Database, default_db_path, rows; c = Database(default_db_path()).engine.connect(); print(', '.join(r['username'] for r in rows(c, 'SELECT username FROM parents ORDER BY username')))"
$parents = & $python -c $listParents
if ($LASTEXITCODE -eq 0 -and -not $parents) {
    Step "Tạo tài khoản phụ huynh"
    & $python -m server.seed
    if ($LASTEXITCODE -ne 0) { Stop-Here "Không tạo được tài khoản phụ huynh." }
    $parents = & $python -c $listParents
}
if (-not $parents) { Stop-Here "Không đọc được danh sách tài khoản phụ huynh." }

Step "Server đang chạy tại $url"
Write-Host "Tên đăng nhập: $parents. Trình duyệt cảnh báo chứng chỉ vì đây là chứng chỉ tự ký của phòng lab: chọn tiếp tục."
if ($Lan) {
    $ips = @(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | ForEach-Object { $_.IPv4Address.IPAddress })
    if ($ips) { Write-Host ("Trên điện thoại cùng Wi-Fi, mở: " + (($ips | ForEach-Object { "https://${_}:8443" }) -join " hoặc ")) -ForegroundColor Green }
    else { Write-Host "Máy này chưa nối mạng nên điện thoại chưa vào được." -ForegroundColor Yellow }
    if (-not (Get-NetFirewallRule -DisplayName "OpenGuardKids Dashboard LAN" -ErrorAction SilentlyContinue)) {
        Write-Host "Điện thoại không vào được thì mở cổng tường lửa một lần, theo mục 'Dùng trên điện thoại' trong README." -ForegroundColor Yellow
    }
}
Write-Host "GIỮ NGUYÊN cửa sổ này. Bấm Ctrl + C hoặc đóng cửa sổ là tắt server." -ForegroundColor Yellow
Start-Job { Start-Sleep 4; Start-Process $using:url } | Out-Null
& $python -m uvicorn server.main:create_app --factory --host $bind --port 8443 --ssl-certfile .lab-tls\server.pem --ssl-keyfile .lab-tls\server.key --log-level warning
