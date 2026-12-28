#requires -Version 5.1
# 비서가 PC에 대한 질문에 답할 때 볼 정보를 읽어 글로 내보낸다. 읽기만 하고 아무것도 바꾸지 않으며 관리자 권한도 필요 없다.
# 파일 내용, 파일 이름, 열린 창 제목, 실행 명령줄, 계정·컴퓨터 이름은 읽어 내보내지 않는다.
param([Parameter(Mandatory = $true)][ValidateSet('Programs', 'System', 'Running', 'Disks', 'Network')][string]$Kind)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
function Part($name, [scriptblock]$body) {       # 한 항목을 못 읽어도 나머지는 내보낸다
    Write-Output "[$name]"
    try { $r = @(& $body); if ($r.Count) { $r } else { '(없음)' } } catch { "(읽지 못함: $($_.Exception.Message))" }
}
function GB($n) { '{0:N1} GB' -f ([double]$n / 1GB) }

function Get-Programs {
    Part '설치된 프로그램: 이름 | 버전 | 만든 곳 | 설치일' {
        $keys = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
                'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
                'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
        Get-ItemProperty -Path $keys -ErrorAction SilentlyContinue |
            Where-Object { $_.DisplayName -and $_.SystemComponent -ne 1 -and -not $_.ParentKeyName } |
            ForEach-Object { '{0} | {1} | {2} | {3}' -f ([string]$_.DisplayName).Trim(), $_.DisplayVersion, $_.Publisher, $_.InstallDate } |
            Sort-Object -Unique
    }
    Part 'Microsoft Store 방식으로 깔린 앱: 이름 | 버전' {
        Get-AppxPackage | Where-Object { -not $_.IsFramework -and $_.SignatureKind -ne 'System' } |
            ForEach-Object { '{0} | {1}' -f $_.Name, $_.Version } | Sort-Object -Unique
    }
}
function Get-System {
    Part 'Windows' {
        $os = Get-CimInstance Win32_OperatingSystem
        $v = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
        "$($os.Caption) $($v.DisplayVersion), 빌드 $($os.BuildNumber).$($v.UBR), $($os.OSArchitecture)"
        '마지막으로 켠 때: {0:yyyy-MM-dd HH:mm}' -f $os.LastBootUpTime
        '메모리: 전체 {0}, 남음 {1}' -f (GB ($os.TotalVisibleMemorySize * 1KB)), (GB ($os.FreePhysicalMemory * 1KB))
    }
    Part '기종과 메인보드' {
        $c = Get-CimInstance Win32_ComputerSystem; "$($c.Manufacturer) $($c.Model)"
        $b = Get-CimInstance Win32_BaseBoard; "메인보드: $($b.Manufacturer) $($b.Product)"
        $f = Get-CimInstance Win32_BIOS; 'BIOS: {0} ({1:yyyy-MM-dd})' -f $f.SMBIOSBIOSVersion, $f.ReleaseDate
    }
    Part 'CPU' { Get-CimInstance Win32_Processor | ForEach-Object { "$(([string]$_.Name).Trim()), 코어 $($_.NumberOfCores), 스레드 $($_.NumberOfLogicalProcessors), 사용률 $($_.LoadPercentage)%" } }
    Part '메모리 꽂힌 것' { Get-CimInstance Win32_PhysicalMemory | ForEach-Object { "$(GB $_.Capacity), $($_.ConfiguredClockSpeed) MT/s, $(([string]$_.Manufacturer).Trim()) $(([string]$_.PartNumber).Trim())" } }
    Part '그래픽: 이름 | 드라이버 버전 | 드라이버 날짜 | 해상도' {
        Get-CimInstance Win32_VideoController | ForEach-Object { '{0} | {1} | {2:yyyy-MM-dd} | {3}x{4} {5}Hz' -f $_.Name, $_.DriverVersion, $_.DriverDate, $_.CurrentHorizontalResolution, $_.CurrentVerticalResolution, $_.CurrentRefreshRate }
    }
    Part '소리 장치' { Get-CimInstance Win32_SoundDevice | ForEach-Object { $_.Name } }
    Part '배터리' { Get-CimInstance Win32_Battery | ForEach-Object { "$($_.EstimatedChargeRemaining)%" } }
    Part '최근 설치된 Windows 업데이트' {
        Get-CimInstance Win32_QuickFixEngineering | Where-Object InstalledOn | Sort-Object InstalledOn -Descending | Select-Object -First 8 |
            ForEach-Object { '{0} | {1} | {2:yyyy-MM-dd}' -f $_.HotFixID, $_.Description, $_.InstalledOn }
    }
}
function Get-Running {
    Part '실행 중인 프로그램(메모리를 많이 쓰는 순서 60개): 이름 | 설명 | 버전 | 개수 | 메모리 | 켜진 뒤 쓴 CPU 시간(초)' {
        Get-Process | Group-Object ProcessName | ForEach-Object {
            $p = $_.Group | Select-Object -First 1
            $desc = $ver = ''
            try { $desc = $p.Description; $ver = $p.ProductVersion } catch { }
            [pscustomobject]@{ Name = $_.Name; Desc = $desc; Ver = $ver; N = $_.Count
                Mem = ($_.Group | Measure-Object WorkingSet64 -Sum).Sum; Cpu = ($_.Group | Measure-Object CPU -Sum).Sum }
        } | Sort-Object Mem -Descending | Select-Object -First 60 |
            ForEach-Object { '{0} | {1} | {2} | {3} | {4:N0} MB | {5:N0}' -f $_.Name, $_.Desc, $_.Ver, $_.N, ($_.Mem / 1MB), $_.Cpu }
    }
    Part 'Windows를 켤 때 같이 켜지는 프로그램' { Get-CimInstance Win32_StartupCommand | ForEach-Object { $_.Name } | Sort-Object -Unique }
}
function Get-Disks {
    Part '드라이브: 글자 | 형식 | 전체 | 남음' {
        Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=2 or DriveType=3' | Where-Object Size |
            ForEach-Object { '{0} | {1} | {2} | {3}' -f $_.DeviceID, $_.FileSystem, (GB $_.Size), (GB $_.FreeSpace) }
    }
    Part '디스크 장치: 이름 | 종류 | 연결 | 크기 | 상태' {
        Get-PhysicalDisk | ForEach-Object { '{0} | {1} | {2} | {3} | {4}' -f $_.FriendlyName, $_.MediaType, $_.BusType, (GB $_.Size), $_.HealthStatus }
    }
}
function Get-Network {
    Part '연결된 네트워크 장치: 이름 | 장치 | 속도 | 이 PC의 내부 주소' {
        Get-NetAdapter | Where-Object Status -eq 'Up' | ForEach-Object {
            $ip = (Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue).IPAddress -join ', '
            '{0} | {1} | {2} | {3}' -f $_.Name, $_.InterfaceDescription, $_.LinkSpeed, $ip
        }
    }
}
& "Get-$Kind"
