@echo off
setlocal
title Smart Parking - Server
pushd "%~dp0" || (
    echo Khong mo duoc thu muc Smart Parking.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Khong tim thay Python trong .venv. Xem muc Cai dat tren Windows trong README.md.
    pause
    popd
    exit /b 1
)

".venv\Scripts\python.exe" -m server.main
set "app_exit=%errorlevel%"
if not "%app_exit%"=="0" (
    echo Server dung voi ma loi %app_exit%.
    pause
)
popd
exit /b %app_exit%
