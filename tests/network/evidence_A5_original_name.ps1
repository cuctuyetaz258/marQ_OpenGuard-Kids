<#
.SYNOPSIS
  Kiểm chứng chặn ứng dụng bị đổi tên bằng TÊN GỐC ghi trong tệp (OriginalFilename).
    Phần 1: liệt kê tên gốc của charmap.exe và các tệp .exe của Cloudflare WARP (nếu có cài),
            so sánh giá trị Windows đọc với giá trị bộ lọc (agent/filters/pe_info.py) đọc.
    Phần 2: luật chỉ có TÊN "charmap.exe" (không có SHA-256); chạy bản sao đổi tên abc.exe.
    Phần 3: (nếu có WARP) chép thư mục WARP, đổi tên giao diện thành hoc_toan.exe, chạy với chính sách mặc định.
  Không đổi DNS/tường lửa. Không cài/gỡ gì. -Auto: tự chụp màn hình, không dừng chờ Enter.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_A5_original_name.ps1 -Auto
#>
param([switch]$Auto)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ev   = Join-Path $repo "tests\evidence"
$tmp  = Join-Path $env:TEMP "ogk_orig_test"
$sys  = Join-Path $env:SystemRoot "System32"
$log  = Join-Path $ev "m3_vpn_09_original_name.txt"
$warpDir = Join-Path $env:ProgramFiles "Cloudflare\Cloudflare WARP"
Set-Location $repo

