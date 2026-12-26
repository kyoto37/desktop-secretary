#requires -Version 5.1
# PC 점검. 디스크, 백신, 방화벽, 문제 있는 장치, 드라이버와 Windows 업데이트를 확인해 보고서를 만든다.
# -ReportOnly면 아무것도 지우지 않는다. 없으면 7일 넘은 임시 파일만 지운다. 업데이트 설치는 하지 않고, 비서가 고르는 창(update_ui.py)을 이어서 띄운다.
param([string]$ReportDir = '', [string]$WidgetDir = '', [switch]$NoToast, [switch]$ReportOnly)
$ErrorActionPreference = 'Stop'
if (-not $ReportDir) { $ReportDir = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'PC관리 보고서' }
$warns = New-Object System.Collections.ArrayList
$rows = New-Object System.Collections.ArrayList
function Step($t) { Write-Output ('[{0:HH:mm:ss}] {1}' -f (Get-Date), $t) }
function Esc($t) { [string]([System.Net.WebUtility]::HtmlEncode([string]$t)) }
function Warn($t) { [void]$warns.Add([string]$t) }
function Row($k, $v) { [void]$rows.Add("<div class='card'><div class='k'>$(Esc $k)</div><div class='v'>$(Esc $v)</div></div>") }
function Size($b) { if ($b -ge 1GB) { '{0:N1} GB' -f ($b / 1GB) } else { '{0:N0} MB' -f ($b / 1MB) } }

Step '디스크 확인'
try {
    foreach ($d in @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3')) {
        if (-not $d.Size) { continue }
        $pct = 100 * $d.FreeSpace / $d.Size
        Row "드라이브 $($d.DeviceID)" ('{0} 남음 ({1:N0}%)' -f (Size $d.FreeSpace), $pct)
        if ($pct -lt 12) { Warn ('{0} 드라이브의 남은 공간이 {1:N0}%입니다.' -f $d.DeviceID, $pct) }
    }
    foreach ($p in @(Get-PhysicalDisk)) {
        Row "디스크 $($p.FriendlyName)" $(if ($p.HealthStatus -eq 'Healthy') { '정상' } else { $p.HealthStatus })
        if ($p.HealthStatus -ne 'Healthy') { Warn "디스크 $($p.FriendlyName)의 상태가 $($p.HealthStatus)입니다. 중요한 파일을 백업해 주세요." }
    }
} catch { Warn "디스크 상태를 다 읽지 못했습니다: $($_.Exception.Message)" }

Step '백신과 방화벽 확인'
try {
    $av = @(Get-CimInstance -Namespace 'root/SecurityCenter2' -ClassName AntiVirusProduct)
    $on = @($av | Where-Object { $_.productState -band 0x1000 })
    Row '백신' $(if ($on.Count) { ($on | ForEach-Object { $_.displayName }) -join ', ' } else { '꺼져 있음' })
    if (-not $on.Count) { Warn '켜져 있는 백신이 없습니다.' }
    $off = @(Get-NetFirewallProfile | Where-Object { "$($_.Enabled)" -ne 'True' })
    Row '방화벽' $(if ($off.Count) { '꺼진 항목 있음' } else { '켜짐' })
    if ($off.Count) { Warn "방화벽이 꺼진 네트워크가 있습니다: $(($off | ForEach-Object { $_.Name }) -join ', ')" }
} catch { Warn "백신과 방화벽 상태를 읽지 못했습니다: $($_.Exception.Message)" }

