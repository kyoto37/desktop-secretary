#requires -Version 5.1
# 비서 전용 파이썬과 부품을 정해진 버전 그대로 받아 .runtime 폴더에 넣는다. PC에 깔린 파이썬은 쓰지도 바꾸지도 않는다.
# 어느 PC에서나 같은 환경이 되도록 버전은 여기 한 곳에만 적는다(아스프릿 작업용 파이썬 3.15와 같은 판). 내용을 바꾸면 $EnvId도 새 이름으로 바꾼다.
#   Environment.ps1              없으면 받아서 만들고, 그 폴더를 알려 준다
#   Environment.ps1 -PathOnly    만들어져 있으면 그 폴더를 알려 주고, 없으면 아무것도 안 한다
param([switch]$PathOnly)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }

$EnvId = 'py3.15.3-2'
$Python = '3.15.3'
$Parts = @(
    @{ To = ''; Url = 'https://www.python.org/ftp/python/3.15.3/python-3.15.3-amd64.zip'
       Sha = 'dbc2e800084e725942726e67cc8d9e65574b3c8287f3f09bb89429a8ac284307' }
    @{ To = 'Lib\site-packages'; Url = 'https://files.pythonhosted.org/packages/44/05/fdb6a79aee10861165526b41b7b440e36ee1ff58613b2fbefe3acbf06d4f/pillow-13.0.0-cp315-cp315-win_amd64.whl'
       Sha = 'd4737f50d23ddd11d6685faacbb9252887dde0bc7997127757247983d74399d6' }
    @{ To = 'Lib\site-packages'; Url = 'https://files.pythonhosted.org/packages/50/bc/d2651b155ecc608a77e6f4d15495c11f14f19bb98f8bf0c5b0d38f86dda1/numpy-2.5.4-cp315-cp315-win_amd64.whl'
       Sha = '332f3378fe077dd850e677ec01bdcc4f22368fb5d50ef10b2c79230b1bf5a592' }
    @{ To = 'Lib\site-packages'; Url = 'https://files.pythonhosted.org/packages/b2/40/e8c3938d34f22e629a7c599482360b1cadebc22b3c5b25bbbdccded52624/opencv_python-5.1.0.95-cp37-abi3-win_amd64.whl'
       Sha = 'ab505983b1c1e21e89b5c43bf59cccc805b8aa7981f4385a17812efa63ceccb9' }
)

$root = Join-Path (Split-Path $PSScriptRoot) '.runtime'          # 비서 폴더 바로 아래
$dest = Join-Path $root $EnvId
if (Test-Path -LiteralPath (Join-Path $dest 'pythonw.exe')) { return $dest }      # 다 만든 뒤에만 이 이름이 된다
if ($PathOnly) { return }

if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { throw '64비트 인텔·AMD 윈도우에서만 쓸 수 있습니다.' }
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.IO.Compression.FileSystem
New-Item -ItemType Directory -Force -Path $root | Out-Null
Get-ChildItem -LiteralPath $root -Directory -Filter 'new-*' | Where-Object { $_.CreationTime -lt (Get-Date).AddHours(-2) } |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue                      # 예전에 만들다 만 것
$work = Join-Path $root ('new-' + $PID)
$new = Join-Path $work 'env'
New-Item -ItemType Directory -Force -Path $new | Out-Null
try {
    foreach ($p in $Parts) {
        $zip = Join-Path $work 'part.zip'
        Invoke-WebRequest -Uri $p.Url -OutFile $zip -UseBasicParsing -TimeoutSec 600
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $p.Sha) { throw "받은 파일이 정해 둔 것과 다릅니다: $($p.Url)" }
        [IO.Compression.ZipFile]::ExtractToDirectory($zip, (Join-Path $new $p.To))
        Remove-Item -LiteralPath $zip
    }
    # PC에 따로 깔린 부품이 섞여 들어오지 않게, 이 폴더 안의 것만 쓴다
    [IO.File]::WriteAllText((Join-Path $new 'Lib\site-packages\sitecustomize.py'), @'
import os, sys
_root = os.path.normcase(sys.base_prefix) + os.sep
sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.abspath(p)).startswith(_root)]
'@)
    $check = "import sys, tkinter, PIL.Image, PIL.ImageTk, numpy, cv2; tkinter.Tcl(); sys.exit(sys.version.split()[0] != '$Python')"
    & (Join-Path $new 'python.exe') -I -c $check | Out-Null
    if ($LASTEXITCODE -ne 0) { throw '받은 파이썬이 제대로 켜지지 않습니다.' }
    for ($i = 0; ; $i++) {                                                         # 백신이 잠깐 잡고 있을 수 있다
        try { [IO.Directory]::Move($new, $dest); break } catch { if ($i -ge 20) { throw }; Start-Sleep -Milliseconds 500 }
    }
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}
return $dest
