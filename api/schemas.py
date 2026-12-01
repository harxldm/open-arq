"""Pydantic schemas — inputs y outputs de la API."""

from pydantic import BaseModel


class Mensaje(BaseModel):
    rol: str  # "user" | "assistant"
    texto: str


class QuestionInput(BaseModel):
    pregunta: str
    historial: list[Mensaje] = []  # intercambios previos de la conversación (memoria corta)


class AnswerOutput(BaseModel):
    pregunta: str
    respuesta: str
    fuentes: list[str] = []
