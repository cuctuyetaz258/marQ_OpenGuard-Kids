<#
.SYNOPSIS
  Thu bằng chứng Phần A (KHÔNG đổi cấu hình mạng): ảnh kết quả pytest và chặn ứng dụng thật (tên + SHA-256, có bản đổi tên).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tests\network\evidence_A_app_block.ps1
#>
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ev   = Join-Path $repo "tests\evidence"
$tmp  = Join-Path $env:TEMP "ogk_test"
$log  = Join-Path $ev "f2_app_blocked_real.txt"
Set-Location $repo

function Wait-Shot([string]$msg) {
    Write-Host ""
    Write-Host ">>> $msg" -ForegroundColor Yellow
    Read-Host "    Chụp xong (Win+PrtScn) thì nhấn Enter" | Out-Null
}
function Log([string]$s) { Write-Host $s; Add-Content -Path $log -Value $s -Encoding UTF8 }

# ---------------- A1. pytest ----------------
Write-Host "=== A1. Chạy bộ kiểm thử ===" -ForegroundColor Cyan
python -m pytest tests -v
Wait-Shot "Chụp màn hình thấy dòng '24 passed'. Đổi tên ảnh thành pytest_result.png"

# ---------------- A2. chặn ứng dụng ----------------
Write-Host "=== A2. Chặn ứng dụng theo tên + SHA-256 ===" -ForegroundColor Cyan
Set-Content -Path $log -Value "=== A2. CHAN UNG DUNG THAT ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')) ===" -Encoding UTF8
New-Item -ItemType Directory -Force $tmp | Out-Null
$src  = Join-Path $env:SystemRoot "System32\charmap.exe"
$copy = Join-Path $tmp "game.exe"
Copy-Item $src $copy -Force

# Kiểm tra bản đổi tên mở được khi CHƯA bật kiểm soát
$t = Start-Process $copy -PassThru
Start-Sleep 2
if ($t.HasExited) {
    Write-Warning "Bản sao game.exe không mở được trên máy này. Dừng lại và báo cho Claude để đổi sang ứng dụng khác."
    exit 1
}
Stop-Process -Id $t.Id -Force

$h = (Get-FileHash $src -Algorithm SHA256).Hash.ToLower()
$p = Get-Content (Join-Path $repo "agent\filters\data\sample_policy.json") -Raw | ConvertFrom-Json
$p.blocked_apps = @(@{ name = "charmap.exe"; sha256 = $h; label = "Bản đồ ký tự (ứng dụng thử nghiệm)" })
$policy = Join-Path $tmp "policy_app.json"
[IO.File]::WriteAllText($policy, ($p | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding $false))
Log "Chinh sach thu: chan charmap.exe, sha256=$h"
Log "Ban doi ten: $copy (sha256=$((Get-FileHash $copy -Algorithm SHA256).Hash.ToLower()))"

$ctl = Start-Process python -ArgumentList @("-m", "agent.filters.app_control", "--policy", "`"$policy`"") `
    -WorkingDirectory $repo -PassThru
try {
    Start-Sleep 4
    $a = Start-Process $src  -PassThru; Log "Mo charmap.exe (ban goc) PID=$($a.Id) luc $(Get-Date -Format HH:mm:ss)"
    Start-Sleep 3
    $b = Start-Process $copy -PassThru; Log "Mo game.exe (ban doi ten) PID=$($b.Id) luc $(Get-Date -Format HH:mm:ss)"
    Start-Sleep 3
    Log "Sau 3 giay: charmap.exe con chay? $(-not $a.HasExited) | game.exe con chay? $(-not $b.HasExited)"
    Log "(Ky vong: ca hai False = da bi ket thuc)"
    Wait-Shot "Xếp cửa sổ python (thông báo chặn) cạnh cửa sổ này rồi chụp. Đổi tên ảnh thành f2_app_blocked_real.png"
} finally {
    Stop-Process -Id $ctl.Id -Force -ErrorAction SilentlyContinue
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Đã tắt kiểm soát ứng dụng và xoá tệp tạm. Kết quả: $log" -ForegroundColor Green
}
