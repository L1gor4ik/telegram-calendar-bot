
import os
import asyncio
import re
import secrets
import time
from datetime import datetime
from telegram import (
    Update,
    ForceReply,
    ReplyParameters,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)

from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)
from dotenv import load_dotenv



from ai_parser import parse_event

from calendar_service import (
    get_next_event,
    get_week_events,
    create_event,
    get_deletable_events,
    delete_calendar_event,
)


# Загружаем настройки
load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_CHAT_ID = os.getenv("ALLOWED_CHAT_ID", "").strip()

# Команда /start
async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:

    await update.message.reply_text(
        "Привет, я охраняю календарь.\n\n"
        "Напиши /next, чтобы узнать ближайшее мероприятие."
    )


# Команда /help
async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:

    await update.message.reply_text(
        "Доступные команды:\n"
        "/start — запустить бота\n"
        "/help — помощь\n"
        "/week — расписание на 7 дней\n"
        "/add — создать мероприятие\n"
        "/smartadd — создать мероприятие обычным языком\n"
        "/delete — удалить мероприятие\n"
        "/next — ближайшее мероприятие"
    )


# Команда /next
async def next_event(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:

    await update.message.reply_text(
        "🔎 Ищу ближайшее мероприятие..."
    )

    try:
        # Выполняем запрос к Google Calendar
        # в отдельном потоке, чтобы не блокировать бота
        event = await asyncio.to_thread(get_next_event)

    except Exception as error:

        print(f"Ошибка Google Calendar: {error!r}")

        await update.message.reply_text(
            "Не удалось получить мероприятие. "
            "Подробности ошибки смотри в терминале."
        )
        return

    # Проверяем, есть ли мероприятия
    if event is None:

        await update.message.reply_text(
            "📅 Предстоящих мероприятий нет."
        )
        return

    # Формируем сообщение
    message = (
        "📅 Ближайшее мероприятие\n\n"
        f"🎯 {event['title']}\n"
        f"🗓 {event['time']}"
    )

    if event["location"]:
        message += f"\n📍 {event['location']}"

    await update.message.reply_text(message)


# Команда /week
async def week_events(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:

    await update.message.reply_text(
        "🔎 Загружаю расписание на ближайшие 7 дней..."
    )

    try:
        events = await asyncio.to_thread(get_week_events)

    except Exception as error:

        print(f"Ошибка Google Calendar: {error!r}")

        await update.message.reply_text(
            "Не удалось получить расписание."
        )
        return

    if not events:

        await update.message.reply_text(
            "📅 На ближайшие 7 дней мероприятий нет."
        )
        return

    message = "📅 Расписание на ближайшие 7 дней:\n\n"

    for number, event in enumerate(events, start=1):

        message += (
            f"{number}. {event['title']}\n"
            f"   🗓 {event['time']}\n"
        )

        if event["location"]:
            message += f"   📍 {event['location']}\n"

        message += "\n"

    await update.message.reply_text(message)


async def chat_id_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    chat = update.effective_chat

    await update.message.reply_text(
        f"ID этого чата: {chat.id}"
    )


async def add_event(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:

    # Проверяем, что команда пришла из нужного чата
    if str(update.effective_chat.id) != ALLOWED_CHAT_ID:
        await update.message.reply_text(
            "Добавлять мероприятия можно только в нашем общем чате."
        )
        return

    # Получаем текст после команды /add
    user_input = " ".join(context.args)

    # Проверяем формат: дата время | название
    pattern = r"(\d{2}\.\d{2}\.\d{4})\s+(\d{2}:\d{2})\s*\|\s*(.+)"
    match = re.fullmatch(pattern, user_input)

    if not match:
        await update.message.reply_text(
            "Неправильный формат.\n\n"
            "Пример:\n"
            "/add 07.11.2026 19:00 | Настольные игры"
        )
        return

    date, event_time, title = match.groups()
    title = title.strip()

    # Обычная команда /add всегда создаёт событие с временем.
    # Здесь нет переменной event: она используется только в AI-команде.
    try:
        if not title or len(title) > 150:
            raise ValueError("Неверное название")
        datetime.strptime(f"{date} {event_time}", "%d.%m.%Y %H:%M")
    except ValueError:
        await update.message.reply_text(
            "Неверное название, дата или время мероприятия."
        )
        return

    # Генерируем уникальный идентификатор запроса
    request_id = secrets.token_hex(8)

    # Временно сохраняем мероприятие
    pending = context.chat_data.setdefault("pending_add", {})

    pending[request_id] = {
        "title": title,
        "date": date,
        "time": event_time,
        "user_id": update.effective_user.id,
        "expires_at": time.monotonic() + 600,
    }

    # Создаём кнопки подтверждения
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Подтвердить",
                callback_data=f"add:yes:{request_id}"
            ),
            InlineKeyboardButton(
                "❌ Отмена",
                callback_data=f"add:no:{request_id}"
            ),
        ]
    ])

    await update.message.reply_text(
        "📅 Создать мероприятие?\n\n"
        f"Название: {title}\n"
        f"Дата: {date}\n"
        f"Время: {event_time}\n"
        "Продолжительность: 1 час\n"
        "Календарь: бРаТВА сс",
        reply_markup=keyboard
    )


