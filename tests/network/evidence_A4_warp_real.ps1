<#
.SYNOPSIS
  Kiểm chứng lại M3 dòng 4 với Cloudflare WARP THẬT, sau khi đã thêm chặn trang VPN và app VPN.
    Phần C: bật bộ lọc DNS cho cả máy rồi thử kết nối WARP (bộ lọc chặn cloudflareclient.com).
    Phần A: bộ kiểm soát ứng dụng chạy quyền ADMIN có đóng được WARP (giao diện + warp-svc.exe) không.
    Phần B: bộ kiểm soát chạy quyền SYSTEM (mô phỏng Windows Service của TV1) có đóng được không.
  ĐIỀU KIỆN: người dùng đã TỰ cài WARP, tự đồng ý điều khoản và đã bấm Connect ít nhất 1 lần.
  Script KHÔNG cài/gỡ WARP. Luôn tự khôi phục mạng khi kết thúc. Chạy bằng PowerShell "Run as administrator".
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_A4_warp_real.ps1 -Auto
#>
param([switch]$Auto)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ev   = Join-Path $repo "tests\evidence"
$log  = Join-Path $ev "m3_vpn_08_warp_retest.txt"
$task = "OGK_AppControl_SYSTEM_Test"
Set-Location $repo

function Log([string]$s) { Write-Host $s; Add-Content -Path $log -Value $s -Encoding UTF8 }
function Save-Screen([string]$name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $vs = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $bmp = New-Object System.Drawing.Bitmap $vs.Width, $vs.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($vs.Left, $vs.Top, 0, 0, $bmp.Size)
    $bmp.Save((Join-Path $ev $name), [System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()
    Log "  (đã chụp màn hình: $name)"
}
function Shot([string]$msg, [string]$name) {
    Write-Host ">>> $msg" -ForegroundColor Yellow
    if ($Auto) { Start-Sleep 2; Save-Screen $name }
    else { Read-Host "    Chụp (Win+PrtScn), đặt tên $name rồi nhấn Enter" | Out-Null }
}
function Warp([string]$cmd) { try { (& $warpCli $cmd 2>&1 | Out-String).Trim() } catch { "loi: $_" } }
# warp=on nghĩa là lưu lượng đang đi trong đường hầm WARP (trang của Cloudflare tự báo)
function Trace() {
    $t = cmd /c "curl.exe -s --max-time 8 https://www.cloudflare.com/cdn-cgi/trace 2>&1" | Out-String
    $w = ([regex]::Match($t, "warp=(\w+)")).Groups[1].Value
    if (-not $w) { $w = "khong lay duoc" }
    return $w
}
function Discord() { (cmd /c "curl.exe -s -o NUL -w ""%{http_code}"" --max-time 8 https://discord.com/ 2>&1" | Out-String).Trim() }
function WarpProcs() {
    Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like "*Cloudflare*" } | ForEach-Object {
        $o = Invoke-CimMethod -InputObject $_ -MethodName GetOwner -ErrorAction SilentlyContinue
        "{0} (PID {1}, chay boi {2})" -f $_.Name, $_.ProcessId, $(if ($o.User) { "$($o.Domain)\$($o.User)" } else { "SYSTEM/khong doc duoc" })
    }
}
function State([string]$label) {
    Log "--- $label ---"
    Log ("warp-cli status : " + ((Warp "status") -replace "\s+", " "))
    Log ("cdn-cgi/trace   : warp=" + (Trace))
    Log ("https://discord.com -> HTTP " + (Discord))
    Log "Tien trinh Cloudflare:"
    (WarpProcs) | ForEach-Object { Log "   $_" }
}

# ---------- Kiểm tra điều kiện ----------
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { throw "Cần chạy PowerShell bằng 'Run as administrator'." }
$warpCli = Join-Path $env:ProgramFiles "Cloudflare\Cloudflare WARP\warp-cli.exe"
if (-not (Test-Path $warpCli)) { $c = Get-Command warp-cli -ErrorAction SilentlyContinue; if ($c) { $warpCli = $c.Source } }
if (-not (Test-Path $warpCli)) { throw "Chưa thấy WARP (warp-cli.exe). Người dùng cần tự cài WARP và đồng ý điều khoản trước." }
$python = (Get-Command python).Source
# Tài khoản SYSTEM không thấy thư viện cài riêng cho người dùng (psutil): chỉ đường cho nó
$psutilDir = (& $python -c "import psutil, os; print(os.path.dirname(os.path.dirname(psutil.__file__)))" 2>$null | Out-String).Trim()

Set-Content $log "=== M3 dong 4: thu lai voi Cloudflare WARP that ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" -Encoding UTF8
Log "warp-cli: $warpCli"
Log ("Phien ban: " + (Warp "--version"))
Log "Dich vu Windows cua WARP:"
Get-Service | Where-Object { $_.DisplayName -like "*Cloudflare*" -or $_.Name -like "*warp*" } | ForEach-Object {
    $r = (sc.exe qfailure $_.Name | Out-String) -replace "\s+", " "
    Log "   $($_.Name) [$($_.DisplayName)] trang thai=$($_.Status) kieu khoi dong=$($_.StartType)"
    Log "   cau hinh tu khoi dong lai khi loi: $r"
}

$px = $null; $ctl = $null
try {
    # ============ Phần C: bộ lọc DNS bật trước, rồi thử kết nối WARP ============
    Log ""; Log "===== PHAN C. Bo loc DNS bat truoc, tre thu ket noi WARP ====="
    Warp "disconnect" | Out-Null; Start-Sleep 5
    State "WARP da ngat, chua bat bo loc"
    & powershell -ExecutionPolicy Bypass -File (Join-Path $repo "agent\scripts\dns_enable.ps1") -BlockOutbound53 | Out-Null
    $px = Start-Process python -ArgumentList @("-m", "agent.filters", "--no-apps") -WorkingDirectory $repo -PassThru
    Start-Sleep 5; Clear-DnsClientCache
    Log ("Bo loc: discord.com -> " + ((Resolve-DnsName discord.com -Type A -DnsOnly -ErrorAction SilentlyContinue).IPAddress -join ","))
    Log ("Bo loc: api.cloudflareclient.com -> " + ((Resolve-DnsName api.cloudflareclient.com -Type A -DnsOnly -ErrorAction SilentlyContinue).IPAddress -join ","))
    Log "Ra lenh: warp-cli connect (cho 25 giay)"
    Warp "connect" | Out-Null; Start-Sleep 25
    State "Sau khi thu ket noi WARP khi bo loc dang bat"
    Shot "Chụp cửa sổ python bộ lọc (tìm dòng [CHẶN] ... cloudflareclient.com) và cửa sổ này" "m3_vpn_08a_warp_connect_with_filter.png"
    Warp "disconnect" | Out-Null; Start-Sleep 3
    Stop-Process -Id $px.Id -Force -ErrorAction SilentlyContinue; $px = $null
    & powershell -ExecutionPolicy Bypass -File (Join-Path $repo "agent\scripts\dns_disable.ps1") | Out-Null
    Start-Sleep 3

    # ============ Phần A: bộ kiểm soát ứng dụng quyền ADMIN ============
    Log ""; Log "===== PHAN A. Bo kiem soat ung dung chay quyen ADMIN ====="
    $ui = Join-Path (Split-Path $warpCli) "Cloudflare WARP.exe"
    if (Test-Path $ui) { try { Start-Process $ui } catch {} }
    Warp "connect" | Out-Null; Start-Sleep 15
    State "Truoc khi bat kiem soat (WARP da ket noi)"
    $ctl = Start-Process python -ArgumentList @("-X", "utf8", "-m", "agent.filters.app_control") -WorkingDirectory $repo -PassThru
    Start-Sleep 15
    State "Sau 15 giay bo kiem soat quyen ADMIN chay"
    Shot "Chụp cửa sổ python bộ kiểm soát (dòng [CHẶN] app / KHÔNG đóng được) và cửa sổ này" "m3_vpn_08b_admin_app_control.png"
    Stop-Process -Id $ctl.Id -Force -ErrorAction SilentlyContinue; $ctl = $null
    Start-Sleep 10
    State "10 giay sau khi tat bo kiem soat (Windows co tu khoi dong lai dich vu khong?)"

    # ============ Phần B: bộ kiểm soát quyền SYSTEM (mô phỏng Windows Service) ============
    Log ""; Log "===== PHAN B. Bo kiem soat ung dung chay quyen SYSTEM (Task Scheduler) ====="
    Warp "connect" | Out-Null; Start-Sleep 10
    State "Truoc khi bat kiem soat SYSTEM"
    $sysLog = Join-Path $ev "m3_vpn_08c_system_app_control_output.txt"
    $arg = "/c set `"PYTHONPATH=$psutilDir`" && cd /d `"$repo`" && `"$python`" -X utf8 -m agent.filters.app_control > `"$sysLog`" 2>&1"
    $act = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $arg
    $pr  = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $task -Action $act -Principal $pr -Force | Out-Null
    Start-ScheduledTask -TaskName $task
    Start-Sleep 20
    State "Sau 20 giay bo kiem soat quyen SYSTEM chay"
    Log "Dau ra cua bo kiem soat SYSTEM:"
    if (Test-Path $sysLog) { Get-Content $sysLog -Encoding UTF8 | ForEach-Object { Log "   $_" } }
    Start-Sleep 10
    State "Them 10 giay (Windows co tu khoi dong lai dich vu khong?)"
}
finally {
    Log ""; Log "===== DON DEP ====="
    if ($px)  { Stop-Process -Id $px.Id  -Force -ErrorAction SilentlyContinue }
    if ($ctl) { Stop-Process -Id $ctl.Id -Force -ErrorAction SilentlyContinue }
    try { Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue } catch {}
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*agent.filters*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    try { Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue } catch {}
    if ($warpCli -and (Test-Path $warpCli)) { & $warpCli disconnect 2>&1 | Out-Null }
    & powershell -ExecutionPolicy Bypass -File (Join-Path $repo "agent\scripts\dns_disable.ps1") | Out-Null
    Clear-DnsClientCache
    $g = (Resolve-DnsName google.com -Type A -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress
    if ($g) { Log "Mang da khoi phuc: google.com -> $g" } else { Log "CANH BAO: google.com chua phan giai duoc, chay lai agent\scripts\dns_disable.ps1" }
    Log ("Tac vu SYSTEM con ton tai? " + [bool](Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue))
    Log "WARP de o trang thai NGAT KET NOI. Viec go cai dat WARP do nguoi dung tu lam."
}
