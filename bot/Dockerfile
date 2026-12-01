# Bot de Telegram (long polling): no necesita puertos abiertos.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt
COPY telegram_bot.py .

CMD ["python", "telegram_bot.py"]
