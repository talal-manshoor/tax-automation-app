#!/usr/bin/env bash
cd "$(dirname "$0")"
export BACKEND_URL="http://127.0.0.1:8000"
streamlit run frontend/app.py --server.port 8501 --server.baseUrlPath=bank-statement-to-excel