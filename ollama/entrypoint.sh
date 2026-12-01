#!/bin/sh
# 1. Arranca Ollama.  2. Si el modelo arq-experto no está registrado, descarga el GGUF
# y lo registra con el Modelfile (plantilla ChatML + prompt de sistema + parámetros).
set -e
MODELO=arq-experto
DIR=/root/.ollama/descarga
GGUF="$DIR/arq-qwen25-3b-v1.Q4_K_M.gguf"

ollama serve &
PID=$!
until ollama list >/dev/null 2>&1; do sleep 1; done

if ! ollama list | grep -q "^$MODELO"; then
  mkdir -p "$DIR"
  if [ ! -f "$GGUF" ]; then
    echo ">> Descargando el modelo desde $MODEL_URL (1,9 GB, solo la primera vez)..."
    curl -fL --retry 5 -C - -o "$GGUF.part" "$MODEL_URL"
    mv "$GGUF.part" "$GGUF"
  fi
  echo ">> Registrando $MODELO en Ollama..."
  cp /app/Modelfile "$DIR/Modelfile"
  (cd "$DIR" && ollama create "$MODELO" -f Modelfile)
  rm -f "$GGUF"   # Ollama ya lo copió a su almacén interno
fi
echo ">> Modelo $MODELO listo."
wait $PID
