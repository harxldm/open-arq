# open-arq — Asistente experto en arquitectura de software

Un modelo de lenguaje **propio y pequeño** (3B parámetros) especializado en arquitectura de software. Se consulta desde **Telegram** y responde en español apoyándose en una base de conocimiento construida a partir de libros y material del curso.

Todo corre en infraestructura propia: no se usa ninguna API externa de IA.

```
 PDF + imágenes ─► Bronze ─► Silver ─┬─► Dataset (906 pares) ─► Fine-tuning QLoRA ─► modelo arq-experto (GGUF)
                                     └─► Índice RAG (SQLite FTS5)                              │
                                                     │                                         │
             Telegram ◄──► bot ◄──► API FastAPI ─────┴──── busca contexto + pregunta al ───► Ollama
                         (👍/👎)
```

- **Fine-tuning** le enseña al modelo la *forma*: vocabulario, estructura y estilo de un arquitecto.
- **RAG** le da el *contenido*: los fragmentos exactos de los libros para cada pregunta.

📐 **Documentación de arquitectura:**
- [Modelo C4](docs/c4/README.md): contexto, contenedores, componentes, el flujo de una pregunta, el despliegue y las decisiones de arquitectura.
- [Vistas 4+1](docs/4+1/README.md): escenarios (casos de uso), vista lógica, de procesos, de desarrollo y física.

---

## Inicio rápido con Docker

Requisitos: Docker Desktop, unos 6 GB libres en disco y 4 GB de RAM.

```bash
git clone https://github.com/harxldm/open-arq.git
cd open-arq
cp bot/.env.example bot/.env   # opcional: pon tu token de Telegram para activar el bot
docker compose up -d --build
docker compose logs -f ollama  # la primera vez descarga el modelo (1,9 GB)
```

Cuando aparezca `Modelo arq-experto listo`, abre **http://localhost:8000/docs** y prueba `POST /ask`:

```json
{ "pregunta": "¿Qué es un ADR y para qué sirve?", "historial": [] }
```

| Servicio | Qué hace | Puerto |
|---|---|---|
| `ollama` | Sirve el modelo `arq-experto`. Lo descarga del [Release v1.0](https://github.com/harxldm/open-arq/releases/tag/v1.0) y lo registra la primera vez | interno |
| `api` | FastAPI: busca contexto (RAG) y consulta al modelo | `localhost:8000` |
| `bot` | Bot de Telegram con memoria corta y votos 👍/👎 (se desactiva solo si no hay token) | ninguno (long polling) |
| `pipeline` | *Opcional* (`--profile pipeline`): regenera Bronze, Silver y el dataset desde los PDF | — |

En CPU cada respuesta tarda entre 30 y 60 segundos; la primera es más lenta porque carga el modelo en memoria.

> Un token de Telegram solo admite **un** bot conectado a la vez. Si el bot ya corre en otro servidor, levanta solo el modelo y la API: `docker compose up -d ollama api`.

---

## Estructura del repositorio

| Carpeta | Etapa | Contenido |
|---|---|---|
| `bronze/` | 1. Extracción | `ingest.py`: texto de los PDF (pdfplumber) y OCR de las imágenes (Tesseract). `data/`: un JSON por documento |
| `silver/` | 2. Limpieza | `clean.py`: normaliza, repara negritas duplicadas, filtra ruido, deduplica y etiqueta idioma y categoría. `data/silver_bloques.jsonl`: 2.962 bloques |
| `utils/` | | Funciones de limpieza de texto que usa Silver |
| `pipeline.py`, `config.py` | | Orquestan Bronze → Silver |
| `dataset/` | 3. Dataset | `prepare_lotes.py` elige los fragmentos, `data/pares/` guarda los pares pregunta/respuesta y `build.py` arma `train.jsonl` (806) y `eval.jsonl` (100) |
| `finetune/` | 4. Entrenamiento | Notebook de Colab: QLoRA sobre Qwen2.5-3B-Instruct con Unsloth y exportación a GGUF |
| `ollama/` | 5. Servicio del modelo | `Modelfile` (plantilla ChatML, prompt y parámetros) e imagen Docker |
| `api/` | 6. RAG + API | `rag.py` (búsqueda BM25 con SQLite FTS5), `agent.py` (arma el prompt y llama al modelo) y `main.py` (FastAPI) |
| `bot/` | 7. Interfaz | `telegram_bot.py`: memoria de 1 intercambio, `/nuevo`, votos guardados en SQLite |
| `deploy/` | Producción | Cómo está desplegado en AWS EC2 (el mismo Docker Compose) |
| `docs/c4/` | Documentación | Arquitectura en modelo C4: diagramas Mermaid y modelo Structurizr DSL |
| `docs/4+1/` | Documentación | Arquitectura en modelo de vistas 4+1 (Kruchten) |

---

## Cómo se construyó

### 1. Datos: pipeline Medallion
22 archivos (13 PDF y 9 imágenes) y 2.683 páginas de fuentes de libre distribución: material del curso, CPSA-F, DDD Reference, ATAM (SEI), AWS Well-Architected y las guías de Microsoft sobre microservicios y aplicaciones web.

- **Bronze** extrae el texto tal cual, con errores incluidos (por ejemplo `LLooss ccoonncceeppttooss`).
- **Silver** lo deja limpio (`Los conceptos`), sin duplicados y etiquetado.

Los PDF originales no se incluyen en el repositorio. Para regenerar todo, apunta `FUENTES_DIR` a la carpeta donde estén.

### 2. Dataset
- De 1.586 fragmentos se seleccionaron 739 con el criterio "núcleo + selección".
- Se escribieron entre 0 y 3 pares pregunta/respuesta en español por fragmento: 906 pares tras deduplicar.
- La partición train/eval se hace **por fragmento** (semilla 42), para que la evaluación no use textos vistos en el entrenamiento.

### 3. Fine-tuning
QLoRA (4 bits) con r=16 y alpha=16; la pérdida se calcula solo sobre la respuesta; GPU T4 en Colab.

| Métrica (eval) | Antes | Después |
|---|---|---|
| eval_loss | 2,527 | 2,001 |
| Perplejidad | 12,52 | 7,40 |

El modelo se exportó a GGUF `q4_k_m` (1,93 GB) para correr en CPU.

### 4. RAG
- El índice tiene 3.667 documentos: fragmentos de Silver y pares del dataset.
- Usa ranking BM25 e ignora las tildes.
- Para preguntas de seguimiento, primero busca documentos que traten la pregunta actual **y** el tema anterior.

### 5. Límites conocidos
- Un modelo de 3B puede equivocarse en detalles. El RAG reduce, pero no elimina, esos errores.
- Los votos 👍/👎 se guardan para un reentrenamiento futuro, que aún no está automatizado.

---

## Ejecución sin Docker

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt                 # pipeline (requiere tesseract)
python pipeline.py && python dataset/build.py   # Bronze → Silver → dataset
pip install -r api/requirements.txt
python api/rag.py --build                       # índice RAG
cd api && uvicorn main:app --port 8000          # requiere Ollama con arq-experto
```
