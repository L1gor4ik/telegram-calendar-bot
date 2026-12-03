
from ai_parser import parse_event


def main():
    user_text = input("Какое мероприятие создать? ")

    # Разрешаем максимум 3 уточнения
    for attempt in range(4):

        try:
            event = parse_event(user_text)

        except Exception as error:
            print(f"Ошибка: {error}")
            return

        print("\nРезультат распознавания:")
        print(f"Название: {event.title}")
        print(f"Дата: {event.date}")
        print(f"Время: {event.time}")

        # Проверяем, достаточно ли информации
        if (
            not event.question
            and event.title
            and event.date
            and event.time
        ):
            print("\n✅ Данных достаточно!")
            print("Можно подготовить мероприятие.")
            return

        # Если попытки закончились
        if attempt == 3:
            print("\nСлишком много уточнений.")
            return

        # Задаём уточняющий вопрос
        question = event.question or (
            "Уточни название, дату или время."
        )

        print(f"\n🤖 {question}")

        answer = input("Ты: ").strip()

        if not answer:
            print("Ответ пуст. Создание отменено.")
            return

        # Сохраняем контекст предыдущих сообщений
        user_text += f"\nУточнение пользователя: {answer}"


if __name__ == "__main__":
    main()
