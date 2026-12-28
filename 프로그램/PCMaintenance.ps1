#requires -Version 5.1
# PC 점검. 모든 PC의 비서가 이 파일 하나를 쓴다. 임시 파일, 디스크, 메모리, 장치, 업데이트, 보안, 큰 파일, AI 사용량을 확인해 보고서를 만든다.
# -ReportOnly면 아무것도 지우지 않는다. 없으면 7일 넘은 임시 파일과 90일 넘은 보고서만 지운다.
# 업데이트 설치는 하지 않고, 비서가 고르는 창(update_ui.py)을 이어서 띄운다.
# 비서(pet.py)는 "[시각] 단계" 줄과 "완료: 경로" 줄, 보고서의 '주의할 점' 목록과 '임시 파일 (…)' 칸을 읽는다. 이 모양은 바꾸지 말 것.
param(
    [string]$ReportDir = '',
    [string]$WidgetDir = '',        # usage_app.py가 이 폴더에 없을 때 찾아볼 곳
    [string]$Python = '',           # AI 사용량을 읽을 파이썬. 비우면 PC에 깔린 것
    [string]$ScanRoot = $env:USERPROFILE,
    [int]$LargeFileMB = 500,
    [switch]$ReportOnly,
    [switch]$OpenReport,
    [switch]$NoToast                # 예전 부르는 법과 맞추려고 받기만 한다
)
$ErrorActionPreference = 'Stop'
$TempDays = 7; $KeepReportDays = 90
if (-not $ReportDir) { $ReportDir = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'PC관리 보고서' }
$start = Get-Date
$warns = New-Object System.Collections.ArrayList
$cards = New-Object System.Text.StringBuilder
$body = New-Object System.Text.StringBuilder

# ---------------------------------------------------------------- 공통 도구
function Step($t) { Write-Host ('[{0:HH:mm:ss}] {1}' -f (Get-Date), $t) }
function Esc($t) { [string]([System.Net.WebUtility]::HtmlEncode([string]$t)) }
function Warn($t) { [void]$warns.Add([string]$t) }
function Card($k, $v) { [void]$cards.Append("<div class='card'><div class='k'>$(Esc $k)</div><div class='v'>$(Esc $v)</div></div>") }
function Html($t) { [void]$body.Append([string]$t) }
function Badge($kind, $t) { "<span class='b $kind'>$(Esc $t)</span>" }
function Muted($t) { "<span class='m'>$(Esc $t)</span>" }
function Bar($pct, $kind = '') { "<div class='bar $kind'><i style='width:$([math]::Min([double]$pct, 100).ToString('0.#', [cultureinfo]::InvariantCulture))%'></i></div>" }
function New-Rows { , (New-Object System.Collections.Generic.List[object]) }
function Size([double]$b) {
    if ($b -ge 1GB) { '{0:N1} GB' -f ($b / 1GB) } elseif ($b -ge 1MB) { '{0:N0} MB' -f ($b / 1MB) } else { '{0:N0} KB' -f ($b / 1KB) }
}
# 칸은 이미 HTML이어야 한다(글은 Esc를 거친다). $right는 오른쪽에 맞출 칸 번호
function Table([string[]]$heads, $rows, [int[]]$right = @()) {
    $cls = @(for ($i = 0; $i -lt $heads.Count; $i++) { if ($right -contains $i) { " class='r'" } else { '' } })
    Html "<div class='tw'><table><tr>"
    for ($i = 0; $i -lt $heads.Count; $i++) { Html "<th$($cls[$i])>$(Esc $heads[$i])</th>" }
    Html '</tr>'
    foreach ($r in $rows) {
        Html '<tr>'
        for ($i = 0; $i -lt $heads.Count; $i++) { Html "<td$($cls[$i])>$($r[$i])</td>" }
        Html '</tr>'
    }
    Html '</table></div>'
}
# 프로그램을 창 없이 돌려 나온 글을 돌려준다. 시간 안에 안 끝나면 끄고 오류를 낸다
function Read-Program($exe, [string[]]$argList, $seconds) {
    $o = [IO.Path]::GetTempFileName(); $e = [IO.Path]::GetTempFileName()
    try {
        $p = Start-Process -FilePath $exe -ArgumentList $argList -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
        if (-not $p.WaitForExit($seconds * 1000)) {
            try { $p.Kill() } catch { }
            throw "$($seconds)초 안에 끝나지 않아 건너뛰었습니다."
        }
        [pscustomobject]@{ Out = [IO.File]::ReadAllText($o, [Text.Encoding]::UTF8); Err = [IO.File]::ReadAllText($e, [Text.Encoding]::UTF8).Trim() }
    } finally { Remove-Item -LiteralPath $o, $e -Force -ErrorAction SilentlyContinue }
}

