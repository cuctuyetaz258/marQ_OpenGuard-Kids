<#
.SYNOPSIS
  Chỉ chạy bước B2 (M3 dòng 5): truy cập bằng địa chỉ IP khi bộ lọc đang chạy.
  Luôn tự khôi phục mạng (dns_disable.ps1) khi kết thúc, kể cả khi lỗi hoặc nhấn Ctrl+C.
  Chạy bằng PowerShell "Run as administrator".
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_B2_ip.ps1
#>
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ev   = Join-Path $repo "tests\evidence"
Set-Location $repo

function Wait-Shot([string]$msg) {
    Write-Host ""
    Write-Host ">>> $msg" -ForegroundColor Yellow
    Read-Host "    Chụp xong (Win+PrtScn) thì nhấn Enter" | Out-Null
}

# ---------- Kiểm tra mạng TRƯỚC khi bật bộ lọc ----------
Write-Host "=== Kiểm tra mạng ===" -ForegroundColor Cyan
Clear-DnsClientCache
$g0 = (Resolve-DnsName google.com -Type A -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress
$web = $false
try { $web = (Test-NetConnection 1.1.1.1 -Port 443 -WarningAction SilentlyContinue).TcpTestSucceeded } catch {}
if (-not $g0 -or -not $web) {
    Write-Warning "Máy chưa có Internet (google.com -> '$g0', cổng 443 -> $web)."
    Write-Host "Nếu đang dùng Wi-Fi trường: mở trình duyệt đăng nhập Wi-Fi trước."
    Write-Host "Nếu DNS còn trỏ 127.0.0.1 từ lần trước: chạy agent\scripts\dns_disable.ps1 rồi thử lại."
    exit 1
}
Write-Host "Mạng OK: google.com -> $g0" -ForegroundColor Green

$filter = $null
try {
    Write-Host "=== B0. Bật bộ lọc cho cả máy ===" -ForegroundColor Cyan
    & powershell -ExecutionPolicy Bypass -File (Join-Path $repo "agent\scripts\dns_enable.ps1") -BlockOutbound53
    $n = @(Get-NetFirewallRule -Group OpenGuardKids -ErrorAction SilentlyContinue).Count
    if ($n -ne 4) { throw "Chỉ có $n/4 luật tường lửa, dừng lại." }

    $filter = Start-Process python -ArgumentList @("-m", "agent.filters", "--no-apps") -WorkingDirectory $repo -PassThru
    Start-Sleep 4
    Clear-DnsClientCache
    $chk = (Resolve-DnsName discord.com -Type A -DnsOnly -ErrorAction SilentlyContinue).IPAddress
    if ($chk -notcontains "0.0.0.0") { throw "Bộ lọc chưa chặn discord.com (discord.com -> '$chk'), dừng lại." }
    Write-Host "Bộ lọc đang chạy: discord.com -> 0.0.0.0 (bị chặn theo tên miền)" -ForegroundColor Green

    # ---------------- B2. Truy cập bằng IP ----------------
    Write-Host "=== B2. Truy cập bằng địa chỉ IP ===" -ForegroundColor Cyan
    $up  = (Get-Content "$env:ProgramData\OpenGuardKids\upstream_dns.txt" | Where-Object { $_.Trim() } | Select-Object -First 1).Trim()
    $out = Join-Path $ev "m3_ip_01_resolve.txt"
    "=== M3 dong 5: truy cap bang IP ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" | Set-Content $out -Encoding UTF8
    "Qua bo loc: discord.com -> $($chk -join ', ')" | Add-Content $out -Encoding UTF8

    # Lấy IP thật (mô phỏng trẻ tra IP trên máy khác / trên mạng)
    $r  = Resolve-DnsName discord.com -Server $up -Type A -DnsOnly
    $ip = @($r | Where-Object Type -eq "A")[0].IPAddress
    "IP that cua discord.com (hoi DNS goc $up): $ip" | Add-Content $out -Encoding UTF8
    Write-Host "IP thật của discord.com: $ip"

    # Phép thử 1: tầng mạng — kết nối TCP 443 tới IP có bị chặn không
    $tcp = (Test-NetConnection $ip -Port 443 -WarningAction SilentlyContinue).TcpTestSucceeded
    "[1] Test-NetConnection $ip -Port 443 -> TcpTestSucceeded = $tcp" | Add-Content $out -Encoding UTF8
    Write-Host "[1] Kết nối TCP 443 tới $ip : $tcp"

    # Phép thử 2: tải trang discord.com đi thẳng tới IP, không hỏi DNS
    $c = cmd /c "curl.exe -s -o NUL -w ""%{http_code}"" --max-time 10 --resolve discord.com:443:$ip https://discord.com/ 2>&1"
    "[2] curl --resolve discord.com:443:$ip https://discord.com/ -> HTTP $c" | Add-Content $out -Encoding UTF8
    Write-Host "[2] curl đi thẳng tới IP (không qua DNS): HTTP $c"

    # Phép thử 3: gõ IP trên trình duyệt (cách trẻ thực sự làm)
    Write-Host "[3] Mở trình duyệt: https://$ip"
    Start-Process "https://$ip"
    Wait-Shot "Chụp trình duyệt + cửa sổ python (để thấy KHÔNG có dòng discord.com mới). Đổi tên ảnh thành m3_ip_01_result.png"
    $note = Read-Host "    Gõ ngắn trình duyệt hiện gì (vd: loi chung chi / 403 / vao duoc)"
    "[3] Trinh duyet mo https://$ip -> nguoi thu ghi nhan: $note" | Add-Content $out -Encoding UTF8

    Write-Host ""
    Write-Host "Đã ghi kết quả vào tests\evidence\m3_ip_01_resolve.txt" -ForegroundColor Green
    Get-Content $out
}
finally {
    Write-Host "=== Khôi phục máy ===" -ForegroundColor Cyan
    if ($filter) { Stop-Process -Id $filter.Id -Force -ErrorAction SilentlyContinue }
    & powershell -ExecutionPolicy Bypass -File (Join-Path $repo "agent\scripts\dns_disable.ps1")
    Clear-DnsClientCache
    $g = (Resolve-DnsName google.com -Type A -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress
    if ($g) { Write-Host "Mạng đã khôi phục: google.com -> $g" -ForegroundColor Green }
    else    { Write-Warning "google.com chưa phân giải được. Chạy lại: powershell -ExecutionPolicy Bypass -File agent\scripts\dns_disable.ps1" }
}
