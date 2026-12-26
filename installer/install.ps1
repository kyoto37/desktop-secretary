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
$src = Join-Path $PSScriptRoot 'app'

function Step($t) { Write-Host ''; Write-Host "▶ $t" -ForegroundColor Cyan }

# 쓸 수 있는 파이썬(3.12 이상, tkinter 포함)이면 실행 파일 위치를, 아니면 $null을 돌려준다
function Test-Python($exe, $pre) {
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $exe @pre -c "import sys, tkinter; print(sys.executable if sys.version_info >= (3, 12) else '')" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) { return ([string]($out | Select-Object -Last 1)).Trim() }
    } catch { }
    return $null
}

function Find-Python {
    if (Get-Command py -ErrorAction SilentlyContinue) { $p = Test-Python 'py' @('-3'); if ($p) { return $p } }
    if (Get-Command python -ErrorAction SilentlyContinue) { $p = Test-Python 'python' @(); if ($p) { return $p } }
    foreach ($r in @("$env:LOCALAPPDATA\Programs\Python", $env:ProgramFiles)) {
        foreach ($d in @(Get-ChildItem -Path "$r\Python3*" -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
            $e = Join-Path $d.FullName 'python.exe'
            if (Test-Path -LiteralPath $e) { $p = Test-Python $e @(); if ($p) { return $p } }
        }
    }
    return $null
}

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
if (-not (Test-Path -LiteralPath (Join-Path $src 'pet.py'))) { throw '압축을 먼저 풀어 주세요. app 폴더가 보이지 않습니다.' }

Step '파이썬 확인'
$py = Find-Python
if (-not $py) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw '파이썬이 없고 자동으로 설치할 수도 없습니다. https://www.python.org/downloads/ 에서 파이썬을 설치한 뒤 다시 실행해 주세요.'
    }
    Write-Host '파이썬이 없어 설치합니다.'
    & winget install --id Python.Python.3.13 -e --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
    $py = Find-Python
    if (-not $py) { throw '파이썬 설치가 끝나지 않았습니다. 이 창을 닫고 설치를 한 번 더 실행해 주세요.' }
}
Write-Host "  $py"

Step "비서 파일 넣기: $Target"
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains($Target + '\') } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }      # 이 폴더에서 켜 둔 비서만 끈다
New-Item -ItemType Directory -Force -Path $Target | Out-Null
$keep = Test-Path -LiteralPath (Join-Path $Target 'config.json')
Get-ChildItem -LiteralPath $src | Where-Object { -not ($keep -and $_.Name -eq 'config.json') } |
    ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $Target -Recurse -Force }

$old = Join-Path $Target 'DriverUpdate.ps1'      # 앞 판에만 있던 파일. 고르는 창(update_ui.py)으로 바뀌었다
if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old }

Step '필요한 부품 받기'
$vpy = Join-Path $Target '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $vpy)) {
    & $py -m venv (Join-Path $Target '.venv')
    if ($LASTEXITCODE -ne 0) { throw '파이썬 환경을 만들지 못했습니다.' }
}
& $vpy -m pip install --disable-pip-version-check --only-binary :all: pillow numpy opencv-python-headless
if ($LASTEXITCODE -ne 0) { throw '부품을 받지 못했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요.' }
Push-Location $Target
try { & $vpy -c "import tkinter, pet; assert 'jelly' in pet.SKINS" } finally { Pop-Location }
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
& (Join-Path $Target 'autostart.ps1') | Out-Null
$launcher = (Get-ChildItem -LiteralPath $Target -Filter *.pyw | Select-Object -First 1).FullName
$pyw = Join-Path $Target '.venv\Scripts\pythonw.exe'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'AI 비서.lnk'))
$s.TargetPath = $pyw
$s.Arguments = '"' + $launcher + '"'
$s.WorkingDirectory = $Target
$s.Save()

if (-not $NoStart) { Start-Process -FilePath $pyw -ArgumentList ('"' + $launcher + '"') -WorkingDirectory $Target }
Write-Host ''
Write-Host '설치가 끝났습니다. 화면 오른쪽 아래에 비서가 나타납니다.' -ForegroundColor Green
if ($cl) { Write-Host '처음 한 번: 비서를 오른쪽 클릭 → 설정 → "클로드 로그인 창 열기" → 뜬 창에 /login 을 입력해 로그인해 주세요.' }
