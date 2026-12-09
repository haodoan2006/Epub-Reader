@echo off
cd /d "%~dp0"

if exist "data\auth.json" goto start_server

echo ======================================================
echo   THIET LAP MA PIN BAO VE TRUY CAP TU XA
echo ======================================================
set "USER_PIN="
set /p "USER_PIN=Nhap ma PIN cua ban (nhan Enter de dung mac dinh 123456): "
if "%USER_PIN%"=="" set "USER_PIN=123456"
python web_server.py --set-pin "%USER_PIN%"
if errorlevel 1 (
    echo Loi khi luu ma PIN!
    pause
    exit /b 1
)

:start_server
echo.
echo Dang khoi dong EPUB Web Server...
start "EPUB Web Server" /min python web_server.py

echo.
echo Dang tao link Cloudflare Tunnel de doc tu xa...
echo Tim dong co link dang: https://xxxx.trycloudflare.com
echo Giu cua so nay mo khi dang doc tren dien thoai. Nhan Ctrl+C de tat.
echo ======================================================
bin\cloudflared.exe tunnel --url http://127.0.0.1:8765
echo.
echo Tunnel da dung.
pause
