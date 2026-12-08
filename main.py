

import sqlite3

from telegram.error import InvalidToken, NetworkError
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from handlers import handle_text, settings, start
from settings import TELEGRAM_TOKEN


async def on_error(update, context):
    # Не выводим URL запросов Telegram: в них содержится токен.
    print("Ошибка обработки:", type(context.error).__name__)
    if update and update.effective_message:
        text = "Не удалось выполнить запрос. Попробуй ещё раз."
        if isinstance(context.error, sqlite3.Error):
            text = "Не удалось открыть настройки. Проверь доступ к папке бота."
        await update.effective_message.reply_text(text)


def main():
    if ":" not in TELEGRAM_TOKEN:
        raise SystemExit("Заполни TELEGRAM_BOT_TOKEN в файле .env.")
    try:
        app = (
            Application.builder()
            .token(TELEGRAM_TOKEN)
            .connect_timeout(30)
            .read_timeout(30)
            .get_updates_connect_timeout(30)
            .get_updates_read_timeout(30)
            .build()
        )
        private = filters.ChatType.PRIVATE
        app.add_handler(CommandHandler(["start", "help"], start, filters=private))
        app.add_handler(CommandHandler("settings", settings, filters=private))
        app.add_handler(MessageHandler(private & filters.TEXT & ~filters.COMMAND,
                                       handle_text))
        app.add_error_handler(on_error)
        print("Открой личный чат с ботом и отправь /start. Остановка: Ctrl+C.")
        app.run_polling()
    except InvalidToken:
        raise SystemExit("Проверь TELEGRAM_BOT_TOKEN в .env.") from None
    except NetworkError:
        raise SystemExit("Нет связи с Telegram. Проверь интернет.") from None


if __name__ == "__main__":
    main()