async def confirm_add_event(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:

    query = update.callback_query

    # Проверяем разрешённый чат
    if str(update.effective_chat.id) != ALLOWED_CHAT_ID:
        await query.answer("Действие запрещено.", show_alert=True)
        return

    _, action, request_id = query.data.split(":")

    pending = context.chat_data.get("pending_add", {})
    request = pending.get(request_id)

    if request is None:
        await query.answer(
            "Запрос не найден или бот был перезапущен.",
            show_alert=True
        )
        return

    # Подтвердить может только автор команды
    if query.from_user.id != request["user_id"]:
        await query.answer(
            "Подтвердить может только автор команды.",
            show_alert=True
        )
        return

    # Ограничиваем время подтверждения
    if time.monotonic() > request["expires_at"]:
        pending.pop(request_id, None)
        await query.answer()
        await query.edit_message_text(
            "Время подтверждения истекло."
        )
        return

    await query.answer()

    # Удаляем запрос, чтобы его нельзя было повторить
    pending.pop(request_id, None)

    if action == "no":
        await query.edit_message_text(
            "❌ Создание мероприятия отменено."
        )
        return

    await query.edit_message_text(
        "⏳ Создаю мероприятие..."
    )

    try:
        event = await asyncio.to_thread(
            create_event,
            request["title"],
            request["date"],
            request["time"],
            request.get("is_all_day", False),
        )

    except Exception as error:
        print(f"Ошибка создания мероприятия: {error!r}")

        await query.edit_message_text(
            "⚠️ Не удалось подтвердить создание.\n"
            "Проверь Google Calendar перед повторной попыткой."
        )
        return

    when = (
        f"{request['date']} (весь день)"
        if request.get("is_all_day", False)
        else f"{request['date']} в {request['time']}"
    )
    message = (
        "✅ Мероприятие создано!\n\n"
        f"🎯 {event['summary']}\n"
        f"🗓 {when}\n"
        "📅 Календарь: бРаТВА сс"
    )

    if event.get("htmlLink"):
        message += f"\n\nСсылка: {event['htmlLink']}"

    await query.edit_message_text(message)


# Запуск умного создания мероприятия
async def smartadd(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if str(update.effective_chat.id) != ALLOWED_CHAT_ID:
        await update.message.reply_text(
            "Команда доступна только в нашем общем чате."
        )
        return

    text = " ".join(context.args).strip()

    if not text:
        await update.message.reply_text(
            "Пример:\n"
            "/smartadd Добавь настолки завтра в 19:00"
        )
        return

    if len(text) > 500:
        await update.message.reply_text("Слишком длинный запрос.")
        return

    user_id = update.effective_user.id

    sessions = context.chat_data.setdefault("smart_sessions", {})

    session = {
        "text": text,
        "attempts": 0,
        "expires_at": time.monotonic() + 600,
        "prompt_message_id": None,
    }

    sessions[user_id] = session

    await process_smart_event(update, context, session)


# Распознавание мероприятия и уточняющие вопросы
async def process_smart_event(update, context, session):

    user_id = update.effective_user.id
    sessions = context.chat_data["smart_sessions"]

    try:
        event = await asyncio.to_thread(
            parse_event, session["text"]
        )

    except Exception as error:
        print(f"Ошибка AI: {error!r}")
        sessions.pop(user_id, None)

        await update.message.reply_text(
            "Не удалось распознать мероприятие."
        )
        return

    # Если нейросети не хватает информации
    if event.question or not (
        event.title
        and event.date
        and (event.is_all_day or event.time)
    ):

        if session["attempts"] >= 3:
            sessions.pop(user_id, None)

            await update.message.reply_text(
                "Слишком много уточнений. Начни заново."
            )
            return

        session["attempts"] += 1

        question = event.question or (
            "Уточни название, дату или время."
        )

        # Просим пользователя ответить на сообщение бота
        sent = await update.message.reply_text(
            f"🤖 {question}",
            reply_markup=ForceReply(
                selective=True,
                input_field_placeholder="Введи ответ"
            ),
            reply_parameters=ReplyParameters(
                message_id=update.message.message_id
            )
        )

        session["prompt_message_id"] = sent.message_id
        return

    # Проверяем данные перед подтверждением
    title = event.title.strip()

    try:
        if not title or len(title) > 150:
            raise ValueError("Неверное название")

        if event.is_all_day:
            # Для события на весь день нужно знать только дату.
            datetime.strptime(event.date, "%d.%m.%Y")
        else:
            datetime.strptime(
                f"{event.date} {event.time}",
                "%d.%m.%Y %H:%M"
            )

    except ValueError:
        sessions.pop(user_id, None)

        await update.message.reply_text(
            "Получены некорректные данные мероприятия."
        )
        return

    # Создаём запрос на подтверждение
    request_id = secrets.token_hex(8)

    pending = context.chat_data.setdefault("pending_add", {})

    pending[request_id] = {
        "title": title,
        "date": event.date,
        "time": event.time,
        "is_all_day": event.is_all_day,
        "user_id": user_id,
        "expires_at": time.monotonic() + 600,
    }

    # Диалог распознавания больше не нужен
    sessions.pop(user_id, None)

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Подтвердить",
                callback_data=f"add:yes:{request_id}"
            ),
            InlineKeyboardButton(
                "❌ Отмена",
                callback_data=f"add:no:{request_id}"
            ),
        ]
    ])

    
    # Формируем дату и время мероприятия
    if event.is_all_day:
        when = f"{event.date} (весь день)"
        duration_text = ""
    else:
        when = f"{event.date} в {event.time}"
        duration_text = "⏳ Продолжительность: 1 час\n"

    # Отправляем сообщение с кнопками подтверждения
    await update.message.reply_text(
        "📅 Создать мероприятие?\n\n"
        f"🎯 {title}\n"
        f"🗓 {when}\n"
        f"{duration_text}"
        "📅 Календарь: бРаТВА сс",
        reply_markup=keyboard
    )


