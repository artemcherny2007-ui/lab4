"""Настройки запуска и сохранение последнего выбора пользователя."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / "settings.db"
load_dotenv(ROOT / ".env", encoding="utf-8-sig")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
FOOTBALL_TOKEN = os.getenv("FOOTBALL_DATA_TOKEN", "").strip()


def selected_sport(user_id, new_sport=None):
    """Без второго аргумента читаем настройку, с аргументом — сохраняем."""
    with closing(sqlite3.connect(DATABASE)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS prefs "
                   "(user_id INTEGER PRIMARY KEY, sport TEXT NOT NULL)")
        if new_sport is not None:
            db.execute("INSERT OR REPLACE INTO prefs VALUES (?, ?)",
                       (user_id, new_sport))
            return new_sport
        row = db.execute("SELECT sport FROM prefs WHERE user_id = ?",
                         (user_id,)).fetchone()
        return row[0] if row else "Все виды"
