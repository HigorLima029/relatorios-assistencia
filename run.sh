#!/usr/bin/env bash
# Instala o que falta, monta a tela e abre o sistema em http://localhost:8100 (só neste computador).
#   ./run.sh          dados reais (precisa do .env)
#   ./run.sh --demo   dados inventados
set -euo pipefail
cd "$(dirname "$0")"

case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) PY=python ;; *) PY=python3 ;; esac
[ -d backend/.venv ] || "$PY" -m venv backend/.venv
if [ -d backend/.venv/Scripts ]; then VPY=.venv/Scripts/python; else VPY=.venv/bin/python; fi
if [ ! -f backend/.venv/.pronto ] || [ backend/requirements.txt -nt backend/.venv/.pronto ]; then
  backend/$VPY -m pip install -q -r backend/requirements.txt
  touch backend/.venv/.pronto
fi
if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src frontend/public frontend/index.html frontend/package.json \
     -newer frontend/dist/index.html -print -quit)" ]; then
  (cd frontend && npm install --no-fund --no-audit && npm run build)
fi

if [ "${1:-}" = "--demo" ]; then
  export DEMO=1
elif [ ! -f .env ]; then
  cp .env.example .env
  echo "Criei o arquivo .env. Preencha as chaves e rode de novo."
  exit 1
fi
echo
echo "Abra http://localhost:8100   (para parar: Ctrl+C)"
cd backend && exec "$VPY" -m uvicorn app.main:app --host 127.0.0.1 --port 8100 --log-level warning
