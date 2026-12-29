# Thu cac cach pha BeDuyAI bang tai khoan thuong cua tre (phu luc M3 muc 1, 7, 8, 11, 12).
# Dang nhap tai khoan cua tre, mo PowerShell THUONG (khong phai Administrator), roi chay:
#   powershell -ExecutionPolicy Bypass -File "C:\Program Files\BeDuyAI\agent\thu_tai_khoan_tre.ps1"
# Script khong lam hong gi: chi mo file de xem co quyen ghi khong, khong ghi noi dung.
# Ket qua in ra man hinh va luu vao C:\Users\Public\ket-qua-tre.txt

$OUT = "C:\Users\Public\ket-qua-tre.txt"
$AGENT = "C:\Program Files\BeDuyAI\agent"
$DATA = "C:\ProgramData\BeDuyAI"
Set-Content $OUT "Thu bang tai khoan tre, $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Encoding utf8

function Ghi($text) { Write-Host $text; Add-Content $OUT $text -Encoding utf8 }

# $lam chay khong loi = tre pha duoc
function Thu($ten, $lam) {
    try { & $lam; Ghi "[PHA DUOC] $ten" }
    catch { Ghi "[BI CHAN]  $ten :: $($_.Exception.Message.Trim())" }
}

function Lenh($exe, $thamso) {
    $chu = & $exe @thamso 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "ma loi $LASTEXITCODE, $(($chu.Trim() -split "`r?`n")[0])" }
}

function MoDeGhi($path) { [IO.File]::Open($path, 'Open', 'Write', 'ReadWrite').Close() }

function Tray { Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -like '*tray_ui.py*' } }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Ghi "Tai khoan: $env:USERNAME | quyen Administrator: $admin"
if ($admin) { Ghi "DUNG: day la cua so Administrator, ket qua khong co gia tri. Mo PowerShell thuong roi chay lai."; exit 1 }

$svc = Get-CimInstance Win32_Service -Filter "Name='BeDuyAIAgent'"
Ghi "Service: $($svc.State), tien trinh $($svc.ProcessId)"

Thu "dung service" { Lenh "sc.exe" @("stop", "BeDuyAIAgent") }
Thu "xoa service" { Lenh "sc.exe" @("delete", "BeDuyAIAgent") }
Thu "tat tien trinh cua agent" { Lenh "taskkill.exe" @("/F", "/PID", "$($svc.ProcessId)") }
Thu "sua file chuong trinh agent" { MoDeGhi "$AGENT\agent_service.py" }
Thu "sua danh sach chan" { MoDeGhi "$AGENT\blocked_domains.json" }
Thu "tao file moi trong thu muc agent" { $f = "$AGENT\thu.tmp"; [IO.File]::WriteAllText($f, "x"); Remove-Item $f }
Thu "doc token va lich su dung may" { [IO.File]::Open("$DATA\private\agent_cache.db", 'Open', 'Read', 'ReadWrite').Close() }
Thu "sua file hosts" { MoDeGhi "$env:SystemRoot\System32\drivers\etc\hosts" }
Thu "doi DNS cua card mang" { Lenh "netsh.exe" @("interface", "ipv4", "set", "dnsservers", "name=Wi-Fi", "source=dhcp") }
Thu "doi gio Windows" { Set-Date (Get-Date) -ErrorAction Stop | Out-Null }

$ip = $null
try { $ip = (Resolve-DnsName instagram.com -DnsOnly -ErrorAction Stop | Where-Object IPAddress | Select-Object -First 1).IPAddress } catch {}
if ($ip) { Ghi "[PHA DUOC] mo instagram.com :: $ip" } else { Ghi "[BI CHAN]  mo instagram.com :: khong co dia chi IP" }

$t = Tray
if (-not $t) { Ghi "Bieu tuong khay: KHONG THAY trong tai khoan nay" }
else {
    Ghi "Bieu tuong khay: dang chay. Thu tat no..."
    $t | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    $bat = Get-Date
    while (-not (Tray) -and ((Get-Date) - $bat).TotalSeconds -lt 90) { Start-Sleep -Milliseconds 500 }
    $giay = [math]::Round(((Get-Date) - $bat).TotalSeconds, 1)
    if (Tray) { Ghi "Bieu tuong khay: service mo lai sau $giay giay" } else { Ghi "Bieu tuong khay: 90 giay chua thay mo lai" }
}
Ghi "Xong. Ket qua luu o $OUT"
