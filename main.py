import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from telegram import ReplyKeyboardMarkup
from telegram.error import InvalidToken, NetworkError
from telegram.ext import Application, CommandHandler, MessageHandler, filters

ROOT = Path(__file__).resolve().parent
API = "https://www.thesportsdb.com/api/v1/json/123/eventsday.php"
SPORTS = {"Все виды": "", "Футбол": "Soccer", "Хоккей": "Ice Hockey",
          "Баскетбол": "Basketball", "Теннис": "Tennis", "Бейсбол": "Baseball"}
DAYS = {"Вчера": -1, "Сегодня": 0, "Завтра": 1}
MENU = ReplyKeyboardMarkup([list(DAYS), ["Все виды", "Футбол", "Хоккей"],
                            ["Баскетбол", "Теннис", "Бейсбол"]],
                           resize_keyboard=True)


def preference(user_id, sport=None):
    """Сохранить или прочитать выбранный вид спорта для одного пользователя."""
    with closing(sqlite3.connect(ROOT / "settings.db")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS prefs "
                   "(user_id INTEGER PRIMARY KEY, sport TEXT NOT NULL)")
        if sport is not None:
            db.execute("INSERT OR REPLACE INTO prefs VALUES (?, ?)",
                       (user_id, sport))
        row = db.execute("SELECT sport FROM prefs WHERE user_id = ?",
                         (user_id,)).fetchone()
        return row[0] if row else "Все виды"


async def calendar(day, sport):
    params = {"d": day.isoformat()}
    if SPORTS[sport]:
        params["s"] = SPORTS[sport]
    async with httpx.AsyncClient(timeout=12) as client:
        response = await client.get(API, params=params)
        response.raise_for_status()
        events = response.json()["events"] or []

    lines = [f"{day:%d.%m.%Y} · {sport} · UTC"]
    for event in events[:3]:
        title = event.get("strEvent") or "Событие"
        league = event.get("strLeague") or event.get("strSport") or "Спорт"
        time = (event.get("strTime") or "")[:5] or "Время уточняется"
        home, away = event.get("intHomeScore"), event.get("intAwayScore")
        # Ноль — действительный результат, пустое поле — отсутствие счёта.
        score = ""
        if home not in (None, "") and away not in (None, ""):
            score = f" · счёт {home}:{away}"
        lines.append(f"{time} · {league}\n{title}{score}")
    if not events:
        lines.append("Событий не найдено. Выбери другой день или вид спорта.")
    return "\n\n".join(lines)


async def start(update, context):
    await update.message.reply_text(
        "Выбери день или введи дату, например 10.10.2014. "
        "Кнопки видов спорта меняют фильтр. «Все виды» его сбрасывает. "
        "Время указано в UTC.", reply_markup=MENU)


async def reply(update, context):
    text = update.message.text.strip()
    user_id = update.effective_user.id
    try:
        if text in SPORTS:
            preference(user_id, text)
            answer = f"Выбрано: {text}. Теперь выбери день или введи дату."
        else:
            if text in DAYS:
                today = datetime.now(timezone.utc).date()
                day = today + timedelta(days=DAYS[text])
            else:
                try:
                    day = datetime.strptime(text, "%d.%m.%Y").date()
                except ValueError:
                    await update.message.reply_text("Введи дату как 10.10.2014.")
                    return
            answer = await calendar(day, preference(user_id))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        answer = "Не удалось получить события. Попробуй ещё раз позже."
    except sqlite3.Error:
        answer = "Не удалось открыть настройки. Проверь доступ к папке бота."
    await update.message.reply_text(answer, reply_markup=MENU)


if __name__ == "__main__":
    path = ROOT / "token.txt"
    token = path.read_text(encoding="utf-8-sig").strip() if path.exists() else ""
    if ":" not in token:
        raise SystemExit("Вставь токен от @BotFather в файл token.txt.")
    try:
        app = Application.builder().token(token).build()
        app.add_handler(CommandHandler(["start", "help"], start))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, reply))
        app.run_polling()
    except InvalidToken:
        raise SystemExit("Telegram отклонил токен. Проверь token.txt.") from None
    except NetworkError:
        raise SystemExit("Нет связи с Telegram. Проверь интернет.") from None
