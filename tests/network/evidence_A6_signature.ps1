<#
.SYNOPSIS
  Kiem chung nhan dien ung dung VPN bang CHU KY SO Authenticode (agent/filters/authenticode.py).
    Phan 1: bang doi chieu chu ky: Get-AuthenticodeSignature / bo loc doc / ProductName / thoi gian doc.
    Phan 2: chep thu muc WARP, doi ten "Cloudflare WARP.exe" thanh hoc_toan.exe, chay voi chinh sach MAC DINH.
    Phan 3: ung dung co chu ky hop le KHONG thuoc danh sach (ban sao python.exe doi ten) -> khong bi dong.
  Khong doi DNS/tuong lua/registry/dich vu. Khong cai/go gi. Luon don dep trong finally.
  Anh: chup DUNG cua so console cua bo kiem soat (khong chup toan man hinh).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_A6_signature.ps1 -Auto
#>
param([switch]$Auto)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ev   = Join-Path $repo "tests\evidence"
$tmp  = Join-Path $env:TEMP "ogk_sig_test"
$log  = Join-Path $ev "m3_vpn_10_signature.txt"
$warpDir = Join-Path $env:ProgramFiles "Cloudflare\Cloudflare WARP"
$pyExe = (Get-Command python).Source
Set-Location $repo

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class OgkWin {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int hh, bool repaint);
    [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, string title);
    [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr h, int attr, out RECT r, int size);
}
"@
[OgkWin]::SetProcessDPIAware() | Out-Null

function Log([string]$s) { Write-Host $s; Add-Content -Path $log -Value $s -Encoding UTF8 }

$ctlTitle = "OpenGuard Kids - bo kiem soat ung dung (chinh sach mac dinh)"

