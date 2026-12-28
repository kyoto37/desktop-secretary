# 안정성이 확인된 업데이트인지 가르는 기준. 확인되지 않은 것도 목록에는 나오지만 미리 체크하지 않는다.
$DriverDays = 30      # 드라이버는 나온 지 이만큼(일) 지나야 한다
$WindowsDays = 7      # Windows 업데이트는 이만큼(일)

# 미리 체크하지 않는 이유. 빈 글이면 안정된 것으로 본다
function Get-UnstableReason($u) {
    $t = "$($u.Title)"
    if ($u.Type -eq 2) { if ("$($u.DriverClass)" -match 'firmware' -or $t -match 'firmware|bios|펌웨어') { return '펌웨어/BIOS' } }
    elseif ((@($u.Categories | ForEach-Object { "$($_.CategoryID)" }) -contains '3689bdc8-b205-4af4-8d4a-a63924c5e9d5') -or
            $t -match '기능 업데이트|Feature update|^Windows 1\d,? (version|버전)') { return '큰 버전 업그레이드' }
    if ($u.IsBeta -or $t -match 'preview|미리 ?보기|\bbeta\b|베타') { return '미리 보기/베타' }
    if ($u.BrowseOnly) { return '선택 사항' }
    # 백신 정의는 하루에도 몇 번씩 새로 나오는 것이라 날짜를 따지지 않는다
    if ($t -match 'KB2267602|Security Intelligence|보안 인텔리전스') { return '' }
    $days = if ($u.Type -eq 2) { $DriverDays } else { $WindowsDays }
    if (-not $u.LastDeploymentChangeTime) { return '나온 날짜를 알 수 없음' }
    if ($u.LastDeploymentChangeTime -gt (Get-Date).AddDays(-$days)) { return "나온 지 $($days)일이 안 됨" }
    return ''
}