$REPARSE = 0x400                                    # 다른 곳을 가리키는 연결(정션, 심볼릭 링크)
$CLOUD = 0x1000 -bor 0x40000 -bor 0x400000          # 클라우드에만 있고 PC에는 없는 파일

# ---------------------------------------------------------------- 1. 임시 파일
# 연결은 따라가지 않고, 이름에 claude가 든 것은 건드리지 않는다(Claude 작업물)
function Clear-Old($label, $path) {
    $r = [pscustomobject]@{ Label = $label; Path = $path; Count = 0; Bytes = 0L; Skipped = 0; Note = '' }
    if (-not (Test-Path -LiteralPath $path)) { $r.Note = '폴더 없음'; return $r }
    $limit = (Get-Date).AddDays(-$TempDays)
    $dirs = New-Object System.Collections.Generic.List[string]
    $todo = New-Object System.Collections.Generic.Stack[string]
    $todo.Push($path)
    while ($todo.Count) {
        try { $items = (New-Object IO.DirectoryInfo $todo.Pop()).GetFileSystemInfos() } catch { continue }
        foreach ($i in $items) {
            if (([int]$i.Attributes -band $REPARSE) -or $i.Name -like '*claude*') { continue }
            if ($i -is [IO.DirectoryInfo]) {
                $todo.Push($i.FullName)
                if ($i.CreationTime -lt $limit -and $i.LastWriteTime -lt $limit) { $dirs.Add($i.FullName) }
                continue
            }
            if ($i.LastWriteTime -ge $limit -or $i.CreationTime -ge $limit) { continue }
            $n = $i.Length
            if (-not $ReportOnly) {
                try { $i.Attributes = 'Normal'; $i.Delete() } catch { $r.Skipped++; continue }      # 쓰는 중인 파일은 둔다
            }
            $r.Count++; $r.Bytes += $n
        }
    }
    if (-not $ReportOnly) {      # 오래된 빈 폴더. 안에 무언가 있으면 Delete가 실패해 그대로 남는다
        foreach ($d in ($dirs | Sort-Object Length -Descending)) { try { [IO.Directory]::Delete($d, $false) } catch { } }
    }
    $r
}

