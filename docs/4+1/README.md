# Arquitectura de open-arq — Modelo de vistas 4+1

Este documento describe **open-arq** con el modelo de vistas **4+1** de Philippe Kruchten (1995). Cada vista mira el mismo sistema desde la preocupación de un tipo de interesado distinto. La vista **+1** (escenarios) une a las otras cuatro: cada escenario se puede seguir a través de todas ellas.

```mermaid
flowchart TB
    logica["<b>Vista lógica</b><br/>¿Qué hace el sistema?<br/><i>Usuarios finales, analistas</i>"]
    desarrollo["<b>Vista de desarrollo</b><br/>¿Cómo está organizado el código?<br/><i>Programadores</i>"]
    escenarios(("<b>+1 Escenarios</b><br/>Casos de uso"))
    procesos["<b>Vista de procesos</b><br/>¿Qué corre a la vez y cómo se comunica?<br/><i>Integradores, rendimiento</i>"]
    fisica["<b>Vista física</b><br/>¿Dónde se ejecuta cada pieza?<br/><i>Operación, infraestructura</i>"]

    logica --- escenarios
    desarrollo --- escenarios
    procesos --- escenarios
    fisica --- escenarios

    classDef view fill:#438dd5,stroke:#2e6295,color:#fff
    classDef center fill:#08427b,stroke:#052e56,color:#fff
    class logica,desarrollo,procesos,fisica view
    class escenarios center
```

