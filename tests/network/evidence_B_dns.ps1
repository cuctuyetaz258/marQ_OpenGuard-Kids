<#
.SYNOPSIS
  Thu bằng chứng Phần B: bật bộ lọc cho cả máy, SafeSearch trên trình duyệt, truy cập bằng IP, 8.8.8.8.
  Luôn tự khôi phục mạng (dns_disable.ps1) khi kết thúc, kể cả khi lỗi hoặc nhấn Ctrl+C.
  Chạy bằng PowerShell "Run as administrator".
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_B_dns.ps1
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

$filter = $null
try {
    Write-Host "=== B0. Bật bộ lọc cho cả máy ===" -ForegroundColor Cyan
    & powershell -ExecutionPolicy Bypass -File (Join-Path $repo "agent\scripts\dns_enable.ps1") -BlockOutbound53
    $n = @(Get-NetFirewallRule -Group OpenGuardKids -ErrorAction SilentlyContinue).Count
    if ($n -ne 4) { throw "Chỉ có $n/4 luật tường lửa, dừng lại." }

    $filter = Start-Process python -ArgumentList @("-m", "agent.filters", "--no-apps") -WorkingDirectory $repo -PassThru
    Start-Sleep 4
    Clear-DnsClientCache
    $chk = (Resolve-DnsName tiktok.com -Type A -DnsOnly -ErrorAction SilentlyContinue).IPAddress
    if ($chk -notcontains "0.0.0.0") { throw "Bộ lọc chưa chạy đúng (tiktok.com -> '$chk'), dừng lại." }
    Write-Host "Bộ lọc đang chạy: tiktok.com -> 0.0.0.0" -ForegroundColor Green

    # ---------------- B1. SafeSearch ----------------
    Write-Host "=== B1. SafeSearch trên trình duyệt ===" -ForegroundColor Cyan
    Write-Host "Trong trình duyệt: mở chrome://net-internals/#dns (Edge: edge://net-internals/#dns), bấm 'Clear host cache'."
    Read-Host "    Xong thì nhấn Enter để mở trang SafeSearch" | Out-Null
    Start-Process "https://www.google.com/safesearch"
    Wait-Shot "Chụp trang SafeSearch (thấy đang bật/bị khoá) cùng cửa sổ python. Đổi tên ảnh thành f2_safesearch_browser.png"

    # ---------------- B2. Truy cập bằng IP ----------------
    Write-Host "=== B2. Truy cập bằng địa chỉ IP ===" -ForegroundColor Cyan
    $up = (Get-Content "$env:ProgramData\OpenGuardKids\upstream_dns.txt" | Where-Object { $_.Trim() } | Select-Object -First 1).Trim()
    $out = Join-Path $ev "m3_ip_01_resolve.txt"
    $r = Resolve-DnsName discord.com -Server $up -Type A -DnsOnly
    "=== M3 dong 5: truy cap bang IP ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" | Set-Content $out -Encoding UTF8
    "Hoi IP that cua discord.com qua DNS goc $up (bo loc dang chay):" | Add-Content $out -Encoding UTF8
    ($r | Format-Table Name, Type, IPAddress -AutoSize | Out-String) | Add-Content $out -Encoding UTF8
    $ip = @($r | Where-Object Type -eq "A")[0].IPAddress
    "Mo trinh duyet: https://$ip" | Add-Content $out -Encoding UTF8
    Write-Host "IP của discord.com: $ip -> mở https://$ip"
    Start-Process "https://$ip"
    Wait-Shot "Chụp trình duyệt + cửa sổ python (để thấy KHÔNG có dòng discord.com). Đổi tên ảnh thành m3_ip_01_result.png"
    $note = Read-Host "    Gõ ngắn trình duyệt hiện gì (vd: loi chung chi / 403 / vao duoc)"
    "Nguoi thu ghi nhan: $note" | Add-Content $out -Encoding UTF8

    # ---------------- B3. 8.8.8.8 ----------------
    Write-Host "=== B3. Đổi DNS sang 8.8.8.8 ===" -ForegroundColor Cyan
    $out3 = Join-Path $ev "m3_dns_8888_terminal.txt"
    "=== nslookup -timeout=2 tiktok.com 8.8.8.8 ($(Get-Date -Format 'HH:mm:ss')) ===" | Set-Content $out3 -Encoding UTF8
    (cmd /c "nslookup -timeout=2 tiktok.com 8.8.8.8 2>&1" | Out-String) | Tee-Object -FilePath $out3 -Append
    "=== nslookup tiktok.com (tran) ===" | Add-Content $out3 -Encoding UTF8
    (cmd /c "nslookup tiktok.com 2>&1" | Out-String) | Tee-Object -FilePath $out3 -Append
    Wait-Shot "Chụp cửa sổ này (8.8.8.8 timeout, lệnh trần ra 0.0.0.0). Đổi tên ảnh thành m3_dns_8888_terminal.png"
}
finally {
    Write-Host "=== Khôi phục máy ===" -ForegroundColor Cyan
    if ($filter) { Stop-Process -Id $filter.Id -Force -ErrorAction SilentlyContinue }
    & powershell -ExecutionPolicy Bypass -File (Join-Path $repo "agent\scripts\dns_disable.ps1")
    Get-DnsClientServerAddress -InterfaceAlias "Wi-Fi" -ErrorAction SilentlyContinue | Format-Table AddressFamily, ServerAddresses
    $g = (Resolve-DnsName google.com -Type A -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress
    if ($g) { Write-Host "Mạng đã khôi phục: google.com -> $g" -ForegroundColor Green }
    else    { Write-Warning "google.com chưa phân giải được. Chạy lại: powershell -ExecutionPolicy Bypass -File agent\scripts\dns_disable.ps1" }
}
