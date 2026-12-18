<#
.SYNOPSIS
  Bật bộ lọc DNS của OpenGuard Kids: chuyển DNS của mọi card mạng đang hoạt động sang 127.0.0.1.
.DESCRIPTION
  - Lưu DNS gốc vào C:\ProgramData\OpenGuardKids\upstream_dns.txt để DNS proxy dùng làm upstream
    (không gửi truy vấn cho bên thứ ba ngoài ý muốn) và để tắt bộ lọc khôi phục đúng như cũ.
  - Tuỳ chọn -BlockOutbound53: thêm luật tường lửa chặn trẻ đổi DNS sang 8.8.8.8 thủ công
    (chỉ chương trình python của agent được gửi gói tới cổng 53 bên ngoài).
  - Tuỳ chọn -DisableBrowserDoH: đặt chính sách trình duyệt tắt DNS-over-HTTPS (Chrome, Edge, Firefox).
  Cần chạy bằng quyền Administrator.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File agent\scripts\dns_enable.ps1 -BlockOutbound53 -DisableBrowserDoH
#>
param(
    [switch]$BlockOutbound53,
    [switch]$DisableBrowserDoH,
    [string]$AgentPython = (Get-Command python -ErrorAction SilentlyContinue).Source
)

$ErrorActionPreference = "Stop"
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "Hãy mở PowerShell bằng 'Run as administrator'."
}

$dataDir = Join-Path $env:ProgramData "OpenGuardKids"
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
$backup = Join-Path $dataDir "dns_backup.json"
$upstreamFile = Join-Path $dataDir "upstream_dns.txt"

$adapters = Get-NetAdapter | Where-Object Status -eq "Up"
$saved = @()
$upstreams = @()
foreach ($a in $adapters) {
    $v4 = (Get-DnsClientServerAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4).ServerAddresses
    $v6 = (Get-DnsClientServerAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv6).ServerAddresses
    $saved += [pscustomobject]@{ ifIndex = $a.ifIndex; name = $a.Name; v4 = $v4; v6 = $v6 }
    $upstreams += $v4 | Where-Object { $_ -and $_ -notlike "127.*" }
}
$utf8NoBom = New-Object System.Text.UTF8Encoding $false   # PS 5.1: -Encoding UTF8 luôn thêm BOM
if (-not (Test-Path $backup)) {   # chỉ sao lưu lần đầu, tránh ghi đè bằng 127.0.0.1
    [System.IO.File]::WriteAllText($backup, ($saved | ConvertTo-Json -Depth 4), $utf8NoBom)
} else {
    # Chạy lại khi card đã trỏ 127.0.0.1: lấy DNS gốc từ bản sao lưu, KHÔNG rơi về 1.1.1.1/8.8.8.8
    # (nếu không, tường lửa và upstream_dns.txt sẽ lệch nhau — lỗi 5 trong m3_script_bugs.txt).
    $fromBackup = foreach ($b in (Get-Content $backup -Raw | ConvertFrom-Json)) {
        @($b.v4) | Where-Object { $_ -and $_ -notlike "127.*" }
    }
    if (@($fromBackup).Count -gt 0) { $upstreams = @($fromBackup) }
}
if ($upstreams.Count -eq 0) {
    $upstreams = @("1.1.1.1", "8.8.8.8")
    Write-Warning "Không tìm thấy DNS gốc; dùng tạm 1.1.1.1, 8.8.8.8 làm upstream."
}
$upstreams = @($upstreams | Select-Object -Unique)
[System.IO.File]::WriteAllText($upstreamFile, ($upstreams -join "`n"), $utf8NoBom)
Write-Host "DNS gốc đã lưu: $($upstreams -join ', ')"

foreach ($a in $adapters) {
    Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ServerAddresses @("127.0.0.1", "::1")
    Write-Host "Card '$($a.Name)': DNS -> 127.0.0.1"
}
Clear-DnsClientCache

# Chỉ ACL SYSTEM/Administrators được ghi thư mục cấu hình (yêu cầu F5 "Đặc quyền cục bộ")
icacls $dataDir /inheritance:r /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F" "Users:(OI)(CI)RX" | Out-Null

