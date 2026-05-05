@echo off
cd /d "%~dp0"
echo AI Image Studio — Starting HTTP server...
echo.
echo   Open: http://localhost:8000/ai-image-studio.html
echo.
powershell -ExecutionPolicy Bypass -File "%~dp0server.ps1"
pause
