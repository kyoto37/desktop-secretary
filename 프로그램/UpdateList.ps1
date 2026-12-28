#requires -Version 5.1
# 이 PC에 필요한 Windows 업데이트와 드라이버를 찾아 -Out 파일에 JSON으로 적는다. 아무것도 설치하지 않으며 관리자 권한도 필요 없다.
param([Parameter(Mandatory = $true)][string]$Out)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'UpdateRules.ps1')
try {
    $res = (New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher().Search('IsInstalled=0 and IsHidden=0')
    $list = @(foreach ($u in @($res.Updates | ForEach-Object { $_ })) {
        [ordered]@{
            id = [string]$u.Identity.UpdateID
            title = [string]$u.Title
            kind = $(if ($u.Type -eq 2) { 'Driver' } else { 'Windows' })
            date = $(if ($u.LastDeploymentChangeTime) { '{0:yyyy-MM-dd}' -f $u.LastDeploymentChangeTime } else { '' })
            size = [double]$u.MaxDownloadSize
            reason = [string](Get-UnstableReason $u)
        }
    })
    $data = [ordered]@{ error = ''; updates = $list }
} catch { $data = [ordered]@{ error = [string]$_.Exception.Message; updates = @() } }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Out) | Out-Null
[IO.File]::WriteAllText($Out, (ConvertTo-Json -InputObject $data -Depth 4), (New-Object System.Text.UTF8Encoding($false)))