function Start-Controller([string]$teeFile) {
    # Cua so console RIENG (conhost) de co handle cua so; Tee-Object ghi lai log de doc dong [CHAN].
    $inner = @"
`$h = `$Host.UI.RawUI
`$h.WindowTitle = '$ctlTitle'
try { `$h.BufferSize = New-Object Management.Automation.Host.Size(150, 3000); `$h.WindowSize = New-Object Management.Automation.Host.Size(150, 45) } catch {}
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Set-Location -LiteralPath '$repo'
python -X utf8 -u -m agent.filters.app_control 2>&1 | Tee-Object -FilePath '$teeFile'
"@
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($inner))
    $p = Start-Process conhost.exe -ArgumentList "powershell.exe -NoProfile -ExecutionPolicy Bypass -EncodedCommand $enc" -WorkingDirectory $repo -PassThru
    $t0 = Get-Date
    while (((Get-Date) - $t0).TotalSeconds -lt 20) {
        Start-Sleep -Milliseconds 500
        if ((Test-Path $teeFile) -and ((Get-Content $teeFile -Raw -ErrorAction SilentlyContinue) -match "Đang giám sát")) { break }
    }
    return $p
}

function Stop-Controller($conhost) {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*agent.filters*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($conhost) {
        Get-CimInstance Win32_Process -Filter "ParentProcessId=$($conhost.Id)" |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Stop-Process -Id $conhost.Id -Force -ErrorAction SilentlyContinue
    }
}

function Shot-Window($conhost, [string]$name) {
    $hwnd = [IntPtr]::Zero
    # Cua so console thuoc conhost nhung MainWindowHandle cua conhost thuong = 0: tim theo tieu de.
    for ($i = 0; $i -lt 20 -and $hwnd -eq [IntPtr]::Zero; $i++) {
        $hwnd = [OgkWin]::FindWindow("ConsoleWindowClass", $ctlTitle)
        if ($hwnd -eq [IntPtr]::Zero) { $hwnd = [OgkWin]::FindWindow($null, $ctlTitle) }
        if ($hwnd -eq [IntPtr]::Zero) { $hwnd = (Get-Process -Id $conhost.Id -ErrorAction SilentlyContinue).MainWindowHandle }
        if ($hwnd -eq [IntPtr]::Zero) { Start-Sleep -Milliseconds 250 }
    }
    if ($hwnd -eq [IntPtr]::Zero) { Log "  KHONG tim thay cua so console -> khong chup $name"; return }
    [OgkWin]::ShowWindow($hwnd, 9) | Out-Null                       # SW_RESTORE
    [OgkWin]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero)              # nhan ALT de Windows cho doi cua so truoc
    [OgkWin]::SetForegroundWindow($hwnd) | Out-Null
    [OgkWin]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 800
    $fg = ([OgkWin]::GetForegroundWindow() -eq $hwnd)
    $r = New-Object OgkWin+RECT
    if ([OgkWin]::DwmGetWindowAttribute($hwnd, 9, [ref]$r, 16) -ne 0) { [OgkWin]::GetWindowRect($hwnd, [ref]$r) | Out-Null }  # 9 = DWMWA_EXTENDED_FRAME_BOUNDS
    $w = $r.Right - $r.Left; $hh = $r.Bottom - $r.Top
    $bmp = New-Object System.Drawing.Bitmap $w, $hh
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
    $bmp.Save((Join-Path $ev $name), [System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()
    Log "  (da chup DUNG cua so bo kiem soat: $name, ${w}x${hh} px, cua so o tren cung luc chup? $fg)"
}

function WaitClosed($p, [int]$max = 15) {
    $t0 = Get-Date
    while (-not $p.HasExited -and ((Get-Date) - $t0).TotalSeconds -lt $max) { Start-Sleep -Milliseconds 100 }
    if ($p.HasExited) { "BI DONG sau {0:N1} giay" -f ((Get-Date) - $t0).TotalSeconds } else { "VAN CHAY sau $max giay" }
}

function Log-ControllerLines([string]$teeFile, [string]$pattern) {
    $lines = @(Get-Content $teeFile -ErrorAction SilentlyContinue | Where-Object { $_ -match $pattern })
    if ($lines.Count -eq 0) { Log "  (khong co dong nao khop '$pattern' trong log bo kiem soat)" }
    foreach ($l in $lines) { Log "  log> $l" }
    return $lines
}

if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
New-Item -ItemType Directory -Force $tmp | Out-Null
Set-Content $log "=== M3: nhan dien ung dung VPN bang CHU KY SO Authenticode ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" -Encoding UTF8

$ctl = $null; $procs = @()
try {
    # ---------------- Phan 1 ----------------
    Log ""; Log "===== PHAN 1. Bang doi chieu chu ky so (Windows doc / bo loc doc) ====="
    $files = @($pyExe, (Join-Path $env:SystemRoot "System32\charmap.exe"))
    if (Test-Path $warpDir) { $files += @(Get-ChildItem $warpDir -Filter *.exe | ForEach-Object FullName) }
    else { Log "Khong thay WARP tai $warpDir (bo qua cac tep WARP)" }
    $listFile = Join-Path $tmp "files.txt"
    [IO.File]::WriteAllLines($listFile, [string[]]$files, (New-Object Text.UTF8Encoding $false))
    $pyCode = @"
import sys, time, json
sys.path.insert(0, sys.argv[1])
from agent.filters.authenticode import signer_info
from agent.filters.pe_info import version_strings, original_filename
from agent.filters.app_control import AppMatcher
from agent.filters.policy import default_policy
m = AppMatcher(default_policy())
for p in open(sys.argv[2], encoding='utf-8').read().splitlines():
    t = time.perf_counter(); s = signer_info(p); ms = (time.perf_counter() - t) * 1000
    prod = version_strings(p).get('ProductName', '')
    hit = m.match('hoc_toan.exe', r'C:\Users\em\hoc_toan.exe', None, original_filename(p), s, prod)
    print(json.dumps({'path': p, 'valid': None if s is None else s.valid,
                      'publisher': None if s is None else s.publisher, 'product': prod, 'ms': ms,
                      'how': hit.how if hit else None}, ensure_ascii=False))
"@
    $pyFile = Join-Path $tmp "sig_table.py"
    [IO.File]::WriteAllText($pyFile, $pyCode, (New-Object Text.UTF8Encoding $false))
    $rows = & python -X utf8 $pyFile $repo $listFile | ForEach-Object { $_ | ConvertFrom-Json }
    Log ("{0,-20} | {1,-34} | {2,-36} | {3,-22} | {4,8} | {5}" -f "Tep", "Get-AuthenticodeSignature (Status, CN)", "Bo loc doc (valid, publisher)", "ProductName", "ms doc", "Neu doi ten thanh hoc_toan.exe -> khop (how)")
    $sum = 0.0
    foreach ($row in $rows) {
        $sig = Get-AuthenticodeSignature -LiteralPath $row.path
        $cn = if ($sig.SignerCertificate) { $sig.SignerCertificate.GetNameInfo("SimpleName", $false) } else { "" }
        $mine = if ($null -eq $row.valid) { "None (khong co chu ky nhung)" } else { "valid=$($row.valid), '$($row.publisher)'" }
        $how = if ($row.how) { $row.how } else { "khong chan" }
        Log ("{0,-20} | {1,-34} | {2,-36} | {3,-22} | {4,8:N1} | {5}" -f (Split-Path $row.path -Leaf), "$($sig.Status) ($($sig.SignatureType)), '$cn'", $mine, "'$($row.product)'", $row.ms, $how)
        $sum += $row.ms
    }
    if ($rows.Count) { Log ("Trung binh thoi gian doc chu ky (signer_info, ca WinVerifyTrust): {0:N1} ms/tep tren {1} tep" -f ($sum / $rows.Count), $rows.Count) }
    Log "Ghi chu cot cuoi: mo phong goi AppMatcher.match voi ten 'hoc_toan.exe' + ten goc/chu ky/ProductName THAT cua tep (khong chay tep)."

    # ---------------- Phan 2 ----------------
    Log ""; Log "===== PHAN 2. Ban sao giao dien WARP doi ten hoc_toan.exe, chinh sach MAC DINH ====="
    $ui = Join-Path $warpDir "Cloudflare WARP.exe"
    if (-not (Test-Path $ui)) { Log "Khong co '$ui' -> bo qua phan 2" }
    else {
        $copyDir = Join-Path $tmp "warp_copy"
        Copy-Item $warpDir $copyDir -Recurse -Force
        $hoc = Join-Path $copyDir "hoc_toan.exe"
        Rename-Item (Join-Path $copyDir "Cloudflare WARP.exe") "hoc_toan.exe"
        $s2 = (& python -X utf8 -c "import sys; sys.path.insert(0, sys.argv[1]); from agent.filters.authenticode import signer_info; from agent.filters.pe_info import original_filename; print(signer_info(sys.argv[2]), '| ten goc:', original_filename(sys.argv[2]))" $repo $hoc | Out-String).Trim()
        Log "Ban sao: warp_copy\hoc_toan.exe -> bo loc doc: $s2"
        # Giao dien WARP chi cho chay 1 cua so: neu ban that dang mo, ban sao se chuyen viec cho no roi tu thoat
        # (lan chay truoc doi chung bi hong vi ly do nay). Dong ban that truoc khi doi chung.
        $realUi = @(Get-Process "Cloudflare WARP" -ErrorAction SilentlyContinue)
        if ($realUi.Count) {
            Log "Giao dien WARP that dang chay (PID $($realUi.Id -join ',')) -> dong no truoc khi doi chung (bo kiem soat cung se dong no)."
            $realUi | Stop-Process -Force -ErrorAction SilentlyContinue; Start-Sleep 2
        }
        $b0 = Start-Process $hoc -PassThru; Start-Sleep 6
        $alone = -not $b0.HasExited
        Log "Doi chung (chua bat kiem soat): hoc_toan.exe con chay sau 6 giay? $alone"
        if ($alone) { Stop-Process -Id $b0.Id -Force -ErrorAction SilentlyContinue; Start-Sleep 2 }
        else { Log "=> Ban sao tu thoat khi chua co kiem soat: ket qua phan 2 KHONG dung de ket luan." }
        $tee2 = Join-Path $tmp "controller_part2.log"
        $ctl = Start-Controller $tee2
        Start-Sleep 3
        $p2 = Start-Process $hoc -PassThru; $procs += $p2
        Log "Mo hoc_toan.exe PID=$($p2.Id) luc $(Get-Date -Format HH:mm:ss) -> $(WaitClosed $p2 15)  (ky vong: BI DONG)"
        Start-Sleep 2
        Log "Dong log bo kiem soat lien quan hoc_toan.exe:"
        $l2 = Log-ControllerLines $tee2 "hoc_toan"
        $howLine = $l2 | Where-Object { $_ -match "cách khớp: (\S+)" } | Select-Object -First 1
        if ($howLine -and $howLine -match "cách khớp: (\S+)") { Log "=> Cach khop (how) cua hoc_toan.exe: $($Matches[1])" } else { Log "=> Khong doc duoc cach khop (how) tu log" }
        Log "Cac dong [CHAN] khac trong log (vd tien trinh WARP that dang chay):"
        Log-ControllerLines $tee2 "^\[CHẶN\]" | Out-Null
        Shot-Window $ctl "m3_vpn_10a_signature_renamed_warp.png"

        # ---------------- Phan 3 ----------------
        Log ""; Log "===== PHAN 3. Ung dung co chu ky hop le KHONG thuoc danh sach: ban sao python.exe doi ten may_tinh_bo_tui.exe ====="
        $pyDir = Join-Path $tmp "py_copy"; New-Item -ItemType Directory -Force $pyDir | Out-Null
        $calc = Join-Path $pyDir "may_tinh_bo_tui.exe"
        Copy-Item $pyExe $calc
        Get-ChildItem (Split-Path $pyExe) -Filter *.dll | ForEach-Object { Copy-Item $_.FullName $pyDir }
        $s3 = (& python -X utf8 -c "import sys; sys.path.insert(0, sys.argv[1]); from agent.filters.authenticode import signer_info; from agent.filters.pe_info import version_strings; print(signer_info(sys.argv[2]), '| ProductName:', version_strings(sys.argv[2]).get('ProductName'))" $repo $calc | Out-String).Trim()
        Log "Ban sao: py_copy\may_tinh_bo_tui.exe -> bo loc doc: $s3"
        $env:PYTHONHOME = Split-Path $pyExe       # ban sao can thu vien chuan cua python goc
        $p3 = Start-Process $calc -ArgumentList '-c "import time; time.sleep(8)"' -WindowStyle Minimized -PassThru; $procs += $p3
        Remove-Item Env:\PYTHONHOME
        Log "Mo may_tinh_bo_tui.exe PID=$($p3.Id) luc $(Get-Date -Format HH:mm:ss) (tu thoat sau 8 giay neu khong bi dong)"
        $t0 = Get-Date
        while (-not $p3.HasExited -and ((Get-Date) - $t0).TotalSeconds -lt 12) { Start-Sleep -Milliseconds 100 }
        $life = ((Get-Date) - $t0).TotalSeconds
        $code = if ($p3.HasExited) { $p3.ExitCode } else { "(van chay)" }
        Log ("Tien trinh ket thuc sau {0:N1} giay, ma thoat = {1}  (ky vong: ~8 giay, ma 0 = KHONG bi dong)" -f $life, $code)
        Log "Dong log bo kiem soat lien quan may_tinh_bo_tui.exe:"
        $l3 = Log-ControllerLines $tee2 "may_tinh_bo_tui"
        if ($l3.Count -eq 0) { Log "=> Bo kiem soat KHONG chan may_tinh_bo_tui.exe" }
        Shot-Window $ctl "m3_vpn_10b_signature_no_false_block.png"
        Stop-Controller $ctl; $ctl = $null; Start-Sleep 1
        Log ""; Log "Toan bo log bo kiem soat (Tee-Object):"
        Get-Content $tee2 | ForEach-Object { Log "  log> $_" }
    }
}
finally {
    foreach ($p in $procs) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
    Get-Process hoc_toan, may_tinh_bo_tui -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Stop-Controller $ctl
    Start-Sleep 2
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    $left = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*agent.filters*" }).Count
    Log ""; Log "Don dep: python agent.filters con chay = $left; $tmp ton tai? $(Test-Path $tmp)"
}
