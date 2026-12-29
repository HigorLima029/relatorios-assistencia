#!/usr/bin/env bash
# Instala o que falta, monta a tela e abre o sistema em http://localhost:8100 (só neste computador).
#   ./run.sh          dados reais (precisa do .env)
#   ./run.sh --demo   dados inventados
#   ./run.sh --link   também cria um link temporário, para mostrar a alguém de fora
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

LINK=0
for opcao in "$@"; do
  case "$opcao" in
    --demo) export DEMO=1 ;;
    --link) LINK=1 ;;
    *) echo "Não conheço a opção $opcao. Use --demo ou --link."; exit 1 ;;
  esac
done
if [ "${DEMO:-}" != 1 ] && [ ! -f .env ]; then
  cp .env.example .env
  echo "Criei o arquivo .env. Preencha as chaves e rode de novo."
  exit 1
fi

export PATH="$PATH:$HOME/.local/bin"
if [ "$LINK" = 1 ]; then
  if ! command -v cloudflared >/dev/null; then
    echo "Falta o programa cloudflared, que cria o link. Para instalar no Linux:"
    echo "  mkdir -p ~/.local/bin"
    echo "  curl -L -o ~/.local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
    echo "  chmod +x ~/.local/bin/cloudflared"
    exit 1
  fi
  CODIGO_LINK="$(backend/$VPY -c 'import secrets; print(secrets.token_urlsafe(18))')"
  export CODIGO_LINK
fi

cd backend
if [ "$LINK" = 0 ]; then
  echo
  echo "Abra http://localhost:8100   (para parar: Ctrl+C)"
  exec "$VPY" -m uvicorn app.main:app --host 127.0.0.1 --port 8100 --log-level warning
fi

REGISTRO="$(mktemp)"
"$VPY" -m uvicorn app.main:app --host 127.0.0.1 --port 8100 --log-level warning &
SERVIDOR=$!
cloudflared tunnel --url http://127.0.0.1:8100 >"$REGISTRO" 2>&1 &
TUNEL=$!
trap 'kill $SERVIDOR $TUNEL 2>/dev/null || true; rm -f "$REGISTRO"' EXIT
trap 'exit 0' INT TERM
echo
echo "Criando o link, espere alguns segundos..."
ENDERECO=""
for _ in $(seq 40); do
  kill -0 $SERVIDOR 2>/dev/null || { echo "O sistema não subiu. Ele já está aberto em outro terminal?"; exit 1; }
  kill -0 $TUNEL 2>/dev/null || break
  ENDERECO="$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$REGISTRO" | grep -v '//api\.' | head -1 || true)"
  [ -n "$ENDERECO" ] && break
  sleep 1
done
if [ -z "$ENDERECO" ]; then
  echo "Não consegui criar o link. O que o cloudflared disse:"
  tail -5 "$REGISTRO"
  exit 1
fi
echo
echo "Mande este link inteiro (vale até você apertar Ctrl+C):"
echo
echo "  $ENDERECO/?acesso=$CODIGO_LINK"
echo
echo "Neste computador, continua em http://localhost:8100"
wait $SERVIDOR
