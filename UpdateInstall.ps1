#requires -Version 5.1
# 고른 업데이트만 설치한다(관리자 권한 필요). 진행 상황은 -Log 파일에 한 줄에 하나씩 JSON으로 적고, 비서의 창이 그것을 읽어 보여 준다.
# 다시 시작은 하지 않는다. 복원 지점을 못 만들면 -NoRestore가 없는 한 설치하지 않고 멈춘다.
param([Parameter(Mandatory = $true)][string]$Ids, [Parameter(Mandatory = $true)][string]$Log, [switch]$NoRestore)
$ErrorActionPreference = 'Stop'
$enc = New-Object System.Text.UTF8Encoding($false)
function Say($h) { [IO.File]::AppendAllText($Log, (ConvertTo-Json -InputObject $h -Compress) + "`n", $enc) }
trap { Say @{ state = 'error'; msg = [string]$_ }; exit 1 }

$want = @($Ids -split ',' | Where-Object { $_ -match '^[0-9a-fA-F-]{36}$' })
if (-not $want.Count) { throw '설치할 업데이트가 없습니다.' }

# 설치 도중 꺼지면 위험하므로 배터리로 쓰는 중이면 멈춘다 (BatteryStatus 1 = 충전기 없이 사용 중)
if (@(Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Where-Object { $_.BatteryStatus -eq 1 }).Count) { throw '충전기를 연결한 뒤 다시 설치해 주세요.' }

if (-not $NoRestore) {
    Say @{ state = 'restore' }
    try { Checkpoint-Computer -Description 'AI 비서 업데이트 전' -RestorePointType MODIFY_SETTINGS -WarningAction Stop }
    catch {
        $why = [string]$_.Exception.Message
        # Windows는 하루에 하나만 만들게 하므로, 하루 안에 만든 것이 있으면 그것으로 충분하다
        $recent = $false
        try {
            $recent = [bool](@(Get-ComputerRestorePoint) | Where-Object {
                [Management.ManagementDateTimeConverter]::ToDateTime($_.CreationTime) -gt (Get-Date).AddDays(-1) })
        } catch { }
        if (-not $recent) { Say @{ state = 'norestore'; msg = $why }; exit 0 }
    }
}

Say @{ state = 'search' }
$session = New-Object -ComObject Microsoft.Update.Session
$query = ($want | ForEach-Object { "UpdateID='$_'" }) -join ' or '
$found = @($session.CreateUpdateSearcher().Search($query).Updates | ForEach-Object { $_ })
$ok = 0; $reboot = $false
foreach ($id in $want) {
    $u = $found | Where-Object { "$($_.Identity.UpdateID)" -eq $id -and -not $_.IsInstalled } | Select-Object -First 1
    if (-not $u) { Say @{ state = 'fail'; id = $id; msg = '이미 설치됐거나 더는 제공되지 않습니다.' }; continue }
    try {
        if (-not $u.EulaAccepted) { $u.AcceptEula() }
        $c = New-Object -ComObject Microsoft.Update.UpdateColl
        [void]$c.Add($u)
        if (-not $u.IsDownloaded) {
            Say @{ state = 'download'; id = $id }
            $dl = $session.CreateUpdateDownloader(); $dl.Updates = $c
            $r = $dl.Download()
            if ($r.ResultCode -ne 2) { throw ('내려받지 못했습니다 (0x{0:X8})' -f $r.HResult) }
        }
        Say @{ state = 'install'; id = $id }
        $in = $session.CreateUpdateInstaller(); $in.Updates = $c
        if ($in.RebootRequiredBeforeInstallation) { $reboot = $true; throw '먼저 PC를 다시 시작해야 합니다.' }
        $r = $in.Install()
        if ($r.ResultCode -ne 2) { throw ('설치하지 못했습니다 (0x{0:X8})' -f $r.GetUpdateResult(0).HResult) }
        if ($r.RebootRequired) { $reboot = $true }
        $ok++
        Say @{ state = 'ok'; id = $id }
    } catch { Say @{ state = 'fail'; id = $id; msg = [string]$_.Exception.Message } }
}
Say @{ state = 'done'; ok = $ok; total = $want.Count; reboot = $reboot }
