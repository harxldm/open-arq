# Servidor del modelo: Ollama + el modelo ajustado arq-experto.
# El GGUF (1,9 GB) no va en la imagen: se descarga la primera vez desde el Release de GitHub
# y queda guardado en el volumen, así que los siguientes arranques son inmediatos.
FROM ollama/ollama:0.12.3

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY Modelfile entrypoint.sh /app/
RUN chmod +x /app/entrypoint.sh

ENV OLLAMA_KEEP_ALIVE=-1
ENTRYPOINT ["/app/entrypoint.sh"]
