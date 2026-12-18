<#
.SYNOPSIS
  Bằng chứng chặn công cụ vượt rào (M3 dòng 4): (1) chặn trang VPN/proxy qua DNS, (2) chặn ứng dụng VPN theo tên.
  KHÔNG đổi DNS của máy (bộ lọc chạy ở cổng 15353). Không cần cài VPN thật.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_A3_vpn_block.ps1
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_A3_vpn_block.ps1 -Auto
  (-Auto: không dừng chờ Enter, tự chụp toàn màn hình vào tests\evidence\ — dùng khi AI agent chạy hộ)
#>
param([switch]$Auto)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ev   = Join-Path $repo "tests\evidence"
$tmp  = Join-Path $env:TEMP "ogk_vpn_test"
$sys  = Join-Path $env:SystemRoot "System32"
Set-Location $repo
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
New-Item -ItemType Directory -Force $tmp | Out-Null

function Save-Screen([string]$file) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $vs = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $bmp = New-Object System.Drawing.Bitmap $vs.Width, $vs.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($vs.Left, $vs.Top, 0, 0, $bmp.Size)
    $bmp.Save($file, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Host "Đã chụp màn hình: $file" -ForegroundColor Green
}

function Wait-Shot([string]$msg, [string]$file) {
    Write-Host ""
    Write-Host ">>> $msg" -ForegroundColor Yellow
    if ($Auto) {
        Start-Sleep 2
        Save-Screen (Join-Path $ev $file)
    } else {
        Read-Host "    Chụp xong (Win+PrtScn) thì nhấn Enter" | Out-Null
    }
}

# Công cụ hỏi DNS nhỏ (dùng chính mã của bộ lọc để tạo/đọc gói tin)
$client = Join-Path $tmp "ask.py"
@'
import socket, sys
sys.path.insert(0, sys.argv[1])
from agent.filters import dns_message as dm
for name in sys.argv[2:]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(6)
    s.sendto(dm.build_query(name, dm.QTYPE_A), ("127.0.0.1", 15353))
    try:
        r = s.recv(4096)
        ips = [a.value for a in dm.parse_answers(r) if a.rtype == dm.QTYPE_A]
        verdict = "BI CHAN" if ips == ["0.0.0.0"] else ("KHONG CHAN" if ips else "khong co IP (rcode %d)" % (r[3] & 15))
        print(f"{name:32s} -> {ips}  => {verdict}")
    except socket.timeout:
        print(f"{name:32s} -> timeout")
'@ | Set-Content $client -Encoding UTF8

