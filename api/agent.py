"""
Agente — Arquitectura de Software.

Flujo por pregunta:
  1. rag.buscar()  recupera fragmentos relevantes de data/conocimiento.db (SQLite FTS5, BM25).
  2. Se arma el prompt: sistema + historial corto + contexto + pregunta.
  3. Se llama al modelo propio `arq-experto` servido por Ollama (API compatible con OpenAI).

El modelo y su URL se configuran por entorno (LLM_BASE_URL, LLM_MODEL, LLM_TIMEOUT).
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from rag import buscar

load_dotenv()

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "arq-experto")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama")  # Ollama lo ignora, pero el cliente lo exige
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "300"))

# Mismo prompt de sistema con el que se entrenó arq-experto, más la instrucción de usar el contexto
SYSTEM_PROMPT = (
    "Eres un experto en arquitectura de software. Respondes en español, de forma clara, "
    "precisa y estructurada, explicando conceptos, trade-offs y ejemplos."
    " Usa el contexto proporcionado cuando sea relevante y no inventes datos que no estén en él;"
    " si el contexto no alcanza, responde con tu conocimiento general y dilo."
)

HIST_MAX_CHARS = 500  # recorte por mensaje previo: el contexto del modelo es de 2048 tokens


def _llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=LLM_MODEL,
        openai_api_key=LLM_API_KEY,
        openai_api_base=LLM_BASE_URL,
        temperature=0.3,
        timeout=LLM_TIMEOUT,
    )


def _historial_msgs(historial: list[dict]) -> list:
    msgs = []
    for m in historial:
        texto = m["texto"][:HIST_MAX_CHARS]
        msgs.append(HumanMessage(content=texto) if m["rol"] == "user" else AIMessage(content=texto))
    return msgs


def ask(question: str, historial: list[dict] | None = None) -> dict:
    """Devuelve {"respuesta": str, "fuentes": list[str]}.
    historial: [{"rol": "user"|"assistant", "texto": str}, ...] de la conversación previa."""
    historial = historial or []

    # La búsqueda usa también la pregunta anterior, para entender seguimientos
    # como "¿y puede ser un estilo?" (que solos no dicen de qué se habla).
    previas = " ".join(m["texto"] for m in historial if m["rol"] == "user")
    docs = buscar(question, tema=previas)
    if docs:
        contexto = "\n\n".join(f"[{i}] {d['texto']}" for i, d in enumerate(docs, 1))
        user = f"Contexto:\n{contexto}\n\n"
    else:
        user = ""
    # Hacemos explícito el seguimiento: a un modelo 3B le cuesta resolver referencias implícitas.
    user += f"Pregunta (seguimiento de «{previas}»): {question}" if previas else f"Pregunta: {question}"

    msgs = [SystemMessage(content=SYSTEM_PROMPT), *_historial_msgs(historial), HumanMessage(content=user)]
    resp = _llm().invoke(msgs)
    fuentes = list(dict.fromkeys(
        f"{d['fuente']} (p. {d['pagina']})" if d.get("pagina") else d["fuente"] for d in docs
    ))
    return {"respuesta": resp.content, "fuentes": fuentes}
