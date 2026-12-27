#requires -Version 5.1
# Registers (or with -Remove, unregisters) the desktop secretary in the Windows Startup folder.
# Kept ASCII-only on purpose so Windows PowerShell 5.1 reads it correctly without a BOM.
#   powershell -NoProfile -ExecutionPolicy Bypass -File autostart.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File autostart.ps1 -Remove
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'DesktopSecretary.lnk'

if ($Remove) {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    Write-Host "removed: $link"
    return
}

# The launcher is the only .pyw file in this folder.
$launcher = Get-ChildItem -LiteralPath $PSScriptRoot -Filter *.pyw | Select-Object -First 1
if (-not $launcher) { throw "launcher (.pyw) not found in $PSScriptRoot" }

# Prefer the pinned private Python (.runtime), then an older .venv, then whatever python is on PATH.
$own = & (Join-Path $PSScriptRoot 'Environment.ps1') -PathOnly
$exe = if ($own) { Join-Path $own 'python.exe' } else { Join-Path $PSScriptRoot '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $exe)) { $exe = & python -c "import sys; print(sys.executable)" }
$pyw = Join-Path (Split-Path $exe) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pyw)) { $pyw = $exe }

$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath = $pyw
$s.Arguments = '"' + $launcher.FullName + '"'
$s.WorkingDirectory = $PSScriptRoot
$s.Save()

Write-Host "created: $link"
Write-Host "target : $pyw"
Write-Host "exists : $(Test-Path -LiteralPath $link)"
