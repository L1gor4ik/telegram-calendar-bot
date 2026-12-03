"""Создаёт и затем удаляет ОДНО тестовое событие по явному подтверждению."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from calendar_service import (
    create_event,
    delete_calendar_event,
    get_calendar_timezone,
)


def main():
    timezone_name = get_calendar_timezone()
    test_date = (
        datetime.now(ZoneInfo(timezone_name)).date() + timedelta(days=2)
    ).strftime("%d.%m.%Y")
    title = "ТЕСТ сервисного аккаунта — удалить"

    print(f"Календарь из GOOGLE_CALENDAR_ID, часовой пояс: {timezone_name}")
    print(f"Будет создано событие НА ВЕСЬ ДЕНЬ: {title}, {test_date}")
    print("После создания программа попробует сразу удалить это событие.")
    confirmation = input("Для продолжения напиши ТЕСТ: ").strip()
    if confirmation != "ТЕСТ":
        print("Операция отменена, изменений нет.")
        return

    created = create_event(title, test_date, is_all_day=True)
    event_id = created["id"]
    print(f"Успешно создано: {title}")
    print(f"Ссылка: {created.get('htmlLink', 'не предоставлена')}")

    try:
        delete_calendar_event(event_id)
    except Exception as exc:
        print(f"Не удалось автоматически удалить тестовое событие: {exc}")
        print("УДАЛИ ЕГО ВРУЧНУЮ в Google Calendar, не повторяй тест сразу.")
        return

    print("Тестовое событие удалено. Создание и удаление работают!")


if __name__ == "__main__":
    main()
