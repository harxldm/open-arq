#!/usr/bin/env bash
# Sube la API (FastAPI + RAG) y el bot de Telegram al EC2 y los deja como servicios systemd.
# Requiere que Ollama y el modelo arq-experto ya estén instalados (deploy/ollama/deploy.sh).
# Uso: ./deploy/app/deploy_app.sh [host] [llave]
set -euo pipefail

HOST="${1:-${EC2_HOST:?Define EC2_HOST=ubuntu@<ip> o pásalo como argumento}}"
KEY="${2:-${EC2_KEY:?Define EC2_KEY=<ruta a la llave .pem>}}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
REMOTE=medallion_arquitectura
# --delete: borra en el EC2 los archivos que ya no existen en local (excepto .venv y data/)
RS=(rsync -az -e "ssh -i $KEY" --exclude .venv --exclude __pycache__)

[ -f "$ROOT/bot/.env" ] || { echo "Falta bot/.env (copia bot/.env.example)"; exit 1; }

echo ">> Reconstruyendo índice RAG local..."
python3 "$ROOT/api/rag.py" --build

echo ">> Subiendo código y datos..."
ssh -i "$KEY" "$HOST" "mkdir -p ~/$REMOTE/api/data ~/$REMOTE/bot/data ~/$REMOTE/deploy"
"${RS[@]}" --delete --exclude data "$ROOT/api/" "$HOST:~/$REMOTE/api/"
"${RS[@]}" "$ROOT/api/data/conocimiento.db" "$HOST:~/$REMOTE/api/data/"
"${RS[@]}" --delete --exclude data "$ROOT/bot/" "$HOST:~/$REMOTE/bot/"
"${RS[@]}" "$ROOT/deploy/app/arq-api.service" "$ROOT/deploy/telegram/arq-bot.service" "$HOST:~/$REMOTE/deploy/"

echo ">> Instalando dependencias y servicios..."
ssh -i "$KEY" "$HOST" bash -s <<'EOF'
set -e
cd ~/medallion_arquitectura
chmod 600 bot/.env
python3 -m venv --help >/dev/null 2>&1 && python3 -c "import ensurepip" 2>/dev/null \
  || { sudo apt-get update -qq && sudo apt-get install -y -qq python3-venv; }
for d in api bot; do
  [ -d $d/.venv ] || python3 -m venv $d/.venv
  $d/.venv/bin/pip install -q --upgrade pip
  $d/.venv/bin/pip install -q -r $d/requirements.txt
done
sudo cp deploy/arq-api.service deploy/arq-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now arq-api arq-bot
sudo systemctl restart arq-api arq-bot
sleep 4
systemctl is-active arq-api arq-bot
curl -s -m 10 http://127.0.0.1:8000/ | head -c 300; echo
EOF
echo ">> Listo. Logs: ssh ... 'journalctl -u arq-bot -u arq-api -f'"
