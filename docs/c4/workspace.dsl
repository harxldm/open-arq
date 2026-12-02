/*
 * open-arq — Modelo C4 en Structurizr DSL
 *
 * Ver los diagramas en local:
 *   docker run -it --rm -p 8080:8080 -v "$PWD/docs/c4:/usr/local/structurizr" structurizr/lite
 *   y abrir http://localhost:8080
 */
workspace "open-arq" "Asistente experto en arquitectura de software: modelo propio (QLoRA) + RAG + bot de Telegram" {

    !identifiers hierarchical

    model {
        usuario = person "Usuario" "Estudiante o profesional que pregunta sobre arquitectura de software."
        desarrollador = person "Desarrollador" "Prepara los datos, entrena el modelo y despliega el sistema."

        telegram = softwareSystem "Telegram" "Plataforma de mensajería." "Externo"
        github = softwareSystem "GitHub" "Código fuente y Release v1.0 con el modelo GGUF (1,93 GB)." "Externo"
        colab = softwareSystem "Google Colab" "GPU T4 donde se ejecuta el fine-tuning QLoRA." "Externo"
        fuentes = softwareSystem "Fuentes documentales" "13 PDF y 9 imágenes de libre distribución (libros y material del curso)." "Externo"

        openarq = softwareSystem "open-arq" "Responde preguntas de arquitectura de software con un modelo propio ajustado y búsqueda en una base de conocimiento (RAG)." {

            bot = container "bot" "Recibe preguntas, mantiene memoria corta y guarda los votos." "Python 3.12, python-telegram-bot, httpx" {
                application = component "Application" "Consulta los mensajes nuevos y los envía al handler que corresponda." "run_polling"
                comandos = component "Comandos" "/start, /id y /nuevo (bienvenida, ID de Telegram, borrar memoria)." "CommandHandler"
                pregunta = component "pregunta()" "Autoriza, llama a la API, agrega las fuentes, divide la respuesta y pone los botones 👍/👎." "MessageHandler"
                voto = component "voto() / noop()" "Registra el voto y evita votar dos veces." "CallbackQueryHandler"
                memoria = component "Historial" "Último intercambio de cada chat." "chat_data en memoria"
                repositorio = component "Repositorio de feedback" "guardar_interaccion y guardar_voto sobre la tabla interacciones." "sqlite3"
            }

            api = container "api" "Busca contexto, arma el prompt y consulta al modelo. Expone POST /ask." "Python 3.12, FastAPI, uvicorn" {
                main = component "main.py" "Rutas GET / (salud) y POST /ask; errores como HTTP 500." "FastAPI"
                schemas = component "schemas.py" "QuestionInput, Mensaje y AnswerOutput; validación (HTTP 422)." "Pydantic"
                agent = component "agent.py" "Prompt de sistema + historial + contexto + pregunta; llamada al modelo." "LangChain ChatOpenAI"
                rag = component "rag.py" "Extrae términos (stopwords, siglas), consulta FTS5 y ordena por BM25." "sqlite3"
            }

            ollama = container "ollama" "Sirve el modelo propio arq-experto (Qwen2.5-3B + QLoRA, GGUF q4_k_m) en CPU." "Ollama 0.12.3"

            pipeline = container "pipeline" "Procesamiento en lote: Medallion Bronze -> Silver y armado del dataset (perfil opcional)." "Python 3.12, pdfplumber, Tesseract, pandas" {
                bronze = component "bronze/ingest.py" "Extracción cruda: texto y tablas de los PDF, OCR de las imágenes." "pdfplumber, Tesseract"
                silver = component "silver/clean.py" "Limpieza, bloques, deduplicación, filtro de ruido, categoría e idioma." "pandas"
                utils = component "utils/text_utils.py" "Funciones de limpieza y clasificación de texto." "Python"
                prepare = component "dataset/prepare_lotes.py" "Selecciona 739 de 1.586 fragmentos." "Python"
                build = component "dataset/build.py" "Valida, deduplica y separa train/eval por fragmento (semilla 42)." "Python"
            }

            conocimiento = container "conocimiento.db" "Índice BM25 con 2.758 fragmentos y 909 pares pregunta/respuesta. Se crea dentro de la imagen api." "SQLite FTS5" "Base de datos"
            feedback = container "feedback.db" "Tabla interacciones: pregunta, respuesta, voto. Volumen bot-data." "SQLite" "Base de datos"
            modelos = container "ollama-data" "Modelo arq-experto registrado en Ollama." "Volumen Docker" "Base de datos"
            datos = container "Datos versionados" "bronze/data (22 JSON), silver_bloques.jsonl (2.962 bloques), pares (909), train/eval (806/100)." "Archivos JSON/JSONL" "Base de datos"
        }

        # Contexto
        usuario -> telegram "Pregunta y vota 👍/👎"
        desarrollador -> openarq "Ejecuta el pipeline y despliega"
        desarrollador -> colab "Entrena el modelo"
        colab -> github "Publica el GGUF (Release v1.0)"

        # Contenedores
        openarq.bot -> telegram "Consulta mensajes y responde" "HTTPS, long polling"
        openarq.bot -> openarq.api "POST /ask {pregunta, historial}" "HTTP/JSON"
        openarq.bot -> openarq.feedback "Lee y escribe" "SQL"
        openarq.api -> openarq.conocimiento "Busca con MATCH + bm25" "SQL"
        openarq.api -> openarq.ollama "Genera la respuesta" "HTTP, API compatible con OpenAI"
        openarq.ollama -> openarq.modelos "Lee y escribe"
        openarq.ollama -> github "Descarga el GGUF la primera vez" "HTTPS"
        openarq.pipeline -> fuentes "Lee"
        openarq.pipeline -> openarq.datos "Escribe"
        openarq.datos -> openarq.conocimiento "Se indexa al construir la imagen (rag.py --build)"

        # Componentes: api
        openarq.bot.pregunta -> openarq.api.main "POST /ask" "HTTP/JSON"
        openarq.api.main -> openarq.api.schemas "Valida con"
        openarq.api.main -> openarq.api.agent "ask(pregunta, historial)"
        openarq.api.main -> openarq.api.rag "resumen_indice() (salud)"
        openarq.api.agent -> openarq.api.rag "buscar(pregunta, tema)"
        openarq.api.rag -> openarq.conocimiento "SELECT … MATCH … bm25(docs, 3.0, 1.0)" "SQL"
        openarq.api.agent -> openarq.ollama "invoke(mensajes)" "HTTP"

        # Componentes: bot
        telegram -> openarq.bot.application "Updates" "HTTPS"
        openarq.bot.application -> openarq.bot.comandos "Envía comandos"
        openarq.bot.application -> openarq.bot.pregunta "Envía texto"
        openarq.bot.application -> openarq.bot.voto "Envía callbacks"
        openarq.bot.pregunta -> openarq.bot.memoria "Lee y actualiza"
        openarq.bot.comandos -> openarq.bot.memoria "/nuevo la vacía"
        openarq.bot.pregunta -> openarq.bot.repositorio "Guarda la interacción"
        openarq.bot.voto -> openarq.bot.repositorio "Guarda el voto"
        openarq.bot.repositorio -> openarq.feedback "INSERT / UPDATE" "SQL"

        # Componentes: pipeline
        openarq.pipeline.bronze -> fuentes "Extrae texto"
        openarq.pipeline.bronze -> openarq.pipeline.silver "bronze/data/*.json"
        openarq.pipeline.silver -> openarq.pipeline.utils "Usa"
        openarq.pipeline.silver -> openarq.pipeline.prepare "silver_bloques.jsonl"
        openarq.pipeline.prepare -> openarq.pipeline.build "Pares pregunta/respuesta"
        openarq.pipeline.build -> openarq.datos "train.jsonl / eval.jsonl"

        # Despliegue
        produccion = deploymentEnvironment "Producción" {
            deploymentNode "AWS" "" "us-east-2" {
                deploymentNode "EC2" "Solo SSH de entrada; la aplicación no expone puertos públicos." "t3.medium, Ubuntu, 2 vCPU, 4 GB RAM" {
                    deploymentNode "Docker Compose" "" "Docker Engine, ~/open-arq" {
                        containerInstance openarq.bot
                        containerInstance openarq.api
                        containerInstance openarq.ollama
                        containerInstance openarq.feedback
                        containerInstance openarq.modelos
                        containerInstance openarq.conocimiento
                    }
                }
            }
        }
    }

    views {
        systemContext openarq "Contexto" {
            include *
            autolayout tb
        }

        container openarq "Contenedores" {
            include *
            autolayout tb
        }

        component openarq.api "Componentes-api" {
            include *
            autolayout tb
        }

        component openarq.bot "Componentes-bot" {
            include *
            autolayout tb
        }

        component openarq.pipeline "Componentes-pipeline" {
            include *
            autolayout lr
        }

        deployment openarq produccion "Despliegue" {
            include *
            autolayout tb
        }

        styles {
            element "Person" {
                shape Person
                background #08427b
                color #ffffff
            }
            element "Software System" {
                background #1168bd
                color #ffffff
            }
            element "Container" {
                background #438dd5
                color #ffffff
            }
            element "Component" {
                background #85bbf0
                color #000000
            }
            element "Externo" {
                background #999999
                color #ffffff
            }
            element "Base de datos" {
                shape Cylinder
                background #2a9d8f
                color #ffffff
            }
        }
    }
}
