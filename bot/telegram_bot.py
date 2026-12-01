"""
Bot de Telegram para el experto en arquitectura de software.

Flujo:  Telegram  ->  este bot (long polling)  ->  API FastAPI /ask  ->  modelo
Cada respuesta lleva botones 👍/👎; las votaciones se guardan en SQLite
(bot/data/feedback.db) para el reentrenamiento periódico.

Long polling: el bot sale a buscar los mensajes a Telegram, así que el EC2
no necesita puertos de entrada abiertos ni HTTPS.
"""

import logging
import os
import signal
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv(Path(__file__).parent / ".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000/ask")
BACKEND_TIMEOUT = float(os.getenv("BACKEND_TIMEOUT", "300"))  # CPU lento: margen amplio
MODEL_TAG = os.getenv("MODEL_TAG", "arq-experto")
# IDs de Telegram autorizados, separados por coma. Vacío = cualquiera (no recomendado).
ALLOWED = {int(x) for x in os.getenv("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x}

DB_PATH = Path(__file__).parent / "data" / "feedback.db"
TG_LIMIT = 4000  # Telegram corta en 4096 caracteres
HIST_TURNOS = int(os.getenv("HIST_TURNOS", "1"))  # intercambios previos que se envían como memoria

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("arq-bot")


# ---------- feedback (SQLite) ----------

def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS interacciones (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               chat_id INTEGER, user_id INTEGER,
               pregunta TEXT, respuesta TEXT, modelo TEXT,
               creado_en TEXT, voto INTEGER, votado_en TEXT)"""
    )
    return conn


def guardar_interaccion(chat_id, user_id, pregunta, respuesta) -> int:
    with _db() as conn:
        cur = conn.execute(
            "INSERT INTO interacciones (chat_id, user_id, pregunta, respuesta, modelo, creado_en)"
            " VALUES (?,?,?,?,?,?)",
            (chat_id, user_id, pregunta, respuesta, MODEL_TAG,
             datetime.now(timezone.utc).isoformat()),
        )
        return cur.lastrowid


def guardar_voto(interaccion_id: int, voto: int) -> None:
    with _db() as conn:
        conn.execute(
            "UPDATE interacciones SET voto=?, votado_en=? WHERE id=?",
            (voto, datetime.now(timezone.utc).isoformat(), interaccion_id),
        )


# ---------- handlers ----------

def _autorizado(update: Update) -> bool:
    return not ALLOWED or (update.effective_user and update.effective_user.id in ALLOWED)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _autorizado(update):
        await update.message.reply_text(
            f"No estás autorizado. Tu ID de Telegram es {uid}; pídele al administrador que lo agregue."
        )
        return
    await update.message.reply_text(
        "Hola 👋 Soy un asistente experto en arquitectura de software.\n"
        "Escríbeme tu pregunta (p. ej. «¿Qué es un ADR?»). "
        "Tras cada respuesta puedes votar 👍/👎 para ayudarme a mejorar.\n"
        "Recuerdo tu pregunta anterior; usa /nuevo para cambiar de tema.\n\n"
        f"Tu ID de Telegram: {uid}"
    )


async def nuevo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.chat_data["historial"] = []
    await update.message.reply_text("Listo, empezamos una conversación nueva 🧹")


async def mi_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Tu ID de Telegram: {update.effective_user.id}")


async def pregunta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _autorizado(update):
        await update.message.reply_text("No estás autorizado. Usa /id y envíaselo al administrador.")
        return

    texto = update.message.text.strip()
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    aviso = await update.message.reply_text("Pensando… ⏳ (en este servidor tarda ~1 minuto)")

    try:
        async with httpx.AsyncClient(timeout=BACKEND_TIMEOUT) as client:
            historial = context.chat_data.get("historial", [])
            r = await client.post(BACKEND_URL, json={"pregunta": texto, "historial": historial})
            r.raise_for_status()
            data = r.json()
            respuesta = data["respuesta"].strip() or "(respuesta vacía)"
            # memoria corta: los últimos HIST_TURNOS intercambios (sin las fuentes)
            historial = historial + [
                {"rol": "user", "texto": texto},
                {"rol": "assistant", "texto": respuesta},
            ]
            context.chat_data["historial"] = historial[-2 * HIST_TURNOS:] if HIST_TURNOS > 0 else []
            if data.get("fuentes"):
                respuesta += "\n\n📚 Fuentes: " + "; ".join(data["fuentes"])
    except httpx.TimeoutException:
        await aviso.edit_text("El modelo tardó demasiado en responder. Intenta con una pregunta más corta.")
        return
    except Exception as e:  # backend caído, 500, etc.
        log.exception("Error llamando al backend")
        await aviso.edit_text(f"Error al consultar el modelo: {type(e).__name__}")
        return

    iid = guardar_interaccion(update.effective_chat.id, update.effective_user.id, texto, respuesta)
    teclado = InlineKeyboardMarkup([[
        InlineKeyboardButton("👍", callback_data=f"fb:{iid}:1"),
        InlineKeyboardButton("👎", callback_data=f"fb:{iid}:-1"),
    ]])

    partes = [respuesta[i:i + TG_LIMIT] for i in range(0, len(respuesta), TG_LIMIT)]
    await aviso.edit_text(partes[0], reply_markup=teclado if len(partes) == 1 else None)
    for i, parte in enumerate(partes[1:], start=1):
        await update.message.reply_text(parte, reply_markup=teclado if i == len(partes) - 1 else None)


async def voto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    _, iid, valor = q.data.split(":")
    guardar_voto(int(iid), int(valor))
    await q.answer("¡Gracias por tu voto!")
    await q.edit_message_reply_markup(
        InlineKeyboardMarkup([[InlineKeyboardButton(
            "Votaste 👍" if valor == "1" else "Votaste 👎", callback_data="fb:noop")]])
    )


async def noop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer("Ya votaste esta respuesta")


def main():
    if not TOKEN:
        # Sin token (p. ej. quien clona el repo sin bot propio) el resto del sistema sigue funcionando.
        # Se queda en espera (en vez de salir) para que Docker no lo reinicie en bucle.
        log.warning("Falta TELEGRAM_BOT_TOKEN (copia bot/.env.example a bot/.env). Bot desactivado.")
        signal.pause()
        return
    app =Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("id", mi_id))
    app.add_handler(CommandHandler("nuevo", nuevo))
    app.add_handler(CallbackQueryHandler(noop, pattern=r"^fb:noop$"))
    app.add_handler(CallbackQueryHandler(voto, pattern=r"^fb:\d+:-?1$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, pregunta))
    log.info("Bot iniciado. Backend: %s | Autorizados: %s", BACKEND_URL, ALLOWED or "todos")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