if ($BlockOutbound53) {
    # Windows Firewall luôn ưu tiên luật Block hơn Allow, nên không thể "chặn tất cả trừ agent".
    # Cách làm: chặn cổng 53/853 tới MỌI địa chỉ, TRỪ các DNS upstream mà agent dùng.
    function ConvertTo-UInt32([string]$ip) {
        $b = ([System.Net.IPAddress]::Parse($ip)).GetAddressBytes(); [Array]::Reverse($b)
        return [BitConverter]::ToUInt32($b, 0)
    }
    function ConvertTo-IPString([uint32]$n) {
        $b = [BitConverter]::GetBytes($n); [Array]::Reverse($b)
        return ([System.Net.IPAddress]::new($b)).ToString()
    }
    $allowed = $upstreams | Where-Object { $_ -match '^\d+\.\d+\.\d+\.\d+$' } |
        ForEach-Object { ConvertTo-UInt32 $_ } | Sort-Object -Unique
    $ranges = @(); [uint64]$start = 0
    foreach ($n in $allowed) {
        if ($n -gt $start) { $ranges += "$(ConvertTo-IPString ([uint32]$start))-$(ConvertTo-IPString ([uint32]($n - 1)))" }
        $start = [uint64]$n + 1
    }
    if ($start -le [uint32]::MaxValue) { $ranges += "$(ConvertTo-IPString ([uint32]$start))-255.255.255.255" }

    # New-NetFirewallRule không nhận "::/0". Thử lần lượt các cách viết "mọi địa chỉ IPv6";
    # phạm vi đầy đủ trước, 2000::/3 (mọi địa chỉ unicast công cộng) là dự phòng.
    $ipv6Any = @("::-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff", "2000::/3")

    Remove-NetFirewallRule -Group "OpenGuardKids" -ErrorAction SilentlyContinue
    $failed = @()
    foreach ($proto in "UDP", "TCP") {
        # Mỗi luật một try/catch: một luật lỗi không được làm mất các luật còn lại (lỗi 2).
        try {
            New-NetFirewallRule -DisplayName "OGK - chan DNS thu cong IPv4 $proto" -Group "OpenGuardKids" `
                -Direction Outbound -Protocol $proto -RemotePort 53,853 -RemoteAddress $ranges `
                -Action Block -ErrorAction Stop | Out-Null
        } catch { $failed += "IPv4 $proto ($($_.Exception.Message))" }

        $ok6 = $false
        foreach ($addr in $ipv6Any) {
            try {
                New-NetFirewallRule -DisplayName "OGK - chan DNS thu cong IPv6 $proto" -Group "OpenGuardKids" `
                    -Direction Outbound -Protocol $proto -RemotePort 53,853 -RemoteAddress $addr `
                    -Action Block -ErrorAction Stop | Out-Null
                $ok6 = $true
                if ($addr -ne $ipv6Any[0]) { Write-Warning "Luật IPv6 $proto dùng phạm vi dự phòng $addr." }
                break
            } catch { $lastErr = $_.Exception.Message }
        }
        if (-not $ok6) { $failed += "IPv6 $proto ($lastErr)" }
    }

    $made = @(Get-NetFirewallRule -Group "OpenGuardKids" -ErrorAction SilentlyContinue)
    Write-Host "Luật tường lửa đã tạo: $($made.Count)/4"
    $made | ForEach-Object { Write-Host "  - $($_.DisplayName)" }
    if ($failed.Count -gt 0) {
        Write-Warning ("KHÔNG tạo được: " + ($failed -join "; ") + ". Không được kết luận đã chặn đủ 53/853.")
    } else {
        Write-Host "Đã chặn DNS (53) và DoT (853) qua UDP+TCP, IPv4+IPv6, trừ upstream: $($upstreams -join ', ')"
    }
}

if ($DisableBrowserDoH) {
    $policies = @{
        "HKLM:\SOFTWARE\Policies\Google\Chrome"    = @{ DnsOverHttpsMode = "off" }
        "HKLM:\SOFTWARE\Policies\Microsoft\Edge"   = @{ DnsOverHttpsMode = "off" }
    }
    foreach ($path in $policies.Keys) {
        New-Item -Path $path -Force | Out-Null
        foreach ($kv in $policies[$path].GetEnumerator()) {
            Set-ItemProperty -Path $path -Name $kv.Key -Value $kv.Value -Type String
        }
    }
    $ff = "HKLM:\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS"
    New-Item -Path $ff -Force | Out-Null
    Set-ItemProperty -Path $ff -Name "Enabled" -Value 0 -Type DWord
    Set-ItemProperty -Path $ff -Name "Locked" -Value 1 -Type DWord
    Write-Host "Đã đặt chính sách tắt DNS-over-HTTPS cho Chrome, Edge, Firefox (mở lại trình duyệt để áp dụng)."
}
Write-Host "Xong. Kiểm tra: nslookup tiktok.com  (kỳ vọng 0.0.0.0)"
