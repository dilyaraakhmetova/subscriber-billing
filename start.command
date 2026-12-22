#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

if [[ "$(uname -s)" == Darwin ]]; then
  export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
fi

if [[ ! -f .venv/.billing-ready || ! -x .venv/bin/python ]]; then
  billing_python="${BILLING_PYTHON:-python3}"
  "$billing_python" -c 'import sqlite3, sys; sys.exit("Нужны Python 3.11+ и SQLite 3.37+." if sys.version_info < (3, 11) or sqlite3.sqlite_version_info < (3, 37) else 0)'
  "$billing_python" -m venv .venv
  .venv/bin/python -m pip install -r requirements-dev.txt
  touch .venv/.billing-ready
fi

if [[ ! -f frontend/dist/index.html ]]; then
  npm --prefix frontend ci --no-audit --no-fund
  npm --prefix frontend run build
fi

if [[ "$#" -eq 0 ]]; then
  set -- --demo
fi

exec .venv/bin/python -m app.launch "$@"
