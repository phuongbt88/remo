#!/bin/bash
# Social Listening Dashboard Launcher
# AZVIDI Real Estate MVP

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
FRONTEND_DIR="$SCRIPT_DIR/frontend"

echo "🚀 Social Listening Dashboard - AZVIDI"
echo "========================================"

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 không có sẵn. Vui lòng cài đặt Python 3.8+"
    exit 1
fi

# Create virtual environment if not exists
if [ ! -d "$BACKEND_DIR/.venv" ]; then
    echo "📦 Tạo virtual environment..."
    python3 -m venv "$BACKEND_DIR/.venv"
fi

# Activate venv
source "$BACKEND_DIR/.venv/bin/activate"

# Install dependencies
echo "📦 Cài đặt dependencies..."
pip install -r "$BACKEND_DIR/requirements.txt" -q

# Check if backend is already running
BACKEND_PID=$(pgrep -f "python.*app.py.*5001" 2>/dev/null || true)
if [ -n "$BACKEND_PID" ]; then
    echo "⚠️  Backend đang chạy (PID: $BACKEND_PID)"
else
    echo "🔧 Khởi động backend server..."
    cd "$BACKEND_DIR"
    python app.py &
    BACKEND_PID=$!
    echo "✅ Backend started (PID: $BACKEND_PID)"
    sleep 2
fi

# Load sample data if database is empty
DB_PATH="$SCRIPT_DIR/data/social_listening.db"
if [ ! -f "$DB_PATH" ] || [ "$(wc -c < "$DB_PATH" 2>/dev/null || echo 0)" -lt 1000 ]; then
    echo "📊 Loading sample data..."
    cd "$BACKEND_DIR"
    python collector.py --sample 100
fi

echo ""
echo "✅ Dashboard ready!"
echo ""
echo "📍 URLs:"
echo "   Backend API: http://localhost:5001"
echo "   Frontend:    Open $FRONTEND_DIR/index.html in browser"
echo "              or run: python -m http.server 8000"
echo ""
echo "📊 Quick Start:"
echo "   1. Backend đang chạy tại port 5001"
echo "   2. Mở frontend/index.html trong browser"
echo "   3. Hoặc chạy: cd $FRONTEND_DIR && python -m http.server 8000"
echo ""
echo "🛑 Để dừng: kill $BACKEND_PID"