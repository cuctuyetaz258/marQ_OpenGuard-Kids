<#
.SYNOPSIS
  Bằng chứng F2: chặn ứng dụng thật theo tên + SHA-256, kể cả bản đã đổi tên.
  Không đổi cấu hình mạng. Tự thử nhiều ứng dụng có sẵn của Windows và dùng cái đầu tiên chạy được khi bị chép ra chỗ khác.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_A2_app_block.ps1
#>
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ev   = Join-Path $repo "tests\evidence"
$tmp  = Join-Path $env:TEMP "ogk_test"
$log  = Join-Path $ev "f2_app_blocked_real.txt"
$sys  = Join-Path $env:SystemRoot "System32"
Set-Location $repo

function Log([string]$s) { Write-Host $s; Add-Content -Path $log -Value $s -Encoding UTF8 }

# Chép exe thành game.exe, kèm file ngôn ngữ .mui (đặt tên theo tên mới) để bản sao chạy được
function Copy-WithMui([string]$name, [string]$dest) {
    if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
    New-Item -ItemType Directory -Force $dest | Out-Null
    Copy-Item (Join-Path $sys $name) (Join-Path $dest "game.exe") -Force
    Get-ChildItem $sys -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $mui = Join-Path $_.FullName "$name.mui"
        if (Test-Path $mui) {
            $d = Join-Path $dest $_.Name
            New-Item -ItemType Directory -Force $d | Out-Null
            Copy-Item $mui (Join-Path $d "game.exe.mui") -Force
        }
    }
    return (Join-Path $dest "game.exe")
}

Write-Host "=== A2. Chặn ứng dụng theo tên + SHA-256 ===" -ForegroundColor Cyan
$candidates = @("charmap.exe", "eudcedit.exe", "winver.exe", "msinfo32.exe", "dxdiag.exe")
$app = $null; $copy = $null
foreach ($c in $candidates) {
    if (-not (Test-Path (Join-Path $sys $c))) { continue }
    $cp = Copy-WithMui $c $tmp
    $t = Start-Process $cp -PassThru
    Start-Sleep 3
    if (-not $t.HasExited) {
        Stop-Process -Id $t.Id -Force -ErrorAction SilentlyContinue
        $app = $c; $copy = $cp
        Write-Host "Dùng ứng dụng thử: $c (bản sao game.exe mở được)" -ForegroundColor Green
        break
    }
    Write-Host "  $c : bản sao không mở được, thử cái khác..."
}
if (-not $app) {
    Write-Warning "Không ứng dụng nào trong danh sách chạy được khi chép ra ngoài. Gửi màn hình này cho Claude."
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    exit 1
}
Start-Sleep 1

$src = Join-Path $sys $app
$h = (Get-FileHash $src -Algorithm SHA256).Hash.ToLower()
$p = Get-Content (Join-Path $repo "agent\filters\data\sample_policy.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$p.blocked_apps = @(@{ name = $app; sha256 = $h; label = "Ứng dụng thử nghiệm ($app)" })
$policy = Join-Path $tmp "policy_app.json"
[IO.File]::WriteAllText($policy, ($p | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding $false))

Set-Content -Path $log -Value "=== A2. CHAN UNG DUNG THAT ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" -Encoding UTF8
Log "Chinh sach thu: chan $app, sha256=$h"
Log "Ban doi ten: $copy (sha256=$((Get-FileHash $copy -Algorithm SHA256).Hash.ToLower()))"

$ctl = Start-Process python -ArgumentList @("-m", "agent.filters.app_control", "--policy", "`"$policy`"") `
    -WorkingDirectory $repo -PassThru
try {
    Start-Sleep 4
    if ($ctl.HasExited) { throw "Tiến trình kiểm soát ứng dụng (python) đã thoát sớm. Xem lỗi trong cửa sổ python." }
    $a = Start-Process $src  -PassThru; Log "Mo $app (ban goc) PID=$($a.Id) luc $(Get-Date -Format HH:mm:ss)"
    Start-Sleep 3
    $b = Start-Process $copy -PassThru; Log "Mo game.exe (ban doi ten) PID=$($b.Id) luc $(Get-Date -Format HH:mm:ss)"
    Start-Sleep 3
    Log "Sau 3 giay: $app con chay? $(-not $a.HasExited) | game.exe con chay? $(-not $b.HasExited)"
    Log "(Ky vong: ca hai False = da bi ket thuc)"
    Write-Host ""
    Write-Host ">>> Xếp cửa sổ python (thông báo chặn) cạnh cửa sổ này rồi chụp. Đổi tên ảnh thành f2_app_blocked_real.png" -ForegroundColor Yellow
    Read-Host "    Chụp xong (Win+PrtScn) thì nhấn Enter" | Out-Null
} finally {
    Stop-Process -Id $ctl.Id -Force -ErrorAction SilentlyContinue
    Start-Sleep 1
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Đã tắt kiểm soát ứng dụng và xoá tệp tạm. Kết quả: $log" -ForegroundColor Green
}
