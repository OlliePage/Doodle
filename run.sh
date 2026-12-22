#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "Creating local Python environment..."
  python3 -m venv .venv
fi

source .venv/bin/activate

if ! python -c "import streamlit, openai, PIL, reportlab, pymupdf, pypdf, sys; sys.platform != 'darwin' or __import__('Vision')" >/dev/null 2>&1; then
  echo "Installing Doodle dependencies..."
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt
fi

python -m streamlit run app.py
