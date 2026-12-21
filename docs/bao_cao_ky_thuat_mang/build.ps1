# Biên dịch báo cáo: tạo docs/BaoCaoKyThuatMang.pdf
# Cần MiKTeX (https://miktex.org) hoặc TeX Live; lần đầu MiKTeX có thể hỏi cài thêm gói, chọn Install.
# Chạy:  powershell -ExecutionPolicy Bypass -File docs\bao_cao_ky_thuat_mang\build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
foreach ($i in 1..3) {   # chạy 3 lần để mục lục và số trang đúng
    xelatex -interaction=nonstopmode -halt-on-error main.tex | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Host "Lỗi biên dịch, xem main.log" -ForegroundColor Red; exit 1 }
}
Copy-Item main.pdf ..\BaoCaoKyThuatMang.pdf -Force
Remove-Item main.aux, main.log, main.toc, main.lof, main.out, main.pdf -ErrorAction SilentlyContinue
Write-Host "Đã tạo docs\BaoCaoKyThuatMang.pdf" -ForegroundColor Green
