#!/usr/bin/env bash
# Sube el GGUF + Modelfile al EC2, instala Ollama (si falta) y registra el modelo.
# Uso: ./deploy/ollama/deploy.sh <ruta_al.gguf> [host] [llave]
set -euo pipefail

GGUF="${1:?Uso: deploy.sh <ruta_al.gguf> [host] [llave]}"
HOST="${2:-${EC2_HOST:?Define EC2_HOST=ubuntu@<ip>}}"
KEY="${3:-${EC2_KEY:?Define EC2_KEY=<ruta a la llave .pem>}}"
MODEL_NAME="arq-experto"
REMOTE_DIR="models"
HERE="$(cd "$(dirname "$0")" && pwd)"
SSH=(ssh -i "$KEY" -o ConnectTimeout=10 "$HOST")

echo ">> Subiendo modelo ($(du -h "$GGUF" | cut -f1))..."
"${SSH[@]}" "mkdir -p ~/$REMOTE_DIR"
# rsync reanuda: si ya hay un archivo parcial en el EC2, solo envía lo que falta
rsync -P -e "ssh -i $KEY" "$GGUF" "$HOST:~/$REMOTE_DIR/arq-qwen25-3b-v1.Q4_K_M.gguf"
scp -i "$KEY" "$HERE/../../ollama/Modelfile" "$HOST:~/$REMOTE_DIR/Modelfile"

echo ">> Instalando Ollama (si falta) y registrando $MODEL_NAME..."
"${SSH[@]}" bash -s <<EOF
set -e
if ! command -v ollama >/dev/null; then
  curl -fsSL https://ollama.com/install.sh | sh
fi
sudo systemctl enable --now ollama
cd ~/$REMOTE_DIR
ollama create $MODEL_NAME -f Modelfile
ollama list
EOF

echo ">> Prueba:"
"${SSH[@]}" "time ollama run $MODEL_NAME '¿Qué es un ADR y para qué sirve?' --verbose 2>&1 | tail -12"
