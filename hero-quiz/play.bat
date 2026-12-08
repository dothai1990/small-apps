@echo off
chcp 65001 >nul
setlocal
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
title Dai Chien Do Vui - may chu (dung dong cua so nay khi dang choi)

rem --- tim Python: PATH, py launcher, roi duong dan day du ---
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY ( where py >nul 2>nul && set "PY=py" )
if not defined PY if exist "%LocalAppData%\Programs\Python\Python310\python.exe" set "PY=%LocalAppData%\Programs\Python\Python310\python.exe"
if not defined PY (
  echo Khong tim thay Python tren may.
  echo Cai Python 3 tu https://www.python.org/downloads/ roi chay lai.
  pause
  exit /b 1
)

where claude >nul 2>nul
if errorlevel 1 (
  echo CANH BAO: khong thay lenh "claude" - tro choi can Claude Code da dang nhap de soan cau hoi.
  echo.
)

echo DAI CHIEN DO VUI - dang mo http://localhost:8347
echo Dong cua so nay = tat tro choi.
"%PY%" server.py --open
echo.
echo May chu da dung. Nhan phim bat ky de dong.
pause >nul
