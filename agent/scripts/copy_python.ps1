<#
.SYNOPSIS
  Chép phần Python cần dùng vào thư mục của ứng dụng. install.ps1 gọi tệp này.
.DESCRIPTION
  Service chạy bằng quyền SYSTEM. Nếu nó dùng thư viện chuẩn ở nơi trẻ sửa được (ví dụ D:\Python) thì trẻ
  chiếm được quyền SYSTEM. Bản chép nằm trong Program Files nên trẻ chỉ đọc được.
  Bỏ qua gói cài thêm (site-packages), bộ test và tài liệu.
#>
param(
    [Parameter(Mandatory = $true)][string]$Source,
    [Parameter(Mandatory = $true)][string]$Target
)
$ErrorActionPreference = "Stop"
$skip = "Doc", "include", "libs", "Scripts", "share", "Lib\site-packages", "Lib\test" | ForEach-Object { Join-Path $Source $_ }
# /XJ: không đi theo liên kết; tệp mới nhận quyền của thư mục đích, không mang theo quyền cũ
robocopy $Source $Target /E /XJ /XD $skip "__pycache__" /XF "pywintypes*.dll" "pythoncom*.dll" /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host "robocopy lỗi, mã $LASTEXITCODE"; exit 1 }
New-Item -ItemType Directory -Force -Path (Join-Path $Target "Lib\site-packages") | Out-Null

$prefix = "$(& (Join-Path $Target 'python.exe') -I -c 'import sys, ssl, sqlite3, tkinter, venv; print(sys.base_prefix)')".Trim()
if ($LASTEXITCODE -ne 0 -or $prefix -ne (Resolve-Path -LiteralPath $Target).ProviderPath) {
    Write-Host "Bản Python vừa chép không chạy độc lập được ($prefix)."
    exit 1
}
exit 0
