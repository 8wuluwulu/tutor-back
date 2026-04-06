from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
from dotenv import load_dotenv
import os

load_dotenv()

app = FastAPI()

# Настройка CORS: разрешаем нашему сайту отправлять запросы на этот сервер
# В реальном проекте вместо "*" указывают домен сайта (например, "https://8wuluwulu.github.io")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- КОНФИГУРАЦИЯ TELEGRAM ---
# Сюда нужно вставить токен от BotFather и твой личный ID в Телеграме
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


# Описываем структуру данных, которую ждем от HTML-формы
class BookingRequest(BaseModel):
    name: str
    phone: str
    service: str
    time: str


@app.post("/api/book")
async def create_booking(booking: BookingRequest):
    # Формируем красивое сообщение для Телеграма
    message_text = (
        f"🟢 НОВАЯ ЗАПИСЬ К РЕПЕТИТОРУ!\n\n"
        f"👤 Ученик: {booking.name}\n"
        f"📞 Контакт: {booking.phone}\n"
        f"📚 Программа: {booking.service}\n"
        f"🕒 Желаемое время: {booking.time}"
    )

    # URL для отправки сообщения через API Телеграма
    telegram_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message_text
    }

    # Асинхронно отправляем запрос в Телеграм
    async with httpx.AsyncClient() as client:
        response = await client.post(telegram_url, json=payload)

    if response.status_code != 200:
        print(f"Ошибка Telegram: {response.text}")
        raise HTTPException(status_code=500, detail="Ошибка при отправке уведомления")

    return {"status": "success", "message": "Заявка успешно отправлена!"}