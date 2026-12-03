import os
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel

from calendar_service import get_calendar_timezone

load_dotenv()


class EventDraft(BaseModel):
    """Структура данных, которую модель возвращает для мероприятия."""

    title: str | None
    date: str | None
    time: str | None
    is_all_day: bool
    question: str | None


def parse_event(user_text: str) -> EventDraft:
    """Преобразует свободный текст и уточнения в проект мероприятия."""
    if not user_text.strip():
        raise ValueError("Текст сообщения пуст")

    timezone_name = get_calendar_timezone()
    now = datetime.now(ZoneInfo(timezone_name))

    # По умолчанию оставляем модель из твоего исходного файла.
    # Чтобы выбрать другую, добавь OPENAI_MODEL=... в .env.
    model = os.getenv("OPENAI_MODEL", "gpt-5-mini")

    response = OpenAI().responses.parse(
        model=model,
        input=[
            {
                "role": "system",
                "content": (
                    "Ты извлекаешь данные мероприятия для Google Calendar из "
                    "русскоязычного сообщения и последующих уточнений.\n"
                    f"Текущее время: {now.isoformat()}\n"
                    f"Часовой пояс: {timezone_name}\n"
                    "Верни название, дату ДД.ММ.ГГГГ, время ЧЧ:ММ, "
                    "признак is_all_day и вопрос question.\n"
                    "Если человек написал «на весь день», «весь день», "
                    "«на целый день» или «целый день», установи "
                    "is_all_day=true и time=null.\n"
                    "Для события на весь день ВРЕМЯ НЕ НУЖНО; "
                    "не уточняй его.\n"
                    "Не придумывай время. Если событие не на весь день "
                    "и время отсутствует — уточни время или спроси, "
                    "нужно ли поставить событие на весь день.\n"
                    "Если отсутствует дата — уточни дату, сохранив уже "
                    "названное событие и признак is_all_day.\n"
                    "Слова «сегодня», «завтра», «в субботу» и т.д. "
                    "рассчитывай от текущего времени в часовом поясе календаря.\n"
                    "Уточнения пользователя относятся к исходному событию: "
                    "сохраняй ранее определённые название, дату и тип, "
                    "если пользователь их явно не изменил.\n"
                    "Если все необходимые поля определены, question=null. "
                    "Если не определены — задай ОДИН короткий вопрос."
                ),
            },
            {"role": "user", "content": user_text},
        ],
        text_format=EventDraft,
    )

    event = response.output_parsed
    if event is None:
        raise RuntimeError("Нейросеть не вернула данные")

    if event.title is not None:
        event.title = event.title.strip()
        if len(event.title) > 150:
            raise ValueError("Слишком длинное название")

    if event.is_all_day:
        # В Google у событий на весь день нет времени начала.
        event.time = None

    if not event.title:
        event.question = event.question or "Как назвать мероприятие?"
    elif not event.date:
        event.question = event.question or "На какую дату поставить мероприятие?"
    elif not event.is_all_day and not event.time:
        event.question = event.question or (
            "Во сколько начать мероприятие? Или поставить на весь день?"
        )
    elif event.is_all_day:
        # Не допускаем устаревшего вопроса о времени для all-day.
        event.question = None

    if event.date:
        event_date = datetime.strptime(event.date, "%d.%m.%Y").date()
        if event_date < now.date():
            event.question = "Эта дата уже прошла. Уточни дату мероприятия."

    if event.date and event.time and not event.is_all_day:
        naive_start = datetime.strptime(
            f"{event.date} {event.time}", "%d.%m.%Y %H:%M"
        )
        local_start = naive_start.replace(tzinfo=ZoneInfo(timezone_name))
        if local_start <= now:
            event.question = (
                "Получилась прошедшая дата или время. "
                "Уточни дату и время мероприятия."
            )

    return event
