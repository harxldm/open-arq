"""
API de Arquitectura de Software
Modelo propio (arq-experto vía Ollama) + RAG SQLite FTS5
"""

from fastapi import FastAPI, HTTPException
from schemas import QuestionInput, AnswerOutput
from rag import resumen_indice
from agent import ask

api_description = """
## API de Arquitectura de Software

Responde preguntas de arquitectura de software con un modelo propio ajustado (arq-experto),
apoyado en un índice de búsqueda con el texto de los libros y cursos del proyecto.

### Cómo funciona
1. Recibes una pregunta
2. Se busca contexto relevante en SQLite FTS5 (RAG)
3. El modelo arq-experto genera la respuesta enriquecida con ese contexto
4. Obtienes una respuesta precisa y citada
"""

app = FastAPI(
    title="Arquitectura de Software API",
    description=api_description,
    version="1.0.0",
)


@app.get(
    "/",
    summary="Health check",
    description="Verifica que la API esté corriendo y muestra cuántos documentos tiene el índice RAG.",
    tags=["analytics"],
)
def health_check():
    try:
        return {
            "status": "ok",
            "mensaje": "API de Arquitectura de Software corriendo correctamente",
            "indice_rag": resumen_indice(),  # documentos en data/conocimiento.db por tipo
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en el índice RAG: {str(e)}")


@app.post(
    "/ask",
    response_model=AnswerOutput,
    summary="Consultar al agente de arquitectura",
    description="""
Envía una pregunta sobre arquitectura de software.
El agente buscará contexto en el índice RAG y usará el modelo arq-experto para generar la respuesta.

**Ejemplos de preguntas:**
- ¿Cuál es la diferencia entre microservicios y monolito modular?
- ¿Qué atributo de calidad protege la recuperación ante fallos?
- ¿Cómo se define un escenario de rendimiento con la metodología SEI?
- ¿Cuáles son los principios de diseño para escalabilidad?
""",
    tags=["prediction"],
)
def ask_agent(body: QuestionInput):
    try:
        r = ask(body.pregunta, [m.model_dump() for m in body.historial])
        return AnswerOutput(pregunta=body.pregunta, respuesta=r["respuesta"], fuentes=r["fuentes"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error del agente: {str(e)}")
