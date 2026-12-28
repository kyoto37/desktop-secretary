#requires -Version 5.1
# 데스크톱 비서를 이 PC에 설치한다. 관리자 권한은 필요 없다. 다시 실행하면 프로그램만 새것으로 바꾸고 설정·메모·알림은 그대로 둔다.
param([string]$Target = (Join-Path $env:USERPROFILE 'desktop-pet'), [switch]$NoStart)
$ErrorActionPreference = 'Stop'
trap {
    Write-Host ''
    Write-Host "설치가 끝나지 않았습니다: $_" -ForegroundColor Red
    Write-Host '이 창의 글을 Claude에게 보여 주시면 고쳐 드립니다.'
    exit 1
}
$src = Join-Path $PSScriptRoot 'app'                  # 설치.zip으로 받은 것
$repo = Split-Path $PSScriptRoot                       # GitHub에서 저장소를 통째로 받은 것

function Step($t) { Write-Host ''; Write-Host "▶ $t" -ForegroundColor Cyan }

function Find-Claude {
    $c = Get-Command claude.exe -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*\WindowsApps\*' } | Select-Object -First 1
    if ($c) { return $c.Source }
    $e = Join-Path $env:USERPROFILE '.local\bin\claude.exe'
    if (Test-Path -LiteralPath $e) { return $e }
    foreach ($g in @("$env:LOCALAPPDATA\Claude-Data\*\claude-code", "$env:APPDATA\Claude\claude-code", "$env:LOCALAPPDATA\Claude\claude-code",
                     "$env:LOCALAPPDATA\Packages\Claude_*\LocalCache\Roaming\Claude\claude-code")) {
        $f = Get-ChildItem -Path $g -Filter claude.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($f) { return $f.FullName }
    }
    return $null
}

Write-Host '데스크톱 비서를 설치합니다. 몇 분 걸릴 수 있습니다.'
$packed = Test-Path -LiteralPath (Join-Path $src '프로그램\pet.py')
if (-not $packed -and -not (Test-Path -LiteralPath (Join-Path $repo 'version.json'))) { throw '압축을 먼저 풀어 주세요. 비서 파일이 보이지 않습니다.' }

Step "비서 파일 넣기: $Target"
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains($Target + '\') } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }      # 이 폴더에서 켜 둔 비서만 끈다
New-Item -ItemType Directory -Force -Path $Target | Out-Null
$names = { param($dir) try { @((Get-Content -LiteralPath (Join-Path $dir 'version.json') -Raw -Encoding UTF8 | ConvertFrom-Json).files.PSObject.Properties.Name) } catch { @() } }
$before = & $names $Target                             # 앞 판의 파일 목록
$keep = Test-Path -LiteralPath (Join-Path $Target 'config.json')
if ($packed) {
    Get-ChildItem -LiteralPath $src | Where-Object { -not ($keep -and $_.Name -eq 'config.json') } |
        ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $Target -Recurse -Force }
} else {
    foreach ($n in @(& $names $repo) + 'version.json') {
        $to = Join-Path $Target $n
        New-Item -ItemType Directory -Force -Path (Split-Path $to) | Out-Null
        Copy-Item -LiteralPath (Join-Path $repo $n) -Destination $to -Force
    }
    if (-not $keep) { Copy-Item -LiteralPath (Join-Path $repo 'config.example.json') -Destination (Join-Path $Target 'config.json') }
}

$now = & $names $Target
foreach ($n in @($before | Where-Object { $_ -notin $now }) + 'DriverUpdate.ps1') {      # 앞 판에만 있던 파일은 치운다
    $old = Join-Path $Target $n
    if ($n -match '\.(py|pyw|ps1|npy|png)$' -and $n -notmatch '\.\.' -and (Test-Path -LiteralPath $old)) { Remove-Item -LiteralPath $old }
}

Step '비서 전용 파이썬과 부품 받기 (몇 분 걸립니다)'
$own = & (Join-Path $Target '프로그램\Environment.ps1')
Push-Location $Target
try { & (Join-Path $own 'python.exe') -c "import sys; sys.path.insert(0, '프로그램'); import tkinter, pet; assert 'jelly' in pet.SKINS" } finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { throw '비서를 불러오지 못했습니다. 위에 나온 글을 Claude에게 보여 주세요.' }

Step 'Claude Code 확인 (질문 답변과 어제의 소식에 씁니다)'
$cl = Find-Claude
if (-not $cl) {
    $a = Read-Host 'Claude Code가 없습니다. 지금 설치할까요? 없어도 나머지 기능은 됩니다. (Y/N)'
    if ($a -match '^\s*[Yyㅛ]') {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -Command 'irm https://claude.ai/install.ps1 | iex'
        $cl = Find-Claude
    }
}
if ($cl) { Write-Host "  $cl" } else { Write-Host '  Claude Code 없이 계속합니다.' -ForegroundColor Yellow }

Step '자동 실행 등록'
& (Join-Path $Target '프로그램\autostart.ps1') | Out-Null
$launcher = (Get-ChildItem -LiteralPath $Target -Filter *.pyw | Select-Object -First 1).FullName
$pyw = Join-Path $own 'pythonw.exe'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'AI 비서.lnk'))
$s.TargetPath = $pyw
$s.Arguments = '"' + $launcher + '"'
$s.WorkingDirectory = $Target
$s.Save()

if (-not $NoStart) { Start-Process -FilePath $pyw -ArgumentList ('"' + $launcher + '"') -WorkingDirectory $Target }
Write-Host ''
Write-Host '설치가 끝났습니다. 화면 오른쪽 아래에 비서가 나타납니다.' -ForegroundColor Green
if ($cl) { Write-Host '처음 한 번: 비서를 오른쪽 클릭 → 설정 → "클로드 로그인 창 열기" → 뜬 창에 /login 을 입력해 로그인해 주세요.' }