# Обработка уточняющих ответов пользователя
async def smart_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if str(update.effective_chat.id) != ALLOWED_CHAT_ID:
        return

    message = update.message
    reply_to = message.reply_to_message

    if not reply_to or not reply_to.from_user:
        return

    # Сообщение должно быть ответом нашему боту
    if reply_to.from_user.id != context.bot.id:
        return

    user_id = update.effective_user.id

    sessions = context.chat_data.get("smart_sessions", {})
    session = sessions.get(user_id)

    if session is None:
        return

    # Проверяем, на тот ли вопрос отвечает пользователь
    if reply_to.message_id != session["prompt_message_id"]:
        return

    # Проверяем срок действия диалога
    if time.monotonic() > session["expires_at"]:
        sessions.pop(user_id, None)

        await message.reply_text(
            "Время ожидания истекло. Начни заново."
        )
        return

    answer = message.text.strip()

    if answer.casefold() == "отмена":
        sessions.pop(user_id, None)
        await message.reply_text("Создание отменено.")
        return

    if not answer or len(answer) > 300:
        await message.reply_text(
            "Ответ пустой или слишком длинный."
        )
        return

    # Дополняем историю диалога
    session["text"] += (
        f"\nОтвет на уточняющий вопрос: {answer}"
    )

    session["expires_at"] = time.monotonic() + 600

    await process_smart_event(update, context, session)

    
