<#
.SYNOPSIS
  Tắt bộ lọc DNS của OpenGuard Kids: khôi phục DNS gốc, gỡ luật tường lửa và chính sách DoH.
  Dùng khi gỡ cài đặt hợp pháp (cần quyền Administrator = mật khẩu của phụ huynh).
#>
$ErrorActionPreference = "Stop"
$dataDir = Join-Path $env:ProgramData "OpenGuardKids"
$backup = Join-Path $dataDir "dns_backup.json"

if (Test-Path $backup) {
    foreach ($a in (Get-Content $backup -Raw | ConvertFrom-Json)) {
        $servers = @($a.v4) + @($a.v6) | Where-Object { $_ }
        if ($servers.Count -gt 0) {
            Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ServerAddresses $servers -ErrorAction SilentlyContinue
        } else {
            Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ResetServerAddresses -ErrorAction SilentlyContinue
        }
        Write-Host "Card '$($a.name)': đã khôi phục DNS gốc"
    }
    Remove-Item $backup
} else {
    Get-NetAdapter | Where-Object Status -eq "Up" | ForEach-Object {
        Set-DnsClientServerAddress -InterfaceIndex $_.ifIndex -ResetServerAddresses
    }
    Write-Host "Không có bản sao lưu: đã đặt DNS về tự động (DHCP)."
}
Remove-NetFirewallRule -Group "OpenGuardKids" -ErrorAction SilentlyContinue
Remove-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Google\Chrome" -Name DnsOverHttpsMode -ErrorAction SilentlyContinue
Remove-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Microsoft\Edge" -Name DnsOverHttpsMode -ErrorAction SilentlyContinue
Remove-Item -Path "HKLM:\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS" -Recurse -ErrorAction SilentlyContinue
Clear-DnsClientCache
Write-Host "Đã tắt bộ lọc DNS."
