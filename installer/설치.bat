@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "%~dp0install.ps1" (
  echo 압축을 먼저 풀어 주세요. 파일을 오른쪽 클릭하고 "압축 풀기"를 누르시면 됩니다.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
pause