# Команда /delete
async def delete_event_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:

    # Проверяем, что команда из нашего группового чата
    if str(update.effective_chat.id) != ALLOWED_CHAT_ID:
        await update.message.reply_text(
            "Удаление доступно только в нашем общем чате."
        )
        return

    try:
        events = await asyncio.to_thread(get_deletable_events)

    except Exception as error:
        print(f"Ошибка получения мероприятий: {error!r}")
        await update.message.reply_text(
            "Не удалось загрузить мероприятия."
        )
        return

    if not events:
        await update.message.reply_text(
            "Нет предстоящих мероприятий для удаления."
        )
        return

    request_id = secrets.token_hex(8)

    pending = context.chat_data.setdefault("pending_delete", {})

    # Очищаем старые запросы
    now = time.monotonic()

    for old_id, request in list(pending.items()):
        if request["expires_at"] < now:
            pending.pop(old_id, None)

    # Сохраняем список для конкретного пользователя
    pending[request_id] = {
        "user_id": update.effective_user.id,
        "events": events,
        "selected": None,
        "state": "select",
        "expires_at": now + 600,
    }

    # Создаём отдельную кнопку для каждого мероприятия
    keyboard = []

    for index, event in enumerate(events):
        label = (
            f"{index + 1}. {event['date']} "
            f"— {event['title'][:25]}"
        )

        keyboard.append([
            InlineKeyboardButton(
                label,
                callback_data=f"del:{request_id}:pick:{index}"
            )
        ])

    await update.message.reply_text(
        "🗑 Выбери мероприятие для удаления:\n\n"
        "Будут показаны ближайшие 10 событий.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def delete_event_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:

    query = update.callback_query

    if str(update.effective_chat.id) != ALLOWED_CHAT_ID:
        await query.answer("Действие запрещено.", show_alert=True)
        return

    parts = query.data.split(":")
    request_id = parts[1]
    action = parts[2]

    pending = context.chat_data.get("pending_delete", {})
    request = pending.get(request_id)

    if request is None:
        await query.answer(
            "Запрос не найден. Используй /delete заново.",
            show_alert=True
        )
        return

    # Действовать может только автор команды
    if query.from_user.id != request["user_id"]:
        await query.answer(
            "Удалить может только автор команды.",
            show_alert=True
        )
        return

    if time.monotonic() > request["expires_at"]:
        pending.pop(request_id, None)
        await query.answer()
        await query.edit_message_text(
            "Время подтверждения истекло."
        )
        return

    # Пользователь выбрал мероприятие
    if action == "pick":
        if request["state"] != "select":
            await query.answer("Мероприятие уже выбрано.")
            return

        index = int(parts[3])

        if index >= len(request["events"]):
            await query.answer("Неверный номер.", show_alert=True)
            return

        event = request["events"][index]

        request["selected"] = event
        request["state"] = "confirm"

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🗑 Да, удалить",
                    callback_data=f"del:{request_id}:yes"
                ),
                InlineKeyboardButton(
                    "❌ Отмена",
                    callback_data=f"del:{request_id}:no"
                ),
            ]
        ])

        recurring_note = (
            "\n🔁 Будет удалён только этот экземпляр."
            if event["recurring"] else ""
        )

        await query.answer()

        await query.edit_message_text(
            "⚠️ Подтверди удаление\n\n"
            f"🎯 {event['title']}\n"
            f"🗓 {event['date']}"
            f"{recurring_note}\n\n"
            "Удалить мероприятие из Google Calendar?",
            reply_markup=keyboard
        )
        return

    # Отмена
    if action == "no":
        pending.pop(request_id, None)
        await query.answer()
        await query.edit_message_text(
            "❌ Удаление отменено."
        )
        return

    # Окончательное подтверждение
    if action == "yes":
        if request["state"] != "confirm":
            await query.answer("Сначала выбери мероприятие.")
            return

        event = request["selected"]

        # Запрещаем повторное выполнение этого запроса
        pending.pop(request_id, None)

        await query.answer()
        await query.edit_message_text(
            "⏳ Удаляю мероприятие..."
        )

        try:
            title = await asyncio.to_thread(
                delete_calendar_event,
                event["id"]
            )

        except Exception as error:
            print(f"Ошибка удаления: {error!r}")

            await query.edit_message_text(
                "⚠️ Не удалось подтвердить удаление.\n"
                "Проверь Google Calendar перед повторной попыткой."
            )
            return

        await query.edit_message_text(
            f"✅ Мероприятие «{title}» удалено.\n"
            f"🗓 {event['date']}"
        )


# Главная функция
def main():

    if not TOKEN:
        raise RuntimeError("Не найден токен Telegram!")

    app = Application.builder().token(TOKEN).build()

    # Регистрируем команды
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("next", next_event))
    app.add_handler(CommandHandler("week", week_events))
    app.add_handler(CommandHandler("chatid", chat_id_command))
    app.add_handler(CommandHandler("add", add_event))
    app.add_handler(CommandHandler("smartadd", smartadd))
    app.add_handler(CommandHandler("delete", delete_event_command))
    app.add_handler(
        MessageHandler(
            filters.TEXT & filters.REPLY & ~filters.COMMAND,
            smart_reply
        )
    )
    app.add_handler(
        CallbackQueryHandler(
            confirm_add_event,
            pattern=r"^add:(yes|no):[0-9a-f]{16}$"
        )
    ) 
    app.add_handler(
        CallbackQueryHandler(
            delete_event_callback,
            pattern=r"^del:[0-9a-f]{16}:(?:pick:\d+|yes|no)$"
        )
    )
    print("Бот запущен! Для остановки нажми Ctrl+C.")

    app.run_polling()


if __name__ == "__main__":
    main()
