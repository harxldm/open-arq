# API FastAPI + RAG. El índice de búsqueda (SQLite FTS5) se construye al crear la imagen
# a partir de los bloques Silver y los pares del dataset.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/api

COPY api/requirements.txt .
RUN pip install -r requirements.txt

COPY silver/data/silver_bloques.jsonl /app/silver/data/
COPY dataset/data/pares /app/dataset/data/pares
COPY api/ .
RUN python rag.py --build

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/')"
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
