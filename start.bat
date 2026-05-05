@echo off
chcp 65001 >nul
echo ========================================
echo   AI Image Studio - Startup
echo ========================================
echo.

:: Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.9+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

:: Check .env file
if not exist ".env" (
    echo [INFO] No .env file found. Creating from template...
    copy ".env.example" ".env" >nul
    echo [IMPORTANT] Please edit .env and set your DMXAPI_KEY before starting!
    echo.
    notepad ".env"
)

:: Install dependencies
echo [1/2] Installing dependencies...
pip install -r requirements.txt -q
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

:: Start server
echo [2/2] Starting AI Image Studio server...
echo.
echo ========================================
echo   Server running at: http://localhost:8000
echo   Press Ctrl+C to stop
echo ========================================
echo.

python server.py
