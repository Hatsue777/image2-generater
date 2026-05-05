#!/bin/bash
echo "========================================"
echo "  AI Image Studio - Startup"
echo "========================================"
echo

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] Python3 is not installed."
    echo "Please install Python 3.9+ from https://www.python.org/downloads/"
    exit 1
fi

# Check .env file
if [ ! -f ".env" ]; then
    echo "[INFO] No .env file found. Creating from template..."
    cp ".env.example" ".env"
    echo "[IMPORTANT] Please edit .env and set your DMXAPI_KEY before starting!"
    echo
    ${EDITOR:-nano} ".env"
fi

# Install dependencies
echo "[1/2] Installing dependencies..."
pip3 install -r requirements.txt -q
if [ $? -ne 0 ]; then
    echo "[ERROR] Failed to install dependencies."
    exit 1
fi

# Start server
echo "[2/2] Starting AI Image Studio server..."
echo
echo "========================================"
echo "  Server running at: http://localhost:8000"
echo "  Press Ctrl+C to stop"
echo "========================================"
echo

python3 server.py