$px = $null; $ctl = $null
try {
    # ---------------- Phần 1: trang VPN / proxy ----------------
    Write-Host "=== Phần 1. Chặn trang tải VPN và proxy web (DNS) ===" -ForegroundColor Cyan
    $px = Start-Process python -ArgumentList @("-m", "agent.filters.dns_proxy", "--port", "15353") `
        -WorkingDirectory $repo -PassThru
    Start-Sleep 3
    if ($px.HasExited) { throw "Bộ lọc DNS không chạy được (cổng 15353 bị chiếm?)." }
    $out1 = Join-Path $ev "m3_vpn_06_bypass_domains.txt"
    "=== M3 dong 4: chan trang VPN/proxy ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" | Set-Content $out1 -Encoding UTF8
    "Can chan (cong cu vuot rao):" | Add-Content $out1 -Encoding UTF8
    $r1 = python $client $repo protonvpn.com downloads.cloudflareclient.com www.nordvpn.com psiphon.ca croxyproxy.com
    $r1 | Add-Content $out1 -Encoding UTF8
    "Khong duoc chan nham (ten mien dung chung cua cung cong ty):" | Add-Content $out1 -Encoding UTF8
    $r2 = python $client $repo proton.me cloudflare.com
    $r2 | Add-Content $out1 -Encoding UTF8
    Get-Content $out1
    Wait-Shot "Xếp cửa sổ python (các dòng [CHẶN] ... Công cụ vượt rào) cạnh cửa sổ này rồi chụp. Đặt tên m3_vpn_06_bypass_domain_blocked.png" "m3_vpn_06_bypass_domain_blocked.png"
    Stop-Process -Id $px.Id -Force -ErrorAction SilentlyContinue; $px = $null

    # ---------------- Phần 2: ứng dụng VPN ----------------
    Write-Host "=== Phần 2. Chặn ứng dụng VPN theo tên tiến trình ===" -ForegroundColor Cyan
    # Không cài VPN thật: chép charmap.exe (kèm tệp .mui) thành protonvpn.exe để mô phỏng tên tiến trình VPN.
    $fake = Join-Path $tmp "protonvpn.exe"
    Copy-Item (Join-Path $sys "charmap.exe") $fake -Force
    Get-ChildItem $sys -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $mui = Join-Path $_.FullName "charmap.exe.mui"
        if (Test-Path $mui) {
            $d = Join-Path $tmp $_.Name; New-Item -ItemType Directory -Force $d | Out-Null
            Copy-Item $mui (Join-Path $d "protonvpn.exe.mui") -Force
        }
    }
    $out2 = Join-Path $ev "m3_vpn_07_vpn_app_blocked.txt"
    "=== M3 dong 4: chan ung dung VPN theo ten ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" | Set-Content $out2 -Encoding UTF8
    "Chinh sach: MAC DINH (khong them luat nao); danh sach VPN lay tu agent/filters/data/vpn_apps.csv" | Add-Content $out2 -Encoding UTF8
    "Tep thu: $fake (ban sao charmap.exe dat ten protonvpn.exe, mo phong ten tien trinh VPN)" | Add-Content $out2 -Encoding UTF8

    $t = Start-Process $fake -PassThru; Start-Sleep 3
    $okBefore = -not $t.HasExited
    "Truoc khi bat kiem soat: protonvpn.exe mo duoc? $okBefore" | Add-Content $out2 -Encoding UTF8
    if ($okBefore) { Stop-Process -Id $t.Id -Force -ErrorAction SilentlyContinue }
    Start-Sleep 1

    $ctl = Start-Process python -ArgumentList @("-m", "agent.filters.app_control") -WorkingDirectory $repo -PassThru
    Start-Sleep 4
    if ($ctl.HasExited) { throw "Bộ kiểm soát ứng dụng (python) đã thoát sớm. Xem lỗi trong cửa sổ python." }
    $b = Start-Process $fake -PassThru
    $t0 = Get-Date
    "Mo protonvpn.exe PID=$($b.Id) luc $($t0.ToString('HH:mm:ss'))" | Add-Content $out2 -Encoding UTF8
    # Đo thời gian tới khi bị đóng (bộ kiểm soát quét định kỳ; lượt quét đầu có thể chậm hơn)
    while (-not $b.HasExited -and ((Get-Date) - $t0).TotalSeconds -lt 15) { Start-Sleep -Milliseconds 250 }
    $sec = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    if ($b.HasExited) { "Bi dong sau $sec giay (ky vong: bi dong)" | Add-Content $out2 -Encoding UTF8 }
    else { "Sau 15 giay protonvpn.exe VAN CHAY (ky vong: bi dong)" | Add-Content $out2 -Encoding UTF8 }
    Get-Content $out2
    Wait-Shot "Xếp cửa sổ python (dòng [CHẶN] app: protonvpn.exe ... Quy định an toàn của OpenGuard Kids) cạnh cửa sổ này rồi chụp. Đặt tên m3_vpn_07_vpn_app_blocked.png" "m3_vpn_07_vpn_app_blocked.png"

    # ---------------- Phần 3: ứng dụng VPN bị đổi tên (giới hạn đã biết) ----------------
    Write-Host "=== Phần 3. Ứng dụng VPN bị đổi tên tệp (kỳ vọng: KHÔNG bị chặn) ===" -ForegroundColor Cyan
    $ren = Join-Path $tmp "abc.exe"
    Copy-Item $fake $ren -Force
    Get-ChildItem $tmp -Directory | ForEach-Object {
        $m = Join-Path $_.FullName "protonvpn.exe.mui"
        if (Test-Path $m) { Copy-Item $m (Join-Path $_.FullName "abc.exe.mui") -Force }
    }
    $out3 = Join-Path $ev "m3_vpn_07b_renamed_vpn_not_blocked.txt"
    "=== M3 dong 4: ung dung VPN doi ten ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" | Set-Content $out3 -Encoding UTF8
    "Tep thu: $ren (cung noi dung voi protonvpn.exe, chi doi ten). Bo kiem soat van dang chay voi chinh sach mac dinh." | Add-Content $out3 -Encoding UTF8
    $c = Start-Process $ren -PassThru
    "Mo abc.exe PID=$($c.Id) luc $(Get-Date -Format HH:mm:ss)" | Add-Content $out3 -Encoding UTF8
    Start-Sleep 4
    $alive = -not $c.HasExited
    "Sau 4 giay: abc.exe con chay? $alive  (ky vong: True = KHONG bi chan, vi luat VPN chi khop theo ten)" | Add-Content $out3 -Encoding UTF8
    Get-Content $out3
    Wait-Shot "Chụp cửa sổ python (KHÔNG có dòng [CHẶN] mới cho abc.exe). Đặt tên m3_vpn_07b_renamed_vpn_not_blocked.png" "m3_vpn_07b_renamed_vpn_not_blocked.png"
    if ($alive) { Stop-Process -Id $c.Id -Force -ErrorAction SilentlyContinue }
}
finally {
    if ($px)  { Stop-Process -Id $px.Id  -Force -ErrorAction SilentlyContinue }
    if ($ctl) { Stop-Process -Id $ctl.Id -Force -ErrorAction SilentlyContinue }
    Start-Sleep 1
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Đã tắt bộ lọc, bộ kiểm soát và xoá tệp tạm. Kết quả ở tests\evidence\m3_vpn_06_*.txt, m3_vpn_07*.txt" -ForegroundColor Green
}
