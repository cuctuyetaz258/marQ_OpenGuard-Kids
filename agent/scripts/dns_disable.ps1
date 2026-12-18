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
        # Bước 1: trả card về tự động (DHCP). Lệnh này xoá cả 127.0.0.1 (IPv4) lẫn ::1 (IPv6);
        # bản cũ chỉ ghi IPv4 nên ::1 còn sót ở IPv6.
        Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ResetServerAddresses -ErrorAction SilentlyContinue
        # Bước 2: nếu DNS tự động khác bản sao lưu thì DNS gốc là DNS đặt tay (tĩnh): đặt lại đúng nó.
        # Nếu trùng thì để DHCP, không biến DNS của router thành DNS tĩnh.
        foreach ($fam in @(@{ af = "IPv4"; want = @($a.v4) }, @{ af = "IPv6"; want = @($a.v6) })) {
            $want = @($fam.want | Where-Object { $_ -and $_ -notlike "127.*" -and $_ -ne "::1" -and $_ -notlike "fec0:*" })
            if ($want.Count -eq 0) { continue }
            $now = @((Get-DnsClientServerAddress -InterfaceIndex $a.ifIndex -AddressFamily $fam.af -ErrorAction SilentlyContinue).ServerAddresses)
            if ((@($now) -join ",") -ne ($want -join ",")) {
                $keep = @((Get-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ErrorAction SilentlyContinue |
                    Where-Object AddressFamily -ne $(if ($fam.af -eq "IPv4") { 2 } else { 23 })).ServerAddresses |
                    Where-Object { $_ -and $_ -notlike "fec0:*" })
                Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ServerAddresses (@($want) + @($keep)) -ErrorAction SilentlyContinue
            }
        }
        $v4 = (Get-DnsClientServerAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue).ServerAddresses
        $v6 = (Get-DnsClientServerAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv6 -ErrorAction SilentlyContinue).ServerAddresses
        Write-Host "Card '$($a.name)': đã khôi phục DNS. IPv4=[$($v4 -join ', ')] IPv6=[$($v6 -join ', ')]"
    }
    Remove-Item $backup
} else {
    Get-NetAdapter | Where-Object Status -eq "Up" | ForEach-Object {
        Set-DnsClientServerAddress -InterfaceIndex $_.ifIndex -ResetServerAddresses
    }
    Write-Host "Không có bản sao lưu: đã đặt DNS về tự động (DHCP)."
}
# Quét cuối: card nào còn DNS trỏ về bộ lọc (127.0.0.1 / ::1) thì đặt lại tự động.
# Trường hợp này xảy ra khi một lần bật/tắt trước bị ngắt giữa chừng: bộ lọc đã tắt
# nhưng DNS IPv6 vẫn là ::1, Windows hỏi ::1 trước nên mọi trang web đều lỗi DNS.
Get-NetAdapter | ForEach-Object {
    $dns = @((Get-DnsClientServerAddress -InterfaceIndex $_.ifIndex -ErrorAction SilentlyContinue).ServerAddresses)
    if ($dns | Where-Object { $_ -eq "127.0.0.1" -or $_ -eq "::1" }) {
        Set-DnsClientServerAddress -InterfaceIndex $_.ifIndex -ResetServerAddresses -ErrorAction SilentlyContinue
        Write-Host "Card '$($_.Name)': còn DNS trỏ về bộ lọc ($($dns -join ', ')), đã đặt lại tự động."
    }
}
Clear-DnsClientCache
Remove-NetFirewallRule -Group "OpenGuardKids" -ErrorAction SilentlyContinue
Remove-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Google\Chrome" -Name DnsOverHttpsMode -ErrorAction SilentlyContinue
Remove-ItemProperty -Path "HKLM:\SOFTWARE\Policies\Microsoft\Edge" -Name DnsOverHttpsMode -ErrorAction SilentlyContinue
Remove-Item -Path "HKLM:\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS" -Recurse -ErrorAction SilentlyContinue
Clear-DnsClientCache
Write-Host "Đã tắt bộ lọc DNS."
