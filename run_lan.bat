@echo off
cd /d "%~dp0"

echo Starting Dixon Media Library on the LAN (HTTPS)...
echo Visit https://<this-pc-hostname>.local:8000 from a phone on the same WiFi.
echo (One-time setup required first - see the README's PWA setup section.)
echo To stop the server, close this window or press Ctrl+C.
echo.

python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --ssl-keyfile certs\dev-key.pem --ssl-certfile certs\dev-cert.pem

echo.
echo Server stopped.
pause