function Log([string]$s) { Write-Host $s; Add-Content -Path $log -Value $s -Encoding UTF8 }
function Save-Screen([string]$name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $vs = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $bmp = New-Object System.Drawing.Bitmap $vs.Width, $vs.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($vs.Left, $vs.Top, 0, 0, $bmp.Size)
    $bmp.Save((Join-Path $ev $name), [System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()
    Log "  (da chup man hinh: $name)"
}
function Shot([string]$msg, [string]$name) {
    Write-Host ">>> $msg" -ForegroundColor Yellow
    if ($Auto) { Start-Sleep 2; Save-Screen $name } else { Read-Host "    Chụp (Win+PrtScn), đặt tên $name rồi nhấn Enter" | Out-Null }
}
function OrigPy([string]$path) {
    (& python -c "import sys; sys.path.insert(0, sys.argv[1]); from agent.filters.pe_info import original_filename; print(original_filename(sys.argv[2]))" $repo $path 2>&1 | Out-String).Trim()
}
function WaitClosed($p, [int]$max = 15) {
    $t0 = Get-Date
    while (-not $p.HasExited -and ((Get-Date) - $t0).TotalSeconds -lt $max) { Start-Sleep -Milliseconds 250 }
    if ($p.HasExited) { "BI DONG sau {0:N1} giay" -f ((Get-Date) - $t0).TotalSeconds } else { "VAN CHAY sau $max giay" }
}
function Copy-WithMui([string]$src, [string]$destExe) {
    Copy-Item $src $destExe -Force
    $n = Split-Path $src -Leaf; $newName = Split-Path $destExe -Leaf; $dir = Split-Path $destExe
    Get-ChildItem (Split-Path $src) -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $mui = Join-Path $_.FullName "$n.mui"
        if (Test-Path $mui) { $d = Join-Path $dir $_.Name; New-Item -ItemType Directory -Force $d | Out-Null; Copy-Item $mui (Join-Path $d "$newName.mui") -Force }
    }
}

if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
New-Item -ItemType Directory -Force $tmp | Out-Null
Set-Content $log "=== M3: chan ung dung doi ten bang ten goc OriginalFilename ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" -Encoding UTF8

$ctl = $null; $p2 = $null; $p3 = $null
try {
    # ---------------- Phần 1 ----------------
    Log ""; Log "===== PHAN 1. Ten goc ghi trong tep: Windows doc / bo loc doc ====="
    $files = @(Join-Path $sys "charmap.exe")
    if (Test-Path $warpDir) { $files += @(Get-ChildItem $warpDir -Filter *.exe | ForEach-Object FullName) }
    else { Log "Khong thay WARP tai $warpDir (bo qua cac tep WARP)" }
    foreach ($f in $files) {
        $vi = (Get-Item $f).VersionInfo
        Log ("{0,-28} Windows: OriginalFilename='{1}' Product='{2}' | Bo loc doc: '{3}'" -f (Split-Path $f -Leaf), $vi.OriginalFilename, $vi.ProductName, (OrigPy $f))
    }

    # ---------------- Phần 2 ----------------
    Log ""; Log "===== PHAN 2. Luat CHI CO TEN 'charmap.exe' (khong co SHA-256), chay ban doi ten abc.exe ====="
    $abc = Join-Path $tmp "abc.exe"
    Copy-WithMui (Join-Path $sys "charmap.exe") $abc
    $pol = Get-Content (Join-Path $repo "agent\filters\data\sample_policy.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    $pol.blocked_apps = @(@{ name = "charmap.exe"; label = "Bản đồ ký tự (thử nghiệm, luật chỉ có tên)" })
    $polFile = Join-Path $tmp "policy_name_only.json"
    [IO.File]::WriteAllText($polFile, ($pol | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding $false))
    Log "Ban doi ten: abc.exe, ten goc trong tep: '$(OrigPy $abc)'"
    $ctl = Start-Process python -ArgumentList @("-X", "utf8", "-m", "agent.filters.app_control", "--policy", "`"$polFile`"") -WorkingDirectory $repo -PassThru
    Start-Sleep 5
    if ($ctl.HasExited) { throw "Bộ kiểm soát thoát sớm, xem lỗi trong cửa sổ python." }
    $p2 = Start-Process $abc -PassThru
    Log "Mo abc.exe PID=$($p2.Id) luc $(Get-Date -Format HH:mm:ss) -> $(WaitClosed $p2)  (ky vong: BI DONG)"
    Shot "Chụp cửa sổ python: dòng [CHẶN] app: abc.exe ... đã được đổi tên" "m3_vpn_09a_renamed_by_original_name.png"
    Stop-Process -Id $ctl.Id -Force -ErrorAction SilentlyContinue; $ctl = $null; Start-Sleep 1

    # ---------------- Phần 3 ----------------
    Log ""; Log "===== PHAN 3. Ban sao giao dien WARP doi ten hoc_toan.exe, chinh sach MAC DINH ====="
    $ui = Join-Path $warpDir "Cloudflare WARP.exe"
    if (-not (Test-Path $ui)) { Log "Khong co '$ui' -> bo qua phan 3" }
    else {
        $copyDir = Join-Path $tmp "warp_copy"
        Copy-Item $warpDir $copyDir -Recurse -Force
        $hoc = Join-Path $copyDir "hoc_toan.exe"
        Rename-Item (Join-Path $copyDir "Cloudflare WARP.exe") "hoc_toan.exe"
        Log "Ban sao: $hoc, ten goc trong tep: '$(OrigPy $hoc)'"
        # Đối chứng: chưa bật kiểm soát thì bản sao có tự đứng được không (ứng dụng chỉ cho 1 cửa sổ có thể tự thoát)
        $b0 = Start-Process $hoc -PassThru; Start-Sleep 6
        $alone = -not $b0.HasExited
        Log "Doi chung (chua bat kiem soat): hoc_toan.exe con chay sau 6 giay? $alone"
        if ($alone) { Stop-Process -Id $b0.Id -Force -ErrorAction SilentlyContinue; Start-Sleep 2 }
        else { Log "=> Ban sao tu thoat khi chua co kiem soat: ket qua phan 3 KHONG dung de ket luan." }
        $ctl = Start-Process python -ArgumentList @("-X", "utf8", "-m", "agent.filters.app_control") -WorkingDirectory $repo -PassThru
        Start-Sleep 6
        $p3 = Start-Process $hoc -PassThru
        Log "Mo hoc_toan.exe PID=$($p3.Id) luc $(Get-Date -Format HH:mm:ss) -> $(WaitClosed $p3)  (ky vong: BI DONG)"
        Shot "Chụp cửa sổ python: dòng [CHẶN] app: hoc_toan.exe ... đã được đổi tên" "m3_vpn_09b_warp_copy_renamed.png"
    }
}
finally {
    foreach ($p in @($p2, $p3)) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
    if ($ctl) { Stop-Process -Id $ctl.Id -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*agent.filters.app_control*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep 1
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Log ""; Log "Da tat bo kiem soat va xoa tep tam ($tmp ton tai? $(Test-Path $tmp))."
}
