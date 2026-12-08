"""Команды, кнопки и выдача длинного расписания по страницам."""

from datetime import datetime, timedelta, timezone

from telegram import ReplyKeyboardMarkup

from settings import selected_sport
from sports_api import SPORTS, events_for

DAYS = {"Вчера": -1, "Сегодня": 0, "Завтра": 1}
NEXT = "Ещё события"
ROWS = [list(DAYS), ["Все виды", "Футбол", "Хоккей"],
        ["Баскетбол", "Теннис", "Бейсбол"]]
MENU = ReplyKeyboardMarkup(ROWS, resize_keyboard=True)
MORE_MENU = ReplyKeyboardMarkup([[NEXT], *ROWS], resize_keyboard=True)
PAGE_SIZE = 8


async def start(update, context):
    sport = selected_sport(update.effective_user.id)
    context.user_data.pop("pages", None)
    await update.message.reply_text(
        f"Спортивный календарь · выбран фильтр «{sport}».\n\n"
        "Нажми «Сегодня» или отправь дату в формате ДД.ММ.ГГГГ. "
        "Покажу время в UTC, турнир и счёт, если он известен.\n\n"
        "Кнопки видов спорта меняют фильтр. «Все виды» объединяет пять "
        "календарей. /settings — текущая настройка.\n"
        "Данные: football-data.org и TheSportsDB.", reply_markup=MENU)


async def settings(update, context):
    sport = selected_sport(update.effective_user.id)
    await update.message.reply_text(
        f"Выбранный спорт: {sport}. Часовой пояс: UTC.\n"
        "Чтобы сменить вид спорта, нажми кнопку с его названием.",
        reply_markup=MORE_MENU if context.user_data.get("pages") else MENU)


async def show_page(update, context):
    pages = context.user_data.get("pages", [])
    text = pages.pop(0) if pages else "Выбери день для нового запроса."
    await update.message.reply_text(text, reply_markup=MORE_MENU if pages else MENU)


async def handle_text(update, context):
    text = update.message.text.strip()
    user_id = update.effective_user.id
    if text == NEXT:
        await show_page(update, context)
        return
    if text in ["Все виды", *SPORTS]:
        selected_sport(user_id, text)
        context.user_data.pop("pages", None)
        await update.message.reply_text(
            f"Сохранено: {text}. Выбери день или введи дату.", reply_markup=MENU)
        return

    if text in DAYS:
        day = datetime.now(timezone.utc).date() + timedelta(days=DAYS[text])
    else:
        try:
            day = datetime.strptime(text, "%d.%m.%Y").date()
            if day.year == 9999:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи дату, например 10.10.2026.")
            return

    sport = selected_sport(user_id)
    games, errors = await events_for(day, sport)
    header = f"{day:%d.%m.%Y} · {sport} · UTC"
    if not games:
        context.user_data.pop("pages", None)
        empty = "Нет событий в полученных данных." if not errors else ""
        await update.message.reply_text(
            "\n".join(filter(None, [header, empty, *errors])), reply_markup=MENU)
        return
    pages = []
    for offset in range(0, len(games), PAGE_SIZE):
        chunk = games[offset:offset + PAGE_SIZE]
        title = f"{header}\nСобытия {offset + 1}–{offset + len(chunk)} из {len(games)}"
        lines = [title, *(g.describe() for g in chunk)]
        if offset == 0:
            lines.extend(errors)
        pages.append("\n\n".join(lines))
    context.user_data["pages"] = pages
    await show_page(update, context)
