
from calendar_service import create_event


title = "ТЕСТ — проверка Telegram-бота"
date = "07.11.2026"
time = "19:00"

print("Планируемое мероприятие:")
print(f"Название: {title}")
print(f"Дата: {date}")
print(f"Время: {time}")
print("Продолжительность: 1 час")
print("Календарь: бРаТВА сс")
print("Часовой пояс: из настроек Google Calendar")

confirmation = input(
    "\nЧтобы создать мероприятие, введи СОЗДАТЬ: "
)

if confirmation == "СОЗДАТЬ":

    try:
        event = create_event(title, date, time)

        print("\nМероприятие успешно создано!")
        print(f"Название: {event['summary']}")
        print(f"Ссылка: {event.get('htmlLink', 'Нет ссылки')}")

    except Exception as error:
        print(f"Ошибка создания: {error}")

else:
    print("Создание отменено.")
