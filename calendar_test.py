
from datetime import datetime, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


# Название нужного календаря
TARGET_CALENDAR_NAME = "братва сс"

# Разрешения Google

SCOPES = [
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events.readonly",
    "https://www.googleapis.com/auth/calendar.events.owned",
]



def get_credentials():
    creds = None

    # Проверяем наличие сохранённого токена
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file(
            "token.json", SCOPES
        )

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                "credentials.json", SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open("token.json", "w", encoding="utf-8") as token:
            token.write(creds.to_json())

    return creds


def find_target_calendar(service):
    calendars = service.calendarList().list().execute()

    for calendar in calendars.get("items", []):
        name = calendar.get("summary", "")

        if name.strip().casefold() == TARGET_CALENDAR_NAME.casefold():
            return calendar

    return None


def get_upcoming_events(service, calendar_id):
    now = datetime.now(timezone.utc).isoformat()

    events_result = service.events().list(
        calendarId=calendar_id,
        timeMin=now,
        maxResults=5,
        singleEvents=True,
        orderBy="startTime"
    ).execute()

    return events_result.get("items", [])


def main():
    creds = get_credentials()

    service = build(
        "calendar",
        "v3",
        credentials=creds
    )

    # Ищем нужный календарь
    calendar = find_target_calendar(service)

    if not calendar:
        print("Календарь не найден!")
        return

    calendar_id = calendar["id"]

    print(f"Найден календарь: {calendar['summary']}")
    print("Получаем ближайшие мероприятия...\n")

    # Получаем мероприятия
    events = get_upcoming_events(service, calendar_id)

    if not events:
        print("Предстоящих мероприятий нет.")
        return

    for number, event in enumerate(events, start=1):
        name = event.get("summary", "Без названия")
        start = event["start"]

        if "dateTime" in start:
            event_time = datetime.fromisoformat(
                start["dateTime"].replace("Z", "+00:00")
            )
            formatted_time = event_time.strftime(
                "%d.%m.%Y %H:%M %z"
            )
        else:
            event_date = datetime.strptime(
                start["date"], "%Y-%m-%d"
            )
            formatted_time = event_date.strftime("%d.%m.%Y")

        print(f"{number}. {name}")
        print(f"   Дата: {formatted_time}\n")


if __name__ == "__main__":
    import os
    main()
