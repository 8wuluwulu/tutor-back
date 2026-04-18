import html
import re
import time
from collections import defaultdict
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, validator
import httpx
from dotenv import load_dotenv
import os

load_dotenv()

# ---------------------------------------------------------------------------
# App initialization
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Tutor Booking API",
    docs_url=None,   # отключаем Swagger UI в продакшне
    redoc_url=None,   # отключаем ReDoc в продакшне
)

# ---------------------------------------------------------------------------
# CORS — строгая настройка доступа
# ---------------------------------------------------------------------------
ALLOWED_ORIGINS = [
    "https://8wuluwulu.github.io",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

# ---------------------------------------------------------------------------
# Telegram configuration
# ---------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# ---------------------------------------------------------------------------
# Rate Limiting — не более 3 запросов в минуту с одного IP
# ---------------------------------------------------------------------------
RATE_LIMIT_MAX_REQUESTS = 3
RATE_LIMIT_WINDOW_SECONDS = 60

# Хранилище: {ip: [timestamp, timestamp, ...]}
_rate_limit_store: dict[str, list[float]] = defaultdict(list)


def _is_rate_limited(client_ip: str) -> bool:
    """Проверяет, не превышен ли лимит запросов для данного IP."""
    now = time.time()
    window_start = now - RATE_LIMIT_WINDOW_SECONDS

    # Убираем устаревшие записи
    _rate_limit_store[client_ip] = [
        ts for ts in _rate_limit_store[client_ip] if ts > window_start
    ]

    if len(_rate_limit_store[client_ip]) >= RATE_LIMIT_MAX_REQUESTS:
        return True

    _rate_limit_store[client_ip].append(now)
    return False


# ---------------------------------------------------------------------------
# Pydantic-модель с валидацией
# ---------------------------------------------------------------------------
class BookingRequest(BaseModel):
    name: str
    phone: str
    service: str
    time: str

    # Опциональное honeypot-поле (скрытое поле в форме)
    honeypot: Optional[str] = None

    # --- Валидаторы ---

    @validator("name")
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2 or len(v) > 50:
            raise ValueError("Имя должно содержать от 2 до 50 символов")
        if not re.match(r"^[A-Za-zА-Яа-яЁёІіЇїЄєҐґÀ-ÿ\s]+$", v):
            raise ValueError("Имя не должно содержать цифры или специальные символы")
        return v

    @validator("phone")
    def validate_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if len(digits) < 11:
            raise ValueError(
                "Номер телефона должен содержать не менее 11 цифр"
            )
        return v.strip()


# ---------------------------------------------------------------------------
# Кастомный обработчик ошибок валидации (422)
# ---------------------------------------------------------------------------
from fastapi.exceptions import RequestValidationError


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
):
    """Возвращает понятные сообщения об ошибках валидации."""
    errors = []
    for error in exc.errors():
        # Берём кастомное сообщение из validator-а, если есть
        msg = error.get("msg", "Ошибка валидации")
        # Pydantic оборачивает ValueError-сообщения в 'Value error, ...'
        if msg.startswith("Value error, "):
            msg = msg.removeprefix("Value error, ")
        field = error["loc"][-1] if error.get("loc") else "unknown"
        errors.append({"field": field, "message": msg})

    return JSONResponse(
        status_code=422,
        content={"detail": errors},
    )


# ---------------------------------------------------------------------------
# Эндпоинт бронирования
# ---------------------------------------------------------------------------
@app.post("/api/book")
async def create_booking(booking: BookingRequest, request: Request):
    # 1. Rate limiting
    client_ip = request.client.host if request.client else "unknown"
    if _is_rate_limited(client_ip):
        raise HTTPException(
            status_code=429,
            detail="Слишком много запросов. Попробуйте позже.",
        )

    # 2. Honeypot — если заполнено, бот. Тихо возвращаем 200.
    if booking.honeypot:
        return {"status": "success", "message": "Заявка успешно отправлена!"}

    # 3. Санитизация данных через html.escape
    safe_name = html.escape(booking.name)
    safe_phone = html.escape(booking.phone)
    safe_service = html.escape(booking.service)
    safe_time = html.escape(booking.time)

    # 4. Формируем сообщение для Телеграма
    message_text = (
        f"🟢 НОВАЯ ЗАПИСЬ К РЕПЕТИТОРУ!\n\n"
        f"👤 Ученик: {safe_name}\n"
        f"📞 Контакт: {safe_phone}\n"
        f"📚 Программа: {safe_service}\n"
        f"🕒 Желаемое время: {safe_time}"
    )

    telegram_url = (
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    )
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message_text}

    # 5. Отправляем в Телеграм
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(telegram_url, json=payload)

    if response.status_code != 200:
        print(f"Ошибка Telegram: {response.text}")
        raise HTTPException(
            status_code=500, detail="Ошибка при отправке уведомления"
        )

    return {"status": "success", "message": "Заявка успешно отправлена!"}