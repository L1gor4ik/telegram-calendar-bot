
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from google.oauth2 import service_account
from googleapiclient.discovery import build


# Находим папку нашего проекта
BASE_DIR = Path(__file__).resolve().parent

# Загружаем настройки из .env
load_dotenv(BASE_DIR / ".env")

# Получаем ID календаря
CALENDAR_ID = os.getenv("GOOGLE_CALENDAR_ID", "").strip()

# Путь к ключу сервисного аккаунта
KEY_FILE = BASE_DIR / "service_account.json"

# Разрешение на чтение и изменение мероприятий
SCOPES = [
    "https://www.googleapis.com/auth/calendar.events"
]


def main():
    if not CALENDAR_ID:
        raise RuntimeError("Не указан GOOGLE_CALENDAR_ID в .env")

    if not KEY_FILE.exists():
        raise FileNotFoundError("Не найден service_account.json")

    # Авторизация через сервисный аккаунт
    credentials = service_account.Credentials.from_service_account_file(
        str(KEY_FILE),
        scopes=SCOPES
    )

    # Подключаем Google Calendar API
    service = build(
        "calendar",
        "v3",
        credentials=credentials
    )

    # Получаем текущее время
    now = datetime.now(timezone.utc).isoformat()

    # Запрашиваем ближайшие мероприятия
    result = service.events().list(
        calendarId=CALENDAR_ID,
        timeMin=now,
        maxResults=5,
        singleEvents=True,
        orderBy="startTime"
    ).execute()

    events = result.get("items", [])

    print("Подключение к Google Calendar успешно!")

    if not events:
        print("Предстоящих мероприятий нет.")
        return

    print("\nБлижайшие мероприятия:")

    for event in events:
        title = event.get("summary", "Без названия")
        start = event["start"].get(
            "dateTime",
            event["start"].get("date")
        )

        print(f"{title} — {start}")


if __name__ == "__main__":
    main()
