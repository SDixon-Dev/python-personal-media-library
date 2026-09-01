@echo off
cd /d "%~dp0"

echo Starting Dixon Media Library...
echo.
echo Your browser will open automatically in a couple of seconds.
echo To stop the server, close this window or press Ctrl+C.
echo.

start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:8000"

python -m uvicorn backend.main:app --port 8000

echo.
echo Server stopped.
pause