Step '임시 파일 확인'
$verb = if ($ReportOnly) { '지울 수 있음' } else { '지움' }
$clean = @()
try {
    $winTemp = Join-Path $env:WINDIR 'Temp'
    $clean += Clear-Old '사용자 임시 폴더' ([IO.Path]::GetTempPath().TrimEnd('\'))
    $clean += Clear-Old '프로그램 오류 기록' (Join-Path $env:LOCALAPPDATA 'CrashDumps')
    if (([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $clean += Clear-Old 'Windows 임시 폴더' $winTemp
    } else { $clean += [pscustomobject]@{ Label = 'Windows 임시 폴더'; Path = $winTemp; Count = 0; Bytes = 0L; Skipped = 0; Note = '관리자 권한이 없어 건너뜀' } }
} catch { Warn "임시 파일을 다 확인하지 못했습니다: $($_.Exception.Message)" }
$sum = 0L; foreach ($c in $clean) { $sum += $c.Bytes }
Card "임시 파일 ($verb)" (Size $sum)
Html "<section><h2>임시 파일</h2><p class='m'>$($TempDays)일 넘게 손대지 않은 파일만 셉니다. 쓰는 중인 파일과 Claude 작업물은 건너뜁니다.</p>"
$rows = New-Rows
foreach ($c in $clean) {
    $note = if ($c.Note) { $c.Note } elseif ($c.Skipped) { "쓰는 중이라 건너뜀 $($c.Skipped)개" } else { '' }
    $rows.Add(@((Esc $c.Label), (Muted $c.Path), ('{0:N0}개' -f $c.Count), (Size $c.Bytes), (Esc $note)))
}
Table @('항목', '위치', '파일 수', $verb, '비고') $rows @(2, 3)
try {
    $bin = 0L; $binCount = 0
    foreach ($i in (New-Object -ComObject Shell.Application).Namespace(10).Items()) { $binCount++; $bin += [long]$i.ExtendedProperty('System.Size') }      # Size는 2GB를 넘으면 틀린다
    Html "<p>휴지통: $('{0:N0}' -f $binCount)개, $(Size $bin) <span class='m'>(스스로 비우지 않습니다)</span></p>"
    if ($bin -ge 1GB) { Warn "휴지통에 $(Size $bin)가 쌓여 있습니다. 필요 없으면 비워 주세요." }
} catch { Html "<p class='m'>휴지통 크기를 읽지 못했습니다.</p>" }
Html '</section>'

# ---------------------------------------------------------------- 2. PC 상태
Step '디스크와 메모리 확인'
Html '<section><h2>PC 상태</h2>'
try {
    $os = Get-CimInstance Win32_OperatingSystem
    $cpu = @(Get-CimInstance Win32_Processor)
    $total = [double]$os.TotalVisibleMemorySize * 1KB; $used = $total - [double]$os.FreePhysicalMemory * 1KB
    $days = [math]::Floor(((Get-Date) - $os.LastBootUpTime).TotalDays)
    $rows = New-Rows
    $rows.Add(@('Windows', (Esc "$($os.Caption) ($($os.Version))")))
    $rows.Add(@('CPU', (Esc "$("$($cpu[0].Name)".Trim()) · 지금 $([math]::Round(($cpu | Measure-Object LoadPercentage -Average).Average))% 사용")))
    $rows.Add(@('메모리', (Esc ('{0} 중 {1} 사용 ({2:N0}%)' -f (Size $total), (Size $used), (100 * $used / $total)))))
    $rows.Add(@('마지막 재시작', (Esc ('{0:yyyy-MM-dd HH:mm} ({1}일 전)' -f $os.LastBootUpTime, $days))))
    Table @('항목', '상태') $rows
    Card '메모리' ('{0:N0}% 사용' -f (100 * $used / $total))
    if ($days -ge 14) { Warn "마지막 재시작 뒤 $($days)일이 지났습니다. 한 번 다시 시작하면 좋습니다." }
} catch { Warn "Windows와 메모리 상태를 읽지 못했습니다: $($_.Exception.Message)" }

try {
    # 실제 디스크에 없는 드라이브(Google Drive 같은 가상 드라이브)는 공간을 따지지 않는다
    $real = @()
    try { $real = @(Get-Partition | Where-Object { $_.DriveLetter } | ForEach-Object { "$($_.DriveLetter):" }) } catch { }
    $rows = New-Rows
    foreach ($d in @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3')) {
        if (-not $d.Size) { continue }
        $free = [math]::Round(100 * $d.FreeSpace / $d.Size, 1); $kind = ''
        if ($real.Count -and $real -notcontains $d.DeviceID) { $state = Muted '가상 드라이브' }
        else {
            Card "드라이브 $($d.DeviceID)" ('{0} 남음 ({1:N0}%)' -f (Size $d.FreeSpace), $free)
            if ($free -lt 10) { $kind = 'bad'; $state = Badge 'bad' '부족' } elseif ($free -lt 15) { $kind = 'warn'; $state = Badge 'warn' '주의' } else { $state = Badge 'ok' '여유' }
            if ($kind) { Warn "$($d.DeviceID) 드라이브의 남은 공간이 $($free)%입니다 ($(Size $d.FreeSpace))." }
        }
        $rows.Add(@((Esc "$($d.DeviceID) $($d.VolumeName)".Trim()), (Bar (100 - $free) $kind), (Size $d.FreeSpace), (Size $d.Size), $state))
    }
    Html '<h3>드라이브 공간</h3>'
    Table @('드라이브', '사용량', '남음', '전체', '상태') $rows @(2, 3)
    $rows = New-Rows
    foreach ($p in @(Get-PhysicalDisk)) {
        $ok = "$($p.HealthStatus)" -eq 'Healthy'
        $rows.Add(@((Esc $p.FriendlyName), (Esc $p.MediaType), (Size $p.Size), $(if ($ok) { Badge 'ok' '정상' } else { Badge 'bad' $p.HealthStatus })))
        if (-not $ok) { Warn "디스크 $($p.FriendlyName)의 상태가 $($p.HealthStatus)입니다. 중요한 파일을 백업해 주세요." }
    }
    Html '<h3>디스크 건강</h3>'
    Table @('디스크', '종류', '크기', '건강') $rows @(2)
} catch { Warn "디스크 상태를 다 읽지 못했습니다: $($_.Exception.Message)" }

try {
    # 22는 사용자가 꺼 둔 장치, 45는 지금 연결되지 않은 장치라 뺀다
    $bad = @(Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode<>0' | Where-Object { $_.ConfigManagerErrorCode -notin 22, 45 })
    Card '문제 있는 장치' $(if ($bad.Count) { "$($bad.Count)개" } else { '없음' })
    foreach ($b in $bad) { Warn "장치 '$($b.Name)'에 문제가 있습니다 (드라이버 오류 코드 $($b.ConfigManagerErrorCode))." }
} catch { Warn "장치 상태를 읽지 못했습니다: $($_.Exception.Message)" }

try {
    $rows = New-Rows
    foreach ($p in @(Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 5)) { $rows.Add(@((Esc $p.ProcessName), (Size $p.WorkingSet64))) }
    Html '<h3>메모리를 많이 쓰는 프로그램</h3>'
    Table @('프로그램', '메모리') $rows @(1)
    $rows = New-Rows
    foreach ($s in @(Get-CimInstance Win32_StartupCommand | Sort-Object Name, Command -Unique)) { $rows.Add(@((Esc $s.Name), (Muted $s.Command))) }
    Html "<h3>시작 프로그램 ($($rows.Count)개)</h3>"
    if ($rows.Count) { Table @('이름', '실행 명령') $rows }
} catch { Html "<p class='m'>프로그램 목록을 읽지 못했습니다: $(Esc $_.Exception.Message)</p>" }
Html '</section>'

# ---------------------------------------------------------------- 3. 보안
Step '백신과 방화벽 확인'
Html '<section><h2>보안</h2>'
$rows = New-Rows
try {
    $on = @(Get-CimInstance -Namespace 'root/SecurityCenter2' -ClassName AntiVirusProduct | Where-Object { $_.productState -band 0x1000 } | ForEach-Object { $_.displayName } | Sort-Object -Unique)
    Card '백신' $(if ($on.Count) { $on -join ', ' } else { '꺼져 있음' })
    $rows.Add(@('켜져 있는 백신', $(if ($on.Count) { Esc ($on -join ', ') } else { Badge 'bad' '없음' })))
    if (-not $on.Count) { Warn '켜져 있는 백신이 없습니다.' }
} catch { Warn "백신 상태를 읽지 못했습니다: $($_.Exception.Message)" }
try {
    $mp = Get-MpComputerStatus
    if ($mp.AntivirusEnabled) {      # 다른 백신을 쓰면 Defender는 꺼져 있는 것이 정상이다
        $rows.Add(@('Defender 실시간 보호', $(if ($mp.RealTimeProtectionEnabled) { Badge 'ok' '켜짐' } else { Badge 'bad' '꺼짐' })))
        if (-not $mp.RealTimeProtectionEnabled) { Warn 'Windows Defender 실시간 보호가 꺼져 있습니다.' }
        if ($mp.AntivirusSignatureLastUpdated) {
            $rows.Add(@('바이러스 정의 갱신', (Esc ('{0:yyyy-MM-dd HH:mm}' -f $mp.AntivirusSignatureLastUpdated))))
            $age = [math]::Floor(((Get-Date) - $mp.AntivirusSignatureLastUpdated).TotalDays)
            if ($age -ge 7) { Warn "Defender 바이러스 정의가 $($age)일 동안 갱신되지 않았습니다." }
        }
        foreach ($k in @(@('마지막 빠른 검사', $mp.QuickScanEndTime), @('마지막 전체 검사', $mp.FullScanEndTime))) {
            $rows.Add(@($k[0], $(if ($k[1] -and $k[1].Year -gt 2000) { Esc ('{0:yyyy-MM-dd HH:mm}' -f $k[1]) } else { Muted '기록 없음' })))
        }
    }
} catch { $rows.Add(@('Defender', (Muted '상태를 읽지 못했습니다 (다른 백신을 쓰면 정상입니다).'))) }
try {
    $off = @()
    foreach ($f in @(Get-NetFirewallProfile)) {
        $ok = "$($f.Enabled)" -eq 'True'
        if (-not $ok) { $off += $f.Name }
        $rows.Add(@((Esc "방화벽 ($($f.Name))"), $(if ($ok) { Badge 'ok' '켜짐' } else { Badge 'bad' '꺼짐' })))
    }
    Card '방화벽' $(if ($off.Count) { '꺼진 항목 있음' } else { '켜짐' })
    if ($off.Count) { Warn "방화벽이 꺼진 네트워크가 있습니다: $($off -join ', ')" }
} catch { Warn "방화벽 상태를 읽지 못했습니다: $($_.Exception.Message)" }
Table @('항목', '상태') $rows
Html '</section>'

# ---------------------------------------------------------------- 4. 업데이트
Step '드라이버와 Windows 업데이트 찾기 (1~3분)'
Html '<section><h2>업데이트</h2>'
try {
    # 비서가 이어서 띄우는 고르는 창도 이 파일을 읽는다(update_ui.py)
    $file = Join-Path (Split-Path $PSScriptRoot) '업데이트\목록.json'
    & (Join-Path $PSScriptRoot 'UpdateList.ps1') -Out $file
    $res = [IO.File]::ReadAllText($file) | ConvertFrom-Json
    if ($res.error) { throw $res.error }
    $rows = New-Rows
    foreach ($k in @(@('Driver', '드라이버'), @('Windows', 'Windows'))) {
        $list = @($res.updates | Where-Object { $_ -and $_.kind -eq $k[0] })
        $safe = @($list | Where-Object { -not $_.reason })
        Card "$($k[1]) 업데이트" "$($list.Count)개 (안정성 확인 $($safe.Count)개)"
        foreach ($u in $list) {
            Warn "$($k[1]) 업데이트가 있습니다$(if ($u.reason) { " ($($u.reason))" }): $($u.title)"
            $rows.Add(@((Esc $k[1]), (Esc $u.title), $(if ($u.reason) { Badge 'warn' $u.reason } else { Badge 'ok' '안정성 확인' })))
        }
    }
    if ($rows.Count) { Table @('종류', '업데이트', '상태') $rows } else { Html "<p>$(Badge 'ok' '최신') 기다리는 드라이버와 Windows 업데이트가 없습니다.</p>" }
} catch { Warn "업데이트를 확인하지 못했습니다: $($_.Exception.Message)" }
if ((Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') -or
    (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending')) {
    Warn '설치를 마치려면 다시 시작해야 하는 업데이트가 있습니다.'
}

Step '프로그램 업데이트 확인'
Html '<h3>프로그램 업데이트 (winget)</h3>'
try {
    $wg = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $wg) { throw 'winget이 없어 확인하지 못했습니다.' }
    # 진행 표시(\r로 덮어쓴 부분)를 걷어낸다
    $lines = @((Read-Program $wg.Source @('upgrade', '--disable-interactivity') 120).Out -split "`n" |
        ForEach-Object { "$($_ -split "`r" | Where-Object { $_ } | Select-Object -Last 1)".TrimEnd() })
    $first = -1; $count = 0
    for ($i = 1; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -notmatch '^-{10,}$') { continue }
        if ($first -lt 0) { $first = $i - 1 }
        for ($j = $i + 1; $j -lt $lines.Count -and $lines[$j].Length -ge $lines[$i].Length / 2; $j++) { $count++ }
    }
    if ($first -lt 0) { Html "<p class='m'>업데이트할 프로그램이 없거나 winget이 목록을 주지 않았습니다.</p>" }
    else {
        Card '프로그램 업데이트' "약 $($count)개"
        Html "<p>업데이트할 수 있는 프로그램이 약 $($count)개 있습니다. 한꺼번에 올리려면 터미널에서 <code>winget upgrade --all</code>을 실행하세요.</p><pre>$(Esc (($lines[$first..($lines.Count - 1)] -join "`n").Trim()))</pre>"
    }
} catch { Html "<p class='m'>$(Esc $_.Exception.Message)</p>" }
Html '</section>'

# ---------------------------------------------------------------- 5. 큰 파일·폴더
# 폴더 크기를 첫째 단계(문서, AppData …)와 둘째 단계(AppData만 셋째 단계까지)로 나눠 더한다. 목록만 만들고 아무것도 지우지 않는다
function Measure-Tree($root, [long]$largeBytes) {
    $one = @{}; $two = @{}; $large = New-Object System.Collections.Generic.List[object]
    $total = 0L; $files = 0; $drive = "$env:OneDrive"
    $todo = New-Object System.Collections.Stack
    $todo.Push(@($root, '', ''))
    while ($todo.Count) {
        $dir, $k1, $k2 = $todo.Pop()
        try { $items = (New-Object IO.DirectoryInfo $dir).GetFileSystemInfos() } catch { continue }
        $sum = 0L
        foreach ($i in $items) {
            $a = [int]$i.Attributes
            # OneDrive의 파일과 폴더에는 연결 표시가 붙어 있지만 진짜 파일이다. 그 밖의 연결은 건너뛴다
            if (($a -band $REPARSE) -and -not ($drive -and $i.FullName.StartsWith($drive, [StringComparison]::OrdinalIgnoreCase))) { continue }
            if ($i -is [IO.DirectoryInfo]) {
                if (-not $k1) { $todo.Push(@($i.FullName, $i.Name, '')) }
                elseif (-not $k2) { $todo.Push(@($i.FullName, $k1, $i.Name)) }
                elseif ($k1 -eq 'AppData' -and -not $k2.Contains('\')) { $todo.Push(@($i.FullName, $k1, "$k2\$($i.Name)")) }
                else { $todo.Push(@($i.FullName, $k1, $k2)) }
                continue
            }
            if ($a -band $CLOUD) { continue }
            $n = $i.Length; $sum += $n; $files++
            if ($n -ge $largeBytes) { $large.Add([pscustomobject]@{ Path = $i.FullName; Size = $n; Modified = $i.LastWriteTime }) }
        }
        $total += $sum
        $key = if ($k1) { $k1 } else { '(바로 아래 파일)' }
        $one[$key] = [long]$one[$key] + $sum
        if ($k2 -and ($k1 -ne 'AppData' -or $k2.Contains('\'))) { $two["$k1\$k2"] = [long]$two["$k1\$k2"] + $sum }
    }
    [pscustomobject]@{ Total = $total; Files = $files; One = $one; Two = $two; Large = $large }
}

Step '큰 파일과 폴더 찾기 (몇 분 걸릴 수 있음)'
Html '<section><h2>큰 파일과 폴더</h2>'
try {
    $tree = Measure-Tree $ScanRoot ([long]$LargeFileMB * 1MB)
    Html "<p class='m'>$(Esc $ScanRoot) · 파일 $('{0:N0}' -f $tree.Files)개 · 합계 $(Size $tree.Total). 목록만 보여 주며 아무것도 지우지 않습니다. 연결 폴더와 클라우드에만 있는 파일은 뺐습니다.</p><h3>큰 폴더</h3>"
    $rows = New-Rows
    foreach ($e in @($tree.One.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 10)) {
        $rows.Add(@((Esc $e.Key), (Bar $(if ($tree.Total) { 100 * $e.Value / $tree.Total } else { 0 })), (Size $e.Value)))
    }
    Table @('폴더', '비중', '크기') $rows @(2)
    $rows = New-Rows
    foreach ($e in @($tree.Two.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 15)) { $rows.Add(@((Esc $e.Key), (Size $e.Value))) }
    Html '<h3>더 들어가서 본 큰 폴더</h3>'
    Table @('폴더', '크기') $rows @(1)
    $rows = New-Rows
    foreach ($f in @($tree.Large | Sort-Object Size -Descending | Select-Object -First 20)) { $rows.Add(@((Esc $f.Path), (Esc ('{0:yyyy-MM-dd}' -f $f.Modified)), (Size $f.Size))) }
    Html "<h3>$($LargeFileMB)MB 이상인 파일 ($($tree.Large.Count)개$(if ($tree.Large.Count -gt 20) { ' 중 큰 것 20개' }))</h3>"
    if ($rows.Count) { Table @('파일', '마지막 수정', '크기') $rows @(1, 2) }
} catch { Html "<p class='m'>찾기를 마치지 못했습니다: $(Esc $_.Exception.Message)</p>" }
Html '</section>'

# ---------------------------------------------------------------- 6. AI 사용량
function When($v) { if ("$v") { try { ([DateTimeOffset]::Parse([string]$v, [cultureinfo]::InvariantCulture)).LocalDateTime } catch { } } }
function Left($t) {
    $s = $t - (Get-Date)
    if ($s.TotalSeconds -le 0) { '곧' } elseif ($s.Days) { "$($s.Days)일 $($s.Hours)시간 뒤" } elseif ($s.Hours) { "$($s.Hours)시간 $($s.Minutes)분 뒤" } else { "$($s.Minutes)분 뒤" }
}
function Tokens([double]$n) { if ($n -ge 1e9) { '{0:N2}B' -f ($n / 1e9) } elseif ($n -ge 1e6) { '{0:N1}M' -f ($n / 1e6) } elseif ($n -ge 1e3) { '{0:N0}K' -f ($n / 1e3) } else { '{0:N0}' -f $n } }

Step 'AI 사용량 읽기'
Html '<section><h2>AI 사용량</h2>'
try {
    # 값은 비서와 똑같이 usage_app.py의 함수로 읽는다
    $dir = @($PSScriptRoot, $WidgetDir) | Where-Object { $_ -and (Test-Path -LiteralPath (Join-Path $_ 'usage_app.py')) } | Select-Object -First 1
    if (-not $dir) { throw '이 PC에 사용량 읽기 프로그램(usage_app.py)이 없습니다.' }
    if (-not $Python) { $Python = (Get-Command python -ErrorAction SilentlyContinue).Source }
    if (-not $Python) { throw '파이썬을 찾지 못했습니다.' }
    $r = Read-Program $Python @("`"$(Join-Path $PSScriptRoot 'ai_usage.py')`"", "`"$($dir.TrimEnd('\'))`"") 240
    if (-not $r.Out.Trim()) { throw "읽지 못했습니다: $($r.Err -split "`n" | Select-Object -Last 1)" }
    $ai = $r.Out | ConvertFrom-Json
    $rows = New-Rows
    foreach ($src in @(@('Gemini', $ai.gemini), @('ChatGPT', $ai.codex))) {
        if ($src[1].error) { $rows.Add(@((Esc $src[0]), '', (Muted $src[1].error), '', '')); continue }
        foreach ($x in @($src[1].rows)) {
            if ($null -eq $x.used) { $rows.Add(@((Esc $x.group), (Esc $x.window), (Muted $x.note), '', '')); continue }
            $u = [double]$x.used; $at = When $x.reset
            $kind = if ($u -ge 80) { 'bad' } elseif ($u -ge 50) { 'warn' } else { '' }
            $rows.Add(@((Esc $x.group), (Esc $x.window), (Bar $u $kind), ('{0:0.#}%' -f $u), $(if ($at) { "$('{0:MM-dd HH:mm}' -f $at) $(Muted "($(Left $at))")" } else { '' })))
            if ($u -ge 80) { Warn "$($x.group) $($x.window) 사용량이 $('{0:0.#}' -f $u)%입니다$(if ($at) { " ($(Left $at) 리셋)" })." }
        }
    }
    Table @('AI', '기간', '사용량', '사용', '리셋') $rows @(3)
    $at = When $ai.codex.asof
    if ($at) { Html "<p class='m'>ChatGPT는 마지막으로 codex를 쓴 $('{0:MM-dd HH:mm}' -f $at) 때의 값입니다.</p>" }
    Html '<h3>Claude Code가 최근 7일 동안 쓴 토큰</h3>'
    $list = @(if ($ai.claude.days) { $ai.claude.days.PSObject.Properties })
    if ($ai.claude.error) { Html "<p class='m'>$(Esc $ai.claude.error)</p>" }
    elseif (-not $list.Count) { Html "<p class='m'>최근 7일 기록이 없습니다.</p>" }
    else {
        $stat = $list | ForEach-Object { [double]$_.Value } | Measure-Object -Maximum -Sum
        $rows = New-Rows
        foreach ($p in $list) { $rows.Add(@((Esc $p.Name), (Bar $(if ($stat.Maximum) { 100 * $p.Value / $stat.Maximum } else { 0 })), (Tokens $p.Value))) }
        $rows.Add(@('<b>합계</b>', '', "<b>$(Tokens $stat.Sum)</b>"))
        Table @('날짜', '입력+출력', '토큰') $rows @(2)
        $rows = New-Rows
        foreach ($m in @($ai.claude.models.PSObject.Properties | Sort-Object { [double]$_.Value[2] } -Descending)) {
            $rows.Add(@((Esc $m.Name), (Tokens $m.Value[0]), (Tokens $m.Value[1]), (Tokens $m.Value[2])))
        }
        Table @('모델', '입력', '캐시 읽기', '출력') $rows @(1, 2, 3)
        Html "<p class='m'>요금제 한도 %는 PC에 기록이 없어 토큰 수만 보여 줍니다.</p>"
    }
} catch { Html "<p class='m'>$(Esc $_.Exception.Message)</p>" }
Html '</section>'

# ---------------------------------------------------------------- 보고서
Step '보고서 쓰기'
New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null
$path = Join-Path $ReportDir ('PC관리_{0:yyyyMMdd_HHmmss}.html' -f $start)
$list = if ($warns.Count) { '<ul>' + (($warns | ForEach-Object { "<li>$(Esc $_)</li>" }) -join '') + '</ul>' } else { '<p>지금 손봐야 할 것은 없습니다.</p>' }
$mode = if ($ReportOnly) { '점검만 (아무것도 지우지 않음)' } else { '정리와 점검' }
$html = @"
<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>PC 점검 보고서</title><style>
:root{--bg:#f6f8f8;--card:#fff;--ink:#1d2a2e;--sub:#6a7b81;--line:#e2e9e9;--ok:#0a7d4f;--okbg:#e3f6ec;--warn:#9a5b00;--warnbg:#fff1d6;--bad:#b42318;--badbg:#fde7e4;--bar:#12a089}
@media (prefers-color-scheme:dark){:root{--bg:#161b1e;--card:#1f2529;--ink:#eef2f3;--sub:#94a3a8;--line:#353f44;--ok:#5fd3a0;--okbg:#143326;--warn:#f3c26b;--warnbg:#3a2c0f;--bad:#ff9d93;--badbg:#431a16;--bar:#2fc4a6}}
body{font:15px/1.6 'Malgun Gothic',sans-serif;max-width:940px;margin:32px auto;padding:0 16px;color:var(--ink);background:var(--bg)}
section{background:var(--card);border-radius:12px;padding:16px 22px;margin:16px 0}h2{font-size:18px;margin:4px 0 12px}h3{font-size:14px;color:var(--sub);margin:20px 0 6px}li{margin:6px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px}.k{color:var(--sub);font-size:13px}.v{font-size:17px}
.tw{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
th{color:var(--sub);font-size:13px;white-space:nowrap}.r{text-align:right;white-space:nowrap}.m{color:var(--sub)}
.b{padding:1px 9px;border-radius:99px;font-size:12.5px;white-space:nowrap}.b.ok{color:var(--ok);background:var(--okbg)}.b.warn{color:var(--warn);background:var(--warnbg)}.b.bad{color:var(--bad);background:var(--badbg)}
.bar{height:8px;margin-top:8px;border-radius:99px;background:var(--line);overflow:hidden;min-width:110px}.bar i{display:block;height:100%;background:var(--bar)}.bar.warn i{background:var(--warn)}.bar.bad i{background:var(--bad)}
pre{padding:12px;background:var(--bg);border-radius:8px;overflow-x:auto;font:12.5px/1.5 Consolas,monospace}
</style></head><body><h1>PC 점검 보고서</h1><p>$(Esc $env:COMPUTERNAME) · $('{0:yyyy-MM-dd HH:mm}' -f $start) · $mode · $([math]::Round(((Get-Date) - $start).TotalSeconds))초 걸림</p>
<section><h2>주의할 점</h2>$list</section>
<section><h2>한눈에 보기</h2><div class="cards">$cards</div></section>$body</body></html>
"@
[IO.File]::WriteAllText($path, $html, (New-Object System.Text.UTF8Encoding($true)))
if (-not $ReportOnly) {
    Get-ChildItem -LiteralPath $ReportDir -Filter 'PC관리_*.html' -File -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -lt $start.AddDays(-$KeepReportDays) } | Remove-Item -Force -ErrorAction SilentlyContinue
}
Step "완료: $path"
if ($OpenReport) { Start-Process -FilePath $path }