| Vista | Interesados | Preocupación | Diagramas |
|---|---|---|---|
| [+1 Escenarios](#1-vista-de-escenarios-casos-de-uso) | Todos | Qué tiene que poder hacer el sistema | Casos de uso, escenarios de calidad |
| [Lógica](#vista-lógica) | Usuario final, analista | Funcionalidad y modelo de datos | Clases, estados |
| [Procesos](#vista-de-procesos) | Integrador, responsable de rendimiento | Concurrencia, comunicación, tiempos, arranque | Secuencia, actividad, estados |
| [Desarrollo](#vista-de-desarrollo) | Programador | Módulos, dependencias, construcción | Paquetes, artefactos |
| [Física](#vista-física) | Operación | Nodos, red, despliegue | Despliegue |

La documentación equivalente en modelo C4 está en [docs/c4](../c4/README.md).

---

## +1 Vista de escenarios (casos de uso)

### Diagrama de casos de uso

```mermaid
flowchart LR
    usuario(["👤 Usuario"])
    dev(["👤 Desarrollador"])
    telegram(["Telegram<br/>(sistema externo)"])

    subgraph sistema["open-arq"]
        direction TB
        uc1(["UC1 · Hacer una pregunta"])
        uc2(["UC2 · Hacer una pregunta de seguimiento"])
        uc3(["UC3 · Votar una respuesta"])
        uc4(["UC4 · Empezar conversación nueva (/nuevo)"])
        uc5(["UC5 · Consultar la API (Swagger)"])
        uc6(["UC6 · Regenerar datos (Bronze → Silver → dataset)"])
        uc7(["UC7 · Entrenar y publicar el modelo"])
        uc8(["UC8 · Desplegar o actualizar"])
        rag(["Buscar contexto (RAG)"])
        llm(["Generar respuesta (arq-experto)"])
    end

    usuario --- uc1
    usuario --- uc2
    usuario --- uc3
    usuario --- uc4
    dev --- uc5
    dev --- uc6
    dev --- uc7
    dev --- uc8
    uc1 -. "«include»" .-> rag
    uc1 -. "«include»" .-> llm
    uc2 -. "«extend»" .-> uc1
    uc5 -. "«include»" .-> rag
    uc1 --- telegram
    uc3 --- telegram

    classDef actor fill:#08427b,stroke:#052e56,color:#fff
    classDef uc fill:#85bbf0,stroke:#5d82a8,color:#000
    classDef inc fill:#2a9d8f,stroke:#1d6e64,color:#fff
    classDef ext fill:#999999,stroke:#6b6b6b,color:#fff
    class usuario,dev actor
    class uc1,uc2,uc3,uc4,uc5,uc6,uc7,uc8 uc
    class rag,llm inc
    class telegram ext
    style sistema fill:none,stroke:#1168bd,stroke-dasharray:5 5
```

### Especificación de los escenarios principales

**UC1 · Hacer una pregunta**

| | |
|---|---|
| Actor | Usuario (autorizado en `ALLOWED_USER_IDS`) |
| Precondición | Los tres contenedores están sanos y `arq-experto` está cargado en Ollama |
| Flujo principal | 1. El usuario escribe "¿Qué es un ADR?" en Telegram. 2. El bot muestra "Pensando… ⏳". 3. La API extrae los términos (`adr`) y recupera hasta 3 documentos de `conocimiento.db`. 4. Arma el prompt con el contexto y consulta a `arq-experto`. 5. El bot muestra la respuesta con "📚 Fuentes" y los botones 👍/👎. 6. Se registra la interacción en `feedback.db` |
| Flujos alternativos | **3a.** No hay documentos relevantes: se pregunta sin contexto y el modelo responde con su conocimiento general, aclarándolo. **4a.** El modelo tarda más de 300 s: "El modelo tardó demasiado…". **4b.** La API falla: "Error al consultar el modelo: <tipo>". **1a.** Usuario no autorizado: se le indica su ID para que lo agreguen |
| Postcondición | Interacción guardada con `voto = NULL`; el historial del chat contiene este intercambio |
| Vistas que recorre | Lógica: `QuestionInput` → `Documento` → `AnswerOutput` → `Interaccion`. Procesos: bot → api → ollama. Desarrollo: `bot/`, `api/`, `ollama/`. Física: los 3 contenedores del EC2 |

**UC2 · Pregunta de seguimiento** (extiende UC1)

| | |
|---|---|
| Disparador | Tras UC1, el usuario pregunta "¿y cuándo conviene usarlo?" |
| Diferencia con UC1 | El bot envía el intercambio anterior en `historial`. `rag.py` primero busca documentos que contengan **la pregunta actual Y el tema anterior**, y luego completa con cualquiera de los dos. `agent.py` reescribe la pregunta como «Pregunta (seguimiento de "¿Qué es un ADR?"): …», porque a un modelo de 3B le cuesta resolver referencias implícitas |

**UC3 · Votar una respuesta**

| | |
|---|---|
| Flujo | El usuario toca 👍 o 👎 → Telegram envía el callback `fb:<id>:1` o `fb:<id>:-1` → `UPDATE interacciones SET voto, votado_en` → el botón cambia a "Votaste 👍". Un segundo toque responde "Ya votaste esta respuesta" |
| Propósito | Acumular datos etiquetados para un reentrenamiento futuro |

**UC4 · /nuevo:** vacía `chat_data["historial"]` para que la siguiente pregunta no se interprete como seguimiento.

**UC5 · Consultar la API:** a través de un túnel SSH, el desarrollador abre `http://localhost:8000/docs`, prueba `POST /ask` y revisa `GET /` (estado y número de documentos del índice).

**UC6 · Regenerar datos:** `docker compose --profile pipeline run --rm pipeline` ejecuta Bronze, Silver y `dataset/build.py` sobre los PDF de `FUENTES_DIR`. Luego se reconstruye la imagen `api` para reindexar.

**UC7 · Entrenar y publicar el modelo:** se suben `train.jsonl`/`eval.jsonl` a Drive, se ejecuta el notebook QLoRA en Colab (GPU T4), se exporta el GGUF y se publica como asset de un Release de GitHub.

**UC8 · Desplegar o actualizar:** `git clone` (o `git pull`) y `sudo docker compose up -d --build` en el EC2. La primera vez, `ollama` descarga el modelo del Release.

### Escenarios de atributos de calidad

| Atributo | Estímulo | Respuesta esperada | Cómo lo resuelve la arquitectura |
|---|---|---|---|
| Precisión | Pregunta sobre un concepto de los libros | Respuesta correcta con fuente y página | RAG sobre Silver + pares curados; prompt "no inventes datos que no estén en el contexto" |
| Disponibilidad | El servidor se reinicia | El servicio vuelve sin intervención | `restart: unless-stopped`, healthchecks, `OLLAMA_KEEP_ALIVE=-1` |
| Seguridad | Alguien encuentra el repositorio o el bot | No obtiene secretos ni puede usar el bot | Token en `bot/.env` (fuera de Git), `ALLOWED_USER_IDS`, API solo en `127.0.0.1`, sin puertos públicos |
| Portabilidad | La profesora clona el repositorio | El sistema corre con un solo comando | Docker Compose; el modelo se descarga solo del Release |
| Rendimiento | Pregunta en el EC2 sin GPU | Respuesta en ~1 minuto | GGUF 4 bits, `num_ctx 2048`, `num_predict 400`, contexto RAG ≤ 1.500 caracteres |
| Modificabilidad | Se cambia la limpieza del texto | No hay que volver a leer los PDF | Separación Bronze / Silver |

---

## Vista lógica

Describe **qué** hace el sistema en términos de sus abstracciones principales, sin importar en qué proceso o máquina se ejecutan.

### Subsistemas funcionales

```mermaid
flowchart LR
    subgraph datos["Preparación de datos (offline)"]
        direction TB
        ext["Extracción<br/>(Bronze)"] --> lim["Limpieza y etiquetado<br/>(Silver)"] --> ds["Construcción del dataset"]
    end
    subgraph aprendizaje["Aprendizaje (offline)"]
        ft["Fine-tuning QLoRA"] --> exp["Exportación GGUF"]
    end
    subgraph consulta["Consulta (online)"]
        direction TB
        conv["Conversación<br/>(bot)"] --> orq["Orquestación<br/>(agente)"]
        orq --> rec["Recuperación<br/>(RAG)"]
        orq --> gen["Generación<br/>(LLM)"]
        conv --> fb["Retroalimentación<br/>(votos)"]
    end

    ds --> ft
    lim --> rec
    ds --> rec
    exp --> gen
    fb -. "reentrenamiento futuro" .-> ft

    classDef blk fill:#85bbf0,stroke:#5d82a8,color:#000
    class ext,lim,ds,ft,exp,conv,orq,rec,gen,fb blk
```

### Modelo de clases (datos del dominio)

```mermaid
classDiagram
    direction LR

    class DocumentoBronze {
        +str filename
        +str type  "pdf | image"
    }
    class Pagina {
        +int page_num
        +str text
        +str table_text
    }
    class BloqueSilver {
        +int id_bloque
        +str fuente
        +str tipo_fuente
        +int pagina
        +str texto_limpio
        +str categoria
        +str idioma
        +str hash_texto
    }
    class Fragmento {
        +str fuente
        +int pagina
        +str texto  "≥ 400 caracteres"
    }
    class ParQA {
        +str pregunta
        +str respuesta
    }
    class EjemploEntrenamiento {
        +List~Mensaje~ messages  "system, user, assistant"
        +str particion  "train | eval"
    }
    class DocumentoIndice {
        +str titulo
        +str texto
        +str fuente
        +int pagina
        +str tipo  "fragmento | par"
    }
    class QuestionInput {
        +str pregunta
        +List~Mensaje~ historial
    }
    class Mensaje {
        +str rol  "user | assistant"
        +str texto
    }
    class AnswerOutput {
        +str pregunta
        +str respuesta
        +List~str~ fuentes
    }
    class Interaccion {
        +int id
        +int chat_id
        +int user_id
        +str pregunta
        +str respuesta
        +str modelo
        +datetime creado_en
        +int voto  "1 | -1 | NULL"
        +datetime votado_en
    }

    DocumentoBronze "1" *-- "1..*" Pagina
    Pagina "1" ..> "0..*" BloqueSilver : se limpia en
    BloqueSilver "1..*" --o "1" Fragmento : se agrupa en
    Fragmento "1" --> "0..3" ParQA : genera
    ParQA "1" ..> "0..1" EjemploEntrenamiento : se convierte en
    BloqueSilver "1" ..> "0..1" DocumentoIndice : se indexa como fragmento
    ParQA "1" ..> "1" DocumentoIndice : se indexa como par
    QuestionInput "1" o-- "0..*" Mensaje
    QuestionInput ..> DocumentoIndice : recupera hasta 3
    QuestionInput ..> AnswerOutput : produce
    AnswerOutput ..> Interaccion : se registra en
```

| Abstracción | Dónde existe | Cantidad |
|---|---|---|
| `DocumentoBronze` / `Pagina` | `bronze/data/*.json` | 22 documentos, 2.683 páginas |
| `BloqueSilver` | `silver/data/silver_bloques.jsonl` | 2.962 |
| `Fragmento` | Calculado por `dataset/build.py` | 1.586 (739 seleccionados) |
| `ParQA` | `dataset/data/pares/lote_*.jsonl` | 909 |
| `EjemploEntrenamiento` | `dataset/data/train.jsonl`, `eval.jsonl` | 806 + 100 |
| `DocumentoIndice` | Tabla FTS5 `docs` en `conocimiento.db` | 2.758 fragmentos + 909 pares |
| `QuestionInput` / `Mensaje` / `AnswerOutput` | `api/schemas.py` (Pydantic) | por petición |
| `Interaccion` | Tabla `interacciones` en `feedback.db` | crece con el uso |

### Ciclo de vida de una interacción

```mermaid
stateDiagram-v2
    [*] --> Recibida : el usuario escribe
    Recibida --> Rechazada : usuario no autorizado
    Recibida --> EnProceso : autorizado, "Pensando…"
    EnProceso --> Fallida : timeout o error de la API
    EnProceso --> Respondida : INSERT en interacciones (voto = NULL)
    Respondida --> Valorada : 👍 / 👎 (UPDATE voto)
    Valorada --> Valorada : nuevo toque → "Ya votaste"
    Rechazada --> [*]
    Fallida --> [*]
    Respondida --> [*]
    Valorada --> [*]
```

---

## Vista de procesos

Describe los **procesos en ejecución**, cómo se comunican, qué hacen a la vez y cuánto tardan.

### Procesos y concurrencia

| Proceso | Contenedor | Modelo de ejecución | Comunicación |
|---|---|---|---|
| `python telegram_bot.py` | `bot` | Un proceso con **bucle de eventos asyncio** (python-telegram-bot). Las llamadas a la API son asíncronas (`httpx.AsyncClient`), así que el bot sigue recibiendo mensajes mientras espera una respuesta | Sale por HTTPS hacia Telegram (long polling) y por HTTP hacia `api:8000` |
| `uvicorn main:app` | `api` | Un worker. Como `ask_agent` es una función `def` (síncrona), FastAPI la ejecuta en su **pool de hilos**, así que varias peticiones pueden estar en curso a la vez | Recibe HTTP en `:8000`, abre `conocimiento.db` en modo lectura y llama por HTTP a `ollama:11434` |
| `ollama serve` | `ollama` | Servidor con el modelo **cargado en memoria de forma permanente** (`OLLAMA_KEEP_ALIVE=-1`). En 2 vCPU la inferencia es el cuello de botella: en la práctica las peticiones se atienden de a una y las demás esperan | Recibe HTTP en `:11434` (API compatible con OpenAI) |
| `entrypoint.sh` | `ollama` | Proceso de arranque: lanza `ollama serve` en segundo plano y registra el modelo si falta | Descarga del Release por HTTPS |
| `pipeline.py` + `build.py` | `pipeline` | Proceso por lotes, secuencial, que termina al acabar | Solo archivos |

### Arranque del sistema

```mermaid
sequenceDiagram
    autonumber
    participant DC as docker compose
    participant O as ollama
    participant GH as GitHub Release
    participant A as api
    participant B as bot
    participant T as Telegram

    DC->>O: inicia el contenedor
    O->>O: ollama serve (segundo plano)
    alt arq-experto no está registrado (primera vez)
        O->>GH: curl -fL --retry 5 -C - (GGUF, 1,9 GB)
        GH-->>O: archivo
        O->>O: ollama create arq-experto -f Modelfile, borra el GGUF
    end
    O-->>DC: healthcheck OK (ollama list contiene arq-experto)
    DC->>A: inicia (depends_on: ollama healthy)
    A->>A: uvicorn carga main.py (el índice ya viene en la imagen)
    A-->>DC: healthcheck OK (GET / responde)
    DC->>B: inicia (depends_on: api healthy)
    alt hay TELEGRAM_BOT_TOKEN
        B->>T: run_polling (getUpdates)
    else no hay token
        B->>B: warning + signal.pause() (en espera, sin reiniciarse en bucle)
    end
```

### Comunicación en tiempo de ejecución (UC1)

```mermaid
sequenceDiagram
    autonumber
    participant B as bot (asyncio)
    participant A as api (hilo del pool)
    participant DB as conocimiento.db
    participant O as ollama

    B->>A: POST /ask (timeout 300 s)
    activate A
    A->>DB: consulta FTS5 (milisegundos)
    DB-->>A: ≤ 3 documentos
    A->>O: POST /v1/chat/completions (timeout 300 s)
    activate O
    Note over O: inferencia en CPU<br/>~1 min (primera vez ~2 min)
    O-->>A: respuesta
    deactivate O
    A-->>B: 200 {respuesta, fuentes}
    deactivate A
    Note over B: mientras espera, el bucle de eventos<br/>sigue atendiendo otros chats
```

### Algoritmo de recuperación (actividad dentro de `rag.buscar`)

```mermaid
flowchart TB
    inicio(["pregunta + tema (preguntas previas)"]) --> t1["_terminos(pregunta):<br/>minúsculas, sin stopwords,<br/>longitud > 2, + siglas"]
    t1 --> q1["q = términos unidos con OR"]
    inicio --> t2["q_tema = términos del tema"]
    q1 --> c{"¿hay q y q_tema?"}
    t2 --> c
    c -- "sí" --> and["Consulta 1: (q) AND (q_tema)<br/>documentos que tratan ambos"]
    c -- "no" --> or
    and --> or["Consulta 2: q OR q_tema"]
    or --> rank["ORDER BY bm25(docs, 3.0, 1.0)<br/>el título pesa 3 veces más · LIMIT 3"]
    rank --> dedup["Une resultados sin repetir rowid<br/>hasta 3 documentos"]
    dedup --> cut["Recorta el total a 1.500 caracteres"]
    cut --> fin(["lista de {texto, fuente, pagina, tipo}"])
```

### Tiempos y límites

| Parámetro | Valor | Dónde |
|---|---|---|
| Timeout bot → API | 300 s | `BACKEND_TIMEOUT` |
| Timeout API → Ollama | 300 s | `LLM_TIMEOUT` |
| Contexto del modelo | 2.048 tokens | `num_ctx` en `Modelfile` |
| Longitud máxima de la respuesta | 400 tokens | `num_predict` |
| Contexto RAG | ≤ 3 documentos, ≤ 1.500 caracteres | `rag.buscar` |
| Historial enviado | 1 intercambio, ≤ 500 caracteres por mensaje | `HIST_TURNOS`, `HIST_MAX_CHARS` |
| Mensaje de Telegram | partes de 4.000 caracteres | `TG_LIMIT` |
| Arranque inicial de `ollama` | hasta 1 h (descarga) | `start_period` del healthcheck |

---

## Vista de desarrollo

Describe la **organización del código**: módulos, dependencias entre ellos y cómo se construyen los artefactos.

### Paquetes y dependencias

```mermaid
flowchart TB
    subgraph raiz["Raíz del repositorio"]
        config["config.py<br/><i>rutas y fuentes</i>"]
        pipeline["pipeline.py<br/><i>orquestador</i>"]
    end
    subgraph bronze["bronze/"]
        ingest["ingest.py"]
    end
    subgraph silver["silver/"]
        clean["clean.py"]
    end
    subgraph utils["utils/"]
        tu["text_utils.py"]
    end
    subgraph dataset["dataset/"]
        build["build.py"]
        prep["prepare_lotes.py"]
    end
    subgraph finetune["finetune/"]
        nb["finetune_qlora_colab.ipynb"]
    end
    subgraph api["api/"]
        main["main.py"]
        schemas["schemas.py"]
        agent["agent.py"]
        rag["rag.py"]
    end
    subgraph bot["bot/"]
        tb["telegram_bot.py"]
    end
    subgraph ollama["ollama/"]
        mf["Modelfile"]
        ep["entrypoint.sh"]
    end

    pipeline --> ingest
    pipeline --> clean
    ingest --> config
    clean --> config
    clean --> tu
    prep --> build
    main --> schemas
    main --> agent
    main --> rag
    agent --> rag
    tb -. "HTTP /ask" .-> main
    agent -. "HTTP /v1" .-> mf
    clean -. "silver_bloques.jsonl" .-> build
    clean -. "silver_bloques.jsonl" .-> rag
    build -. "train/eval.jsonl" .-> nb
    nb -. "GGUF (Release)" .-> ep

    classDef mod fill:#85bbf0,stroke:#5d82a8,color:#000
    class config,pipeline,ingest,clean,tu,build,prep,nb,main,schemas,agent,rag,tb,mf,ep mod
```

Las flechas continuas son `import` de Python. Las punteadas son dependencias **por datos o por red**, no de código: por ejemplo, `bot` no importa nada de `api`, solo la llama por HTTP. Gracias a eso cada carpeta se puede construir y desplegar por separado.

### Capas

| Capa | Módulos | Regla |
|---|---|---|
| Presentación | `bot/telegram_bot.py`, `api/main.py` (Swagger) | Solo conoce el contrato HTTP de la capa inferior |
| Aplicación | `api/agent.py` | Orquesta, pero no sabe cómo se busca ni cómo se genera |
| Servicios | `api/rag.py`, `ollama/` | Recuperación y generación, intercambiables (por ejemplo, otro modelo con `LLM_MODEL`) |
| Datos | `bronze/`, `silver/`, `dataset/`, `utils/` | Procesamiento offline; producen archivos, no servicios |

### Artefactos de construcción

| Dockerfile | Imagen | Contenido | Dependencias |
|---|---|---|---|
| `api/Dockerfile` | `open-arq-api` | Python 3.12-slim + `api/` + `silver_bloques.jsonl` + `pares/`; durante la construcción ejecuta `rag.py --build` → `conocimiento.db` | fastapi, uvicorn, pydantic, langchain-openai, python-dotenv |
| `bot/Dockerfile` | `open-arq-bot` | Python 3.12-slim + `telegram_bot.py` | python-telegram-bot, httpx, python-dotenv |
| `ollama/Dockerfile` | `open-arq-ollama` | `ollama/ollama:0.12.3` + curl + `Modelfile` + `entrypoint.sh` | — |
| `Dockerfile.pipeline` | `open-arq-pipeline` | Python 3.12-slim + Tesseract (spa) | pdfplumber, Pillow, pytesseract, pandas |
| `finetune/*.ipynb` (Colab) | `arq-qwen25-3b-v1.Q4_K_M.gguf` (Release v1.0) | Qwen2.5-3B + adaptador QLoRA fusionado, cuantizado q4_k_m | unsloth, trl, datasets |

`.dockerignore` deja fuera de las imágenes los entornos virtuales, `.env`, `.git` y los datos que no hacen falta, para que sean pequeñas y no contengan secretos.

### Configuración (variables de entorno)

| Variable | Componente | Valor por defecto / en Compose |
|---|---|---|
| `MODEL_URL` | ollama | URL del GGUF en el Release v1.0 |
| `OLLAMA_KEEP_ALIVE` | ollama | `-1` (modelo siempre cargado) |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_TIMEOUT` | api | `http://ollama:11434/v1`, `arq-experto`, `300` |
| `TELEGRAM_BOT_TOKEN`, `ALLOWED_USER_IDS` | bot | En `bot/.env`, fuera de Git |
| `BACKEND_URL`, `BACKEND_TIMEOUT`, `HIST_TURNOS` | bot | `http://api:8000/ask`, `300`, `1` |
| `FUENTES_DIR` | pipeline | `~/Downloads` (carpeta con los PDF) |

### Gestión del código
- Repositorio en GitHub, rama `main`. Los datos intermedios (Bronze, Silver, pares, train/eval) están versionados para que los resultados se puedan reproducir.
- No se versionan los PDF originales, los secretos (`.env`, `*.pem`), los modelos (`*.gguf`) ni las bases generadas (`api/data/`, `bot/data/`).
- Reproducibilidad: semilla 42 en la partición y en el entrenamiento; `run_info.json` registra los hiperparámetros y las métricas.

---

## Vista física

Describe **en qué nodos se ejecuta cada pieza** y cómo se conectan por la red.

```mermaid
flowchart TB
    subgraph mac["💻 Mac del desarrollador"]
        direction TB
        git["Repositorio local"]
        pipe["Contenedor pipeline<br/>(o Python local)"]
        pdfs[("PDF originales<br/>~/Downloads")]
        pipe --> pdfs
    end

    subgraph colab["☁️ Google Colab"]
        gpu["Notebook QLoRA<br/>GPU NVIDIA T4 · 15 GB"]
        drive[("Google Drive<br/>train/eval, adaptador")]
        gpu --- drive
    end

    subgraph gh["☁️ GitHub"]
        repo[("Repositorio open-arq")]
        rel[("Release v1.0<br/>GGUF 1,93 GB")]
    end

    subgraph aws["☁️ AWS us-east-2"]
        subgraph ec2["🖥️ EC2 t3.medium · Ubuntu · 2 vCPU · 4 GB RAM · sin GPU"]
            subgraph dk["Docker Engine"]
                bot["bot"]
                api["api :8000<br/>(solo 127.0.0.1)"]
                oll["ollama :11434<br/>(red interna)"]
                v1[("bot-data")]
                v2[("ollama-data")]
            end
        end
        sg{{"Security group<br/>entrada: solo SSH 22"}}
    end

    tg["☁️ Telegram"]
    phone["📱 Usuario<br/>(app de Telegram)"]

    git -- "git push" --> repo
    gpu -- "sube el GGUF" --> rel
    repo -- "git pull" --> ec2
    oll -- "HTTPS, primera vez" --> rel
    mac -- "SSH" --> sg --> ec2
    bot -- "HTTPS saliente" --> tg
    phone <--> tg
    bot --> api --> oll
    bot --- v1
    oll --- v2

    classDef node fill:#438dd5,stroke:#2e6295,color:#fff
    classDef store fill:#2a9d8f,stroke:#1d6e64,color:#fff
    classDef ext fill:#999999,stroke:#6b6b6b,color:#fff
    class bot,api,oll,gpu,pipe,git node
    class v1,v2,repo,rel,drive,pdfs store
    class tg,phone,sg ext
```

| Nodo | Hardware / servicio | Qué ejecuta | Cuándo |
|---|---|---|---|
| Mac del desarrollador | Apple Silicon | Pipeline Medallion, edición del código, `git push`, SSH | Desarrollo |
| Google Colab | GPU T4 (15 GB VRAM) | Fine-tuning QLoRA y exportación GGUF | Una vez por versión del modelo |
| GitHub | Servicio gestionado | Código versionado y Release con el modelo | Siempre |
| EC2 t3.medium | 2 vCPU, 4 GB RAM, ~29 GB de disco, sin GPU | `bot`, `api`, `ollama` con Docker Compose | Producción, 24/7 |
| Telegram | Servicio gestionado | Mensajería entre el usuario y el bot | Siempre |

**Red:**
- La única conexión **de entrada** al EC2 es SSH, limitada por IP en el security group.
- La aplicación solo hace conexiones **de salida**: a Telegram (long polling) y a GitHub (descarga del modelo).
- `api` y `ollama` se comunican por la **red interna** de Docker Compose, usando los nombres de servicio como DNS (`http://api:8000`, `http://ollama:11434`).

**Uso de recursos en el EC2:** el modelo ocupa unos 2 GB de RAM cargado; el disco usado es de unos 11 GB de 29.

---

## Correspondencia entre vistas

| Elemento lógico | Proceso | Módulo (desarrollo) | Nodo (física) |
|---|---|---|---|
| Conversación y votos | `telegram_bot.py` (asyncio) | `bot/` | EC2 · contenedor `bot` + volumen `bot-data` |
| Orquestación | `uvicorn` (pool de hilos) | `api/main.py`, `api/agent.py` | EC2 · contenedor `api` |
| Recuperación | dentro de `uvicorn` | `api/rag.py` + `conocimiento.db` | EC2 · imagen `api` |
| Generación | `ollama serve` | `ollama/` + GGUF | EC2 · contenedor `ollama` + volumen `ollama-data` |
| Preparación de datos | `pipeline.py` (por lotes) | `bronze/`, `silver/`, `utils/`, `dataset/` | Mac (o contenedor `pipeline`) |
| Aprendizaje | kernel de Colab | `finetune/` | Google Colab (GPU T4) |
