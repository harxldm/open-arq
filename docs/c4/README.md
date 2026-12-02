# Arquitectura de open-arq — Modelo C4

Este documento describe la arquitectura de **open-arq** con el [modelo C4](https://c4model.com), que la presenta en cuatro niveles de zoom:

| Nivel | Pregunta que responde | Sección |
|---|---|---|
| 1. Contexto | ¿Quién usa el sistema y con qué sistemas externos se relaciona? | [Contexto](#nivel-1--diagrama-de-contexto) |
| 2. Contenedores | ¿Qué piezas ejecutables y almacenes de datos lo forman? | [Contenedores](#nivel-2--diagrama-de-contenedores) |
| 3. Componentes | ¿Qué módulos hay dentro de cada contenedor? | [Componentes](#nivel-3--diagramas-de-componentes) |
| 4. Código | ¿Cómo colaboran las funciones en el caso de uso principal? | [Código](#nivel-4--código-flujo-de-una-pregunta) |

La misma arquitectura descrita con el modelo de vistas 4+1 está en [docs/4+1](../4+1/README.md).

Además se incluyen un [diagrama de despliegue](#diagrama-de-despliegue-aws-ec2) y las [decisiones de arquitectura](#decisiones-de-arquitectura) más importantes.

Los diagramas están escritos en Mermaid, así que GitHub los muestra directamente. La misma arquitectura está modelada también en [Structurizr DSL](workspace.dsl), para generar los diagramas con herramientas C4 (por ejemplo, `docker run -it --rm -p 8080:8080 -v $PWD/docs/c4:/usr/local/structurizr structurizr/lite`).

**Convención de colores:**
- **Persona**: azul oscuro.
- **Sistema propio, contenedor o componente**: azul.
- **Almacén de datos**: verde azulado.
- **Sistema externo**: gris.

---

## Nivel 1 — Diagrama de contexto

open-arq es un **asistente experto en arquitectura de software**. Una persona le hace preguntas por Telegram y recibe respuestas en español, con las fuentes citadas. El modelo de lenguaje y la base de conocimiento son propios: el sistema **no usa ninguna API externa de IA**.

```mermaid
flowchart TB
    usuario["👤 <b>Usuario</b><br/><i>[Persona]</i><br/>Estudiante o profesional que<br/>pregunta sobre arquitectura de software"]
    admin["👤 <b>Desarrollador</b><br/><i>[Persona]</i><br/>Prepara los datos, entrena<br/>el modelo y despliega el sistema"]

    sistema["<b>open-arq</b><br/><i>[Sistema de software]</i><br/>Responde preguntas de arquitectura con un modelo<br/>propio ajustado (QLoRA) y búsqueda en una<br/>base de conocimiento (RAG)"]

    telegram["<b>Telegram</b><br/><i>[Sistema externo]</i><br/>Plataforma de mensajería"]
    github["<b>GitHub</b><br/><i>[Sistema externo]</i><br/>Código fuente y Release v1.0<br/>con el modelo GGUF"]
    colab["<b>Google Colab</b><br/><i>[Sistema externo]</i><br/>GPU T4 para el fine-tuning"]
    fuentes["<b>Fuentes documentales</b><br/><i>[Sistema externo]</i><br/>22 archivos: 13 PDF y 9 imágenes<br/>(libros y material del curso)"]

    usuario -- "Pregunta y vota 👍/👎" --> telegram
    telegram -- "Entrega mensajes<br/>(long polling)" --> sistema
    sistema -- "Envía respuestas<br/>[HTTPS]" --> telegram
    sistema -- "Descarga el modelo<br/>la primera vez [HTTPS]" --> github
    admin -- "Ejecuta el pipeline<br/>y despliega" --> sistema
    admin -- "Entrena el modelo" --> colab
    colab -- "Publica el GGUF<br/>(Release v1.0)" --> github
    sistema -- "Extrae texto<br/>(Bronze)" --> fuentes

    classDef person fill:#08427b,stroke:#052e56,color:#fff
    classDef system fill:#1168bd,stroke:#0b4884,color:#fff
    classDef external fill:#999999,stroke:#6b6b6b,color:#fff
    class usuario,admin person
    class sistema system
    class telegram,github,colab,fuentes external
```

| Elemento | Responsabilidad |
|---|---|
| Usuario | Hace preguntas en lenguaje natural y califica las respuestas |
| Desarrollador | Regenera los datos, entrena el modelo, publica el Release y despliega |
| Telegram | Interfaz de chat. El bot consulta los mensajes nuevos, así que el servidor no necesita puertos de entrada abiertos |
| GitHub | Guarda el código versionado y el modelo de 1,93 GB como asset de un Release, porque el repositorio no admite archivos de más de 100 MB |
| Google Colab | Entorno con GPU donde se ejecutó el fine-tuning QLoRA; no participa en producción |
| Fuentes documentales | Material de libre distribución: material del curso, CPSA-F, DDD Reference, ATAM (SEI), AWS Well-Architected y guías de Microsoft |

---

## Nivel 2 — Diagrama de contenedores

El sistema se ejecuta con **Docker Compose**. Hay tres contenedores permanentes y uno opcional para procesar datos en lote.

```mermaid
flowchart TB
    usuario["👤 <b>Usuario</b><br/><i>[Persona]</i>"]
    telegram["<b>Telegram</b><br/><i>[Sistema externo]</i>"]
    github["<b>GitHub Releases</b><br/><i>[Sistema externo]</i>"]
    fuentes["<b>Fuentes PDF / PNG</b><br/><i>[Sistema externo]</i>"]

    subgraph openarq["open-arq  [Docker Compose]"]
        direction TB
        bot["<b>bot</b><br/><i>[Contenedor: Python 3.12,<br/>python-telegram-bot]</i><br/>Recibe preguntas, mantiene memoria<br/>corta y guarda los votos 👍/👎"]
        api["<b>api</b><br/><i>[Contenedor: Python 3.12, FastAPI, uvicorn]</i><br/>Busca contexto (RAG), arma el prompt<br/>y consulta al modelo. Expone POST /ask"]
        ollama["<b>ollama</b><br/><i>[Contenedor: Ollama 0.12.3]</i><br/>Sirve el modelo propio <b>arq-experto</b><br/>(Qwen2.5-3B + QLoRA, GGUF q4_k_m)"]
        pipeline["<b>pipeline</b><br/><i>[Contenedor opcional: Python 3.12,<br/>pdfplumber, Tesseract]</i><br/>Medallion Bronze → Silver<br/>y armado del dataset"]

        conocimiento[("<b>conocimiento.db</b><br/><i>[SQLite FTS5, dentro de la imagen api]</i><br/>Índice BM25: 2.758 fragmentos<br/>+ 909 pares pregunta/respuesta")]
        feedback[("<b>feedback.db</b><br/><i>[SQLite, volumen bot-data]</i><br/>Preguntas, respuestas y votos")]
        modelos[("<b>ollama-data</b><br/><i>[Volumen Docker]</i><br/>Modelo arq-experto registrado")]
        archivos[("<b>Datos versionados</b><br/><i>[Archivos JSON / JSONL en el repo]</i><br/>bronze/data · silver/data · dataset/data")]
    end

    usuario -- "Escribe preguntas" --> telegram
    bot -- "Consulta mensajes y responde<br/>[HTTPS, long polling]" --> telegram
    bot -- "POST /ask {pregunta, historial}<br/>[HTTP/JSON]" --> api
    bot -- "Lee y escribe<br/>[SQL]" --> feedback
    api -- "Busca con MATCH + bm25<br/>[SQL]" --> conocimiento
    api -- "POST /v1/chat/completions<br/>[HTTP, API compatible con OpenAI]" --> ollama
    ollama -- "Lee y escribe" --> modelos
    ollama -- "Descarga el GGUF (1,9 GB)<br/>solo la primera vez [HTTPS]" --> github
    pipeline -- "Lee" --> fuentes
    pipeline -- "Escribe" --> archivos
    archivos -. "Se copia al construir la imagen<br/>(rag.py --build)" .-> conocimiento

    classDef person fill:#08427b,stroke:#052e56,color:#fff
    classDef container fill:#438dd5,stroke:#2e6295,color:#fff
    classDef optional fill:#85bbf0,stroke:#5d82a8,color:#000
    classDef store fill:#2a9d8f,stroke:#1d6e64,color:#fff
    classDef external fill:#999999,stroke:#6b6b6b,color:#fff
    class usuario person
    class bot,api,ollama container
    class pipeline optional
    class conocimiento,feedback,modelos,archivos store
    class telegram,github,fuentes external
    style openarq fill:none,stroke:#1168bd,stroke-dasharray:5 5
```

| Contenedor | Tecnología | Responsabilidad | Puerto |
|---|---|---|---|
| `bot` | Python, python-telegram-bot, httpx | Interfaz con el usuario. Guarda el último intercambio como memoria y registra cada interacción con su voto. Si no hay token, queda en espera sin afectar al resto | ninguno (solo conexiones de salida) |
| `api` | FastAPI, Pydantic, LangChain (`ChatOpenAI`) | Orquesta RAG + LLM. Valida la entrada, recupera el contexto, arma el prompt y devuelve la respuesta con sus fuentes | `127.0.0.1:8000` |
| `ollama` | Ollama 0.12.3 | Ejecuta la inferencia del modelo en CPU. La primera vez descarga el GGUF del Release, lo registra con el `Modelfile` y luego lo borra | interno `11434` |
| `pipeline` | pdfplumber, Tesseract OCR, pandas | Procesamiento en lote (perfil `pipeline`): Bronze → Silver → dataset. No se ejecuta en producción | — |

| Almacén | Dónde vive | ¿Se puede regenerar? |
|---|---|---|
| `conocimiento.db` | Dentro de la imagen `api` (`/app/api/data/`), creado durante el `docker build` | Sí, desde Silver y los pares del dataset |
| `feedback.db` | Volumen `bot-data` (`/app/data/` en el contenedor) | **No**: son datos de uso reales, por eso están en un volumen |
| `ollama-data` | Volumen Docker | Sí, se vuelve a descargar del Release |
| Datos versionados | Repositorio Git | Sí, con el contenedor `pipeline` y los PDF originales |

**Orden de arranque:** `ollama` (sano cuando el modelo está registrado) → `api` (sana cuando responde `GET /`) → `bot`. Lo controlan los `healthcheck` y `depends_on: condition: service_healthy`.

---

## Nivel 3 — Diagramas de componentes

### 3.1 Contenedor `api`

```mermaid
flowchart TB
    bot["<b>bot</b><br/><i>[Contenedor]</i>"]
    ollama["<b>ollama</b><br/><i>[Contenedor]</i>"]
    conocimiento[("<b>conocimiento.db</b><br/><i>[SQLite FTS5]</i>")]

    subgraph api["api  [Contenedor: FastAPI]"]
        direction TB
        main["<b>main.py</b><br/><i>[Componente: FastAPI app]</i><br/>Rutas GET / (salud) y POST /ask.<br/>Convierte errores en HTTP 500"]
        schemas["<b>schemas.py</b><br/><i>[Componente: Pydantic]</i><br/>QuestionInput, Mensaje, AnswerOutput.<br/>Valida la entrada (HTTP 422)"]
        agent["<b>agent.py</b><br/><i>[Componente: LangChain ChatOpenAI]</i><br/>Arma el prompt: sistema + historial<br/>+ contexto + pregunta. Llama al LLM"]
        rag["<b>rag.py</b><br/><i>[Componente: sqlite3]</i><br/>Extrae términos (stopwords, siglas),<br/>arma la consulta FTS5 y ordena por BM25"]
    end

    bot -- "POST /ask [HTTP/JSON]" --> main
    main -- "Valida con" --> schemas
    main -- "ask(pregunta, historial)" --> agent
    main -- "resumen_indice() (salud)" --> rag
    agent -- "buscar(pregunta, tema)" --> rag
    rag -- "SELECT … MATCH … bm25(docs, 3.0, 1.0)" --> conocimiento
    agent -- "invoke(mensajes)<br/>[HTTP, API compatible con OpenAI]" --> ollama

    classDef container fill:#438dd5,stroke:#2e6295,color:#fff
    classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
    classDef store fill:#2a9d8f,stroke:#1d6e64,color:#fff
    class bot,ollama container
    class main,schemas,agent,rag component
    class conocimiento store
    style api fill:none,stroke:#438dd5,stroke-dasharray:5 5
```

| Componente | Detalle clave |
|---|---|
| `main.py` | Punto de entrada HTTP; documentación automática en `/docs` (Swagger) |
| `schemas.py` | Contrato de la API. `historial` es opcional (lista de `{rol, texto}`) |
| `agent.py` | Usa el **mismo prompt de sistema del entrenamiento**, más la instrucción de usar el contexto. Recorta cada mensaje previo a 500 caracteres, porque el contexto del modelo es de 2.048 tokens. `temperature=0.3` |
| `rag.py` | Tokenizador `unicode61 remove_diacritics 2` (ignora tildes). Devuelve hasta 3 documentos y 1.500 caracteres. En las preguntas de seguimiento, primero busca documentos que traten la pregunta actual **y** el tema anterior |

### 3.2 Contenedor `bot`

```mermaid
flowchart TB
    telegram["<b>Telegram</b><br/><i>[Sistema externo]</i>"]
    api["<b>api</b><br/><i>[Contenedor]</i>"]
    feedback[("<b>feedback.db</b><br/><i>[SQLite]</i>")]

    subgraph bot["bot  [Contenedor: python-telegram-bot]"]
        direction TB
        app["<b>Application</b><br/><i>[Componente: run_polling]</i><br/>Consulta mensajes y los envía<br/>al handler que corresponda"]
        comandos["<b>Comandos</b><br/><i>[Componente]</i><br/>/start · /id · /nuevo<br/>(bienvenida, ID, borrar memoria)"]
        pregunta["<b>pregunta()</b><br/><i>[Componente: handler de texto]</i><br/>Autoriza, llama a la API, agrega fuentes,<br/>divide en partes de 4.000 caracteres<br/>y pone los botones 👍/👎"]
        voto["<b>voto() / noop()</b><br/><i>[Componente: callbacks]</i><br/>Registra el voto y bloquea<br/>que se vote dos veces"]
        memoria["<b>chat_data['historial']</b><br/><i>[Componente: memoria en RAM]</i><br/>Último intercambio por chat"]
        repo["<b>guardar_interaccion / guardar_voto</b><br/><i>[Componente: sqlite3]</i><br/>Tabla interacciones"]
    end

    telegram -- "Updates [HTTPS]" --> app
    app --> comandos
    app --> pregunta
    app --> voto
    pregunta -- "Lee y actualiza" --> memoria
    comandos -- "/nuevo la vacía" --> memoria
    pregunta -- "POST /ask [HTTP/JSON]" --> api
    pregunta --> repo
    voto --> repo
    repo -- "INSERT / UPDATE [SQL]" --> feedback

    classDef container fill:#438dd5,stroke:#2e6295,color:#fff
    classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
    classDef store fill:#2a9d8f,stroke:#1d6e64,color:#fff
    classDef external fill:#999999,stroke:#6b6b6b,color:#fff
    class api container
    class app,comandos,pregunta,voto,memoria,repo component
    class feedback store
    class telegram external
    style bot fill:none,stroke:#438dd5,stroke-dasharray:5 5
```

**Tabla `interacciones`:** `id`, `chat_id`, `user_id`, `pregunta`, `respuesta`, `modelo`, `creado_en`, `voto` (1 = 👍, −1 = 👎, NULL = sin voto) y `votado_en`. La lista de usuarios autorizados (`ALLOWED_USER_IDS`) y el token se leen de `bot/.env`, que no se sube al repositorio.

### 3.3 Contenedor `pipeline` (datos y entrenamiento)

```mermaid
flowchart TB
    fuentes["<b>Fuentes</b><br/><i>[13 PDF + 9 PNG]</i>"]

    subgraph pipeline["pipeline  [Contenedor opcional]"]
        direction TB
        orq["<b>pipeline.py + config.py</b><br/><i>[Orquestador]</i>"]
        bronze["<b>bronze/ingest.py</b><br/><i>[Componente]</i><br/>pdfplumber (texto y tablas)<br/>+ OCR Tesseract (spa)"]
        silver["<b>silver/clean.py</b><br/><i>[Componente]</i><br/>Limpia, divide en bloques,<br/>deduplica, filtra ruido, etiqueta"]
        utils["<b>utils/text_utils.py</b><br/><i>[Componente]</i><br/>clean_text · noise_reason ·<br/>categorize_block · detect_language"]
        prep["<b>dataset/prepare_lotes.py</b><br/><i>[Componente]</i><br/>Elige 739 de 1.586 fragmentos"]
        build["<b>dataset/build.py</b><br/><i>[Componente]</i><br/>Valida, deduplica y separa<br/>train/eval por fragmento (semilla 42)"]
    end

    b[("<b>bronze/data/*.json</b><br/>22 archivos, texto crudo")]
    s[("<b>silver_bloques.jsonl</b><br/>2.962 bloques")]
    p[("<b>dataset/data/pares/</b><br/>909 pares")]
    tt[("<b>train.jsonl / eval.jsonl</b><br/>806 / 100")]
    colab["<b>Google Colab</b><br/><i>[Sistema externo]</i><br/>finetune_qlora_colab.ipynb"]
    rag["<b>api/rag.py --build</b><br/><i>[Componente de api]</i>"]

    fuentes --> bronze
    orq --> bronze
    orq --> silver
    bronze --> b --> silver
    silver -- "usa" --> utils
    silver --> s
    s --> prep --> p
    p --> build --> tt
    tt -- "Fine-tuning QLoRA" --> colab
    s --> rag
    p --> rag

    classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
    classDef store fill:#2a9d8f,stroke:#1d6e64,color:#fff
    classDef external fill:#999999,stroke:#6b6b6b,color:#fff
    class orq,bronze,silver,utils,prep,build,rag component
    class b,s,p,tt store
    class fuentes,colab external
    style pipeline fill:none,stroke:#438dd5,stroke-dasharray:5 5
```

| Capa | Entrada → Salida | Qué hace |
|---|---|---|
| **Bronze** | PDF/PNG → `bronze/data/*.json` | Extracción **sin transformar**, con los errores incluidos (por ejemplo `LLooss`). Usa caché por fecha de modificación |
| **Silver** | Bronze → `silver_bloques.jsonl` | Repara el texto, quita el código y las URLs, divide en bloques, deduplica por hash, descarta el ruido (índices, avisos legales, enlaces…) y etiqueta la categoría y el idioma |
| **Dataset** | Silver → pares → `train`/`eval` | Selección "núcleo + selección", de 0 a 3 pares por fragmento y partición **por fragmento**, para que la evaluación no use textos vistos en el entrenamiento |
| **Fine-tuning** | `train`/`eval` → GGUF | QLoRA (4 bits, r=16, alpha=16, 3 épocas, pérdida solo sobre la respuesta). eval_loss 2,527 → 2,001; perplejidad 12,52 → 7,40 |

Silver tiene **dos consumidores**: el dataset, que sirve para entrenar la *forma* de responder, y el índice RAG, que aporta el *contenido* en cada pregunta.

---

## Nivel 4 — Código: flujo de una pregunta

Este es el caso de uso principal: el usuario pregunta *"¿Qué es un ADR?"* en Telegram.

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuario
    participant T as Telegram
    participant B as bot<br/>telegram_bot.py
    participant M as api<br/>main.py
    participant A as agent.py
    participant R as rag.py
    participant DB as conocimiento.db
    participant O as ollama<br/>arq-experto
    participant F as feedback.db

    U->>T: "¿Qué es un ADR?"
    B->>T: getUpdates (long polling)
    T-->>B: mensaje
    B->>B: pregunta(): _autorizado(), "Pensando… ⏳"
    B->>M: POST /ask {pregunta, historial}
    M->>M: valida con QuestionInput (si falla → 422)
    M->>A: ask(pregunta, historial)
    A->>R: buscar(pregunta, tema=preguntas previas)
    R->>R: _terminos(): quita stopwords, conserva siglas → "adr"
    R->>DB: SELECT … WHERE docs MATCH ? ORDER BY bm25(docs, 3.0, 1.0) LIMIT 3
    DB-->>R: hasta 3 documentos
    R-->>A: [{texto, fuente, pagina, tipo}] (≤ 1.500 caracteres)
    A->>A: arma el prompt: sistema + historial + "Contexto: [1]…[3]" + pregunta
    A->>O: POST /v1/chat/completions (temperature 0.3)
    O->>O: plantilla ChatML (Modelfile) + inferencia en CPU (~1 min)
    O-->>A: texto generado
    A-->>M: {respuesta, fuentes}
    M-->>B: AnswerOutput (JSON)
    B->>B: agrega "📚 Fuentes", actualiza el historial
    B->>F: INSERT INTO interacciones
    B->>T: edita el mensaje con la respuesta + botones 👍/👎
    T-->>U: respuesta
    U->>T: toca 👍
    T-->>B: callback "fb:<id>:1"
    B->>F: UPDATE interacciones SET voto = 1
```

| Paso | Archivo:función | Nota |
|---|---|---|
| Recepción | `bot/telegram_bot.py:pregunta` | Timeout de 300 s, porque la inferencia corre en CPU |
| Validación | `api/schemas.py:QuestionInput` | FastAPI devuelve 422 automáticamente |
| Orquestación | `api/agent.py:ask` | Hace explícito el seguimiento («Pregunta (seguimiento de …)»), porque a un modelo de 3B le cuestan las referencias implícitas |
| Recuperación | `api/rag.py:buscar` | Consultas parametrizadas (`?`); el título (la pregunta curada) pesa 3 veces más |
| Generación | `ollama/Modelfile` | `num_ctx 2048`, `num_predict 400`, `repeat_penalty 1.05` |
| Feedback | `bot/telegram_bot.py:guardar_interaccion`, `guardar_voto` | Base para un reentrenamiento futuro |

---

## Diagrama de despliegue (AWS EC2)

```mermaid
flowchart TB
    subgraph aws["AWS · us-east-2"]
        subgraph ec2["EC2 t3.medium · Ubuntu · 2 vCPU · 4 GB RAM · sin GPU"]
            subgraph docker["Docker Engine + Compose  ·  ~/open-arq"]
                bot["bot"]
                api["api<br/>127.0.0.1:8000"]
                ollama["ollama<br/>:11434 (red interna)"]
                v1[("volumen<br/>bot-data")]
                v2[("volumen<br/>ollama-data")]
            end
        end
        sg["Security group<br/>entrada: solo SSH (22)"]
    end
    telegram["Telegram API"]
    github["GitHub<br/>(repo + Release v1.0)"]
    dev["Desarrollador<br/>(SSH + git pull)"]

    bot --> api --> ollama
    bot --- v1
    ollama --- v2
    bot -- "salida HTTPS" --> telegram
    ollama -- "salida HTTPS<br/>(primera vez)" --> github
    dev -- "SSH" --> sg --> ec2

    classDef container fill:#438dd5,stroke:#2e6295,color:#fff
    classDef store fill:#2a9d8f,stroke:#1d6e64,color:#fff
    classDef external fill:#999999,stroke:#6b6b6b,color:#fff
    class bot,api,ollama container
    class v1,v2 store
    class telegram,github,dev,sg external
```

- **Sin puertos públicos para la aplicación:** el bot usa long polling, que solo hace conexiones de salida, y la API escucha en `127.0.0.1`. La única regla de entrada es SSH.
- **Actualización:** `git pull && sudo docker compose up -d --build`.
- **Persistencia:** solo los volúmenes sobreviven a una reconstrucción. `feedback.db` está en `bot-data`; el modelo, en `ollama-data`.
- **Reinicio automático:** `restart: unless-stopped` en los tres servicios.
- Los pasos de instalación están en [deploy/README.md](../../deploy/README.md).

---

## Decisiones de arquitectura

| # | Decisión | Alternativas descartadas | Motivo |
|---|---|---|---|
| 1 | **Fine-tuning + RAG** combinados | Solo RAG; solo fine-tuning | El fine-tuning enseña la *forma* (vocabulario y estructura de un arquitecto) y el RAG aporta el *contenido* exacto y citable |
| 2 | **Modelo propio de 3B** (Qwen2.5-3B-Instruct) | APIs comerciales; modelos de 7B o más | Requisito de no depender de APIs externas. 3B cabe en un EC2 sin GPU y Qwen tiene buen español y licencia Apache 2.0 |
| 3 | **QLoRA** en Colab (T4) | Fine-tuning completo | Entrena cerca del 1 % de los parámetros en una GPU gratuita |
| 4 | **GGUF q4_k_m + Ollama** | Servir con transformers en GPU | Corre en CPU con 1,93 GB y expone una API compatible con OpenAI |
| 5 | **SQLite FTS5 (BM25)** para el RAG | Base vectorial (FAISS, pgvector) con embeddings | Sin servidor ni modelo de embeddings adicional. Las preguntas usan términos técnicos y siglas, donde BM25 rinde bien. Es un solo archivo que viaja en la imagen |
| 6 | **Medallion Bronze → Silver** | Limpiar al extraer | Bronze guarda una copia fiel: se puede cambiar la limpieza sin volver a leer los PDF. Silver es la fuente única para el dataset y el RAG |
| 7 | **Partición train/eval por fragmento** | Partición aleatoria por par | Evita que la evaluación use textos vistos en el entrenamiento |
| 8 | **Docker Compose** con healthchecks | Servicios systemd sueltos | El mismo despliegue en cualquier máquina, con orden de arranque controlado y reinicio automático |
| 9 | **Modelo en GitHub Releases** | Guardarlo en el repositorio | GitHub limita los archivos del repositorio a 100 MB. El contenedor lo descarga solo la primera vez |
| 10 | **Long polling** en el bot | Webhook | No requiere dominio, HTTPS ni puertos de entrada abiertos |

### Límites conocidos
- Un modelo de 3B puede equivocarse en detalles. El RAG reduce esos errores, pero no los elimina.
- La inferencia en CPU tarda entre 30 y 60 segundos por respuesta.
- Los votos se guardan, pero el reentrenamiento a partir de ellos aún no está automatizado.
- Un token de Telegram admite un solo bot conectado a la vez.
