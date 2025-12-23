#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"

cd "$BACKEND_DIR"

if [ ! -d ".venv" ]; then
  echo "🐍 Creating venv..."
  python3 -m venv .venv
fi

source .venv/bin/activate

echo "⬆️  Upgrading pip..."
python -m pip install --upgrade pip

echo "📦 Installing backend dependencies..."
python -m pip install -r requirements.txt

export PYTHONPATH="$BACKEND_DIR"

echo
echo "🌐 Starting backend on http://127.0.0.1:8000"
echo "👉 UI: http://127.0.0.1:8000/ui/index.html"
echo "👉 API docs: http://127.0.0.1:8000/docs"
echo

python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

