@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 (
  echo 파이썬 3.11 이상이 필요합니다.
  echo https://www.python.org/downloads/ 에서 설치한 뒤 다시 눌러 주세요.
) else (
  py -3 -X utf8 build_exe.py
)
pause
