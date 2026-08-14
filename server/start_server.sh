#!/bin/bash
echo "============================================"
echo "  Clawd AI - Starting Watermark Server"
echo "============================================"
echo

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] Python3 is not installed."
    echo "Please install Python 3.11+ first."
    exit 1
fi

# Check if venv exists, create if not
if [ ! -d "venv" ]; then
    echo "[*] Creating virtual environment..."
    python3 -m venv venv
    source venv/bin/activate
    echo "[*] Installing dependencies..."
    pip install -r requirements.txt
    echo
    echo "[*] Installing remove-ai-watermarks with visible support..."
    pip install "remove-ai-watermarks[visible]"
    echo
else
    source venv/bin/activate
fi

echo "[*] Starting server on http://localhost:5000"
echo "[*] Press Ctrl+C to stop"
echo
python3 app.py