Step '장치 확인'
try {
    # 22는 사용자가 꺼 둔 장치, 45는 지금 연결되지 않은 장치라 뺀다
    $bad = @(Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode<>0' | Where-Object { $_.ConfigManagerErrorCode -notin 22, 45 })
    Row '문제 있는 장치' $(if ($bad.Count) { "$($bad.Count)개" } else { '없음' })
    foreach ($b in $bad) { Warn "장치 '$($b.Name)'에 문제가 있습니다 (드라이버 오류 코드 $($b.ConfigManagerErrorCode))." }
} catch { Warn "장치 상태를 읽지 못했습니다: $($_.Exception.Message)" }

Step '드라이버와 Windows 업데이트 찾기 (1~3분)'
try {
    # 비서가 이어서 띄우는 고르는 창도 이 파일을 읽는다(update_ui.py)
    $file = Join-Path $PSScriptRoot '업데이트\목록.json'
    & (Join-Path $PSScriptRoot 'UpdateList.ps1') -Out $file
    $res = [IO.File]::ReadAllText($file) | ConvertFrom-Json
    if ($res.error) { throw $res.error }
    foreach ($k in @(@('Driver', '드라이버'), @('Windows', 'Windows'))) {
        $list = @($res.updates | Where-Object { $_ -and $_.kind -eq $k[0] })
        $safe = @($list | Where-Object { -not $_.reason })
        Row "$($k[1]) 업데이트" "$($list.Count)개 (안정성 확인 $($safe.Count)개)"
        foreach ($u in $list) { Warn "$($k[1]) 업데이트가 있습니다$(if ($u.reason) { " ($($u.reason))" }): $($u.title)" }
    }
} catch { Warn "업데이트를 확인하지 못했습니다: $($_.Exception.Message)" }

$reboot = (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') -or
          (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending')
if ($reboot) { Warn '설치를 마치려면 다시 시작해야 하는 업데이트가 있습니다.' }

Step '임시 파일 확인'
$limit = (Get-Date).AddDays(-7); $sum = 0L
$todo = New-Object System.Collections.Stack
$tmp = [IO.Path]::GetTempPath()
if (Test-Path -LiteralPath $tmp) { $todo.Push((Get-Item -LiteralPath $tmp -Force)) }
while ($todo.Count) {
    foreach ($i in @(Get-ChildItem -LiteralPath $todo.Pop().FullName -Force -ErrorAction SilentlyContinue)) {
        if ($i.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }      # 다른 곳을 가리키는 연결은 따라가지 않는다
        if ($i.PSIsContainer) { if ($i.Name -notlike '*claude*') { $todo.Push($i) }; continue }      # Claude 작업물은 건드리지 않는다
        if ($i.LastWriteTime -ge $limit -or $i.CreationTime -ge $limit) { continue }
        if ($ReportOnly) { $sum += $i.Length; continue }
        try { $n = $i.Length; Remove-Item -LiteralPath $i.FullName -Force; $sum += $n } catch { }      # 쓰는 중인 파일은 둔다
    }
}
Row $(if ($ReportOnly) { '임시 파일 (지울 수 있음)' } else { '임시 파일 (지움)' }) (Size $sum)

Step '보고서 쓰기'
New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null
$path = Join-Path $ReportDir ('PC관리_{0:yyyyMMdd_HHmmss}.html' -f (Get-Date))
$list = if ($warns.Count) { '<ul>' + (($warns | ForEach-Object { "<li>$(Esc $_)</li>" }) -join '') + '</ul>' } else { '<p>지금 손봐야 할 것은 없습니다.</p>' }
$html = @"
<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>PC 점검 보고서</title><style>
body{font-family:'Malgun Gothic',sans-serif;max-width:860px;margin:32px auto;padding:0 16px;color:#1d2a2e;background:#f6f8f8}
section{background:#fff;border-radius:12px;padding:16px 22px;margin:16px 0}li{margin:6px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}.k{color:#6a7b81;font-size:13px}.v{font-size:17px}
</style></head><body><h1>PC 점검 보고서</h1><p>$(Esc $env:COMPUTERNAME) · $(Get-Date -Format 'yyyy-MM-dd HH:mm')</p>
<section><h2>주의할 점</h2>$list</section>
<section><h2>상태</h2><div class="cards">$($rows -join '')</div></section></body></html>
"@
[IO.File]::WriteAllText($path, $html, (New-Object System.Text.UTF8Encoding($true)))
Step "완료: $path"
