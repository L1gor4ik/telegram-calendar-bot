"""Google Calendar integration via a service account.

Requires GOOGLE_CALENDAR_ID in .env and service_account.json next to this file.
Existing Telegram handlers use the same public functions as before.
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from google.oauth2 import service_account
from googleapiclient.discovery import build

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Оставляем имя для совместимости с существующими модулями.
TARGET_CALENDAR_NAME = "братва сс"
SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
KEY_FILE = BASE_DIR / "service_account.json"


def get_calendar_id() -> str:
    calendar_id = os.getenv("GOOGLE_CALENDAR_ID", "").strip()
    if not calendar_id:
        raise RuntimeError("В .env отсутствует GOOGLE_CALENDAR_ID")
    return calendar_id


def get_calendar_service():
    """Подключается к Calendar API без OAuth token.json и браузера."""
    if not KEY_FILE.is_file():
        raise FileNotFoundError(f"Не найден ключ сервисного аккаунта: {KEY_FILE}")

    creds = service_account.Credentials.from_service_account_file(
        str(KEY_FILE), scopes=SCOPES
    )
    return build("calendar", "v3", credentials=creds)


def get_owned_calendar(service) -> dict:
    """Совместимость со старым кодом: возвращает календарь, доступный для записи.

    Название функции историческое. Владельцем быть не нужно: роли writer
    достаточно. Используем events.list, поскольку она разрешена scope
    calendar.events и возвращает timeZone и accessRole календаря.
    """
    calendar_id = get_calendar_id()
    metadata = service.events().list(
        calendarId=calendar_id, maxResults=1
    ).execute()

    role = metadata.get("accessRole")
    if role is not None and role not in {"writer", "owner"}:
        raise PermissionError(
            f"У сервисного аккаунта нет прав изменения мероприятий: {role}"
        )

    tz_name = metadata.get("timeZone")
    if not tz_name:
        raise RuntimeError("Google Calendar не вернул часовой пояс календаря")

    return {
        "id": calendar_id,
        "timeZone": tz_name,
        "accessRole": role,
        "summary": metadata.get("summary", TARGET_CALENDAR_NAME),
    }


def get_calendar_timezone() -> str:
    """Для ai_parser.py: получаем часовой пояс из настоящего календаря."""
    service = get_calendar_service()
    return get_owned_calendar(service)["timeZone"]


def _format_start(start: dict, zone: ZoneInfo) -> str:
    if "dateTime" in start:
        event_time = datetime.fromisoformat(
            start["dateTime"].replace("Z", "+00:00")
        ).astimezone(zone)
        return event_time.strftime("%d.%m.%Y в %H:%M")

    event_date = datetime.strptime(start["date"], "%Y-%m-%d")
    return event_date.strftime("%d.%m.%Y") + " (весь день)"


def get_next_event():
    service = get_calendar_service()
    calendar_id = get_calendar_id()
    now = datetime.now(timezone.utc).isoformat()

    response = service.events().list(
        calendarId=calendar_id,
        timeMin=now,
        maxResults=1,
        singleEvents=True,
        orderBy="startTime",
        showDeleted=False,
    ).execute()
    events = response.get("items", [])
    if not events:
        return None

    zone = ZoneInfo(response.get("timeZone") or get_calendar_timezone())
    event = events[0]
    return {
        "title": event.get("summary", "Без названия"),
        "time": _format_start(event["start"], zone),
        "location": event.get("location"),
    }


def get_week_events():
    service = get_calendar_service()
    now = datetime.now(timezone.utc)
    week_later = now + timedelta(days=7)

    response = service.events().list(
        calendarId=get_calendar_id(),
        timeMin=now.isoformat(),
        timeMax=week_later.isoformat(),
        maxResults=50,
        singleEvents=True,
        orderBy="startTime",
        showDeleted=False,
    ).execute()
    zone = ZoneInfo(response.get("timeZone") or get_calendar_timezone())

    events = []
    for event in response.get("items", []):
        events.append({
            "title": event.get("summary", "Без названия"),
            "time": _format_start(event["start"], zone),
            "location": event.get("location"),
        })
    return events


def create_event(
    title: str,
    date: str,
    time: str | None = None,
    is_all_day: bool = False,
) -> dict:
    """Создаёт часовое событие или событие на целый день."""
    title = title.strip()
    if not title or len(title) > 150:
        raise ValueError("Название должно содержать от 1 до 150 символов")

    event_date = datetime.strptime(date, "%d.%m.%Y").date()
    service = get_calendar_service()
    calendar = get_owned_calendar(service)
    body = {"summary": title}

    if is_all_day:
        body["start"] = {"date": event_date.isoformat()}
        body["end"] = {
            "date": (event_date + timedelta(days=1)).isoformat()
        }
    else:
        if not time:
            raise ValueError("Не указано время мероприятия")
        naive_start = datetime.strptime(
            f"{date} {time}", "%d.%m.%Y %H:%M"
        )
        zone = ZoneInfo(calendar["timeZone"])
        start = naive_start.replace(tzinfo=zone)
        # Не допускаем несуществующего времени при переходе на летнее.
        roundtrip = start.astimezone(timezone.utc).astimezone(zone)
        if roundtrip.replace(tzinfo=None) != naive_start:
            raise ValueError("Такого времени нет из-за перевода часов")
        end = start + timedelta(hours=1)
        body["start"] = {
            "dateTime": start.isoformat(),
            "timeZone": calendar["timeZone"],
        }
        body["end"] = {
            "dateTime": end.isoformat(),
            "timeZone": calendar["timeZone"],
        }

    return service.events().insert(
        calendarId=calendar["id"], body=body
    ).execute()


def get_deletable_events():
    service = get_calendar_service()
    calendar = get_owned_calendar(service)
    now = datetime.now(timezone.utc).isoformat()

    response = service.events().list(
        calendarId=calendar["id"],
        timeMin=now,
        maxResults=10,
        singleEvents=True,
        orderBy="startTime",
        showDeleted=False,
    ).execute()
    zone = ZoneInfo(calendar["timeZone"])

    events = []
    for event in response.get("items", []):
        formatted = _format_start(event["start"], zone)
        events.append({
            "id": event["id"],
            "title": event.get("summary", "Без названия"),
            "date": formatted,
            "recurring": bool(event.get("recurringEventId")),
        })
    return events


def delete_calendar_event(event_id: str):
    service = get_calendar_service()
    calendar = get_owned_calendar(service)
    calendar_id = calendar["id"]

    event = service.events().get(
        calendarId=calendar_id,
        eventId=event_id,
    ).execute()

    if event.get("recurringEventId"):
        # Отменяем только конкретный экземпляр повторяющегося события.
        event["status"] = "cancelled"
        service.events().update(
            calendarId=calendar_id,
            eventId=event_id,
            body=event,
        ).execute()
    else:
        service.events().delete(
            calendarId=calendar_id,
            eventId=event_id,
        ).execute()

    return event.get("summary", "Без названия")
