import os
import threading
import logging
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from avito_sdk import AvitoClient

# ================= Настройка =================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Ваш chat_id в Telegram (как получить — см. пояснение ниже)
MY_CHAT_ID = os.environ.get("MY_CHAT_ID")  # сохраните в переменных окружения Render
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")

# Хранилище ID уже просмотренных объявлений (в памяти, сбрасывается при перезапуске)
seen_ids = set()

# Клиент Avito (без прокси, для низкочастотного мониторинга обычно достаточно)
avito = AvitoClient()

# ================= Основная логика мониторинга =================
def check_ps5(context: ContextTypes.DEFAULT_TYPE):
    """Выполняется каждые 5 минут: поиск PS5 в Тюмени, отправка уведомлений о новых объявлениях"""
    try:
        # Поиск по двум запросам, объединение результатов
        all_items = []
        for query in ["PlayStation 5", "ps 5"]:
            items = avito.search(
                query=query,
                region="tyumen",          # Тюмень
                limit=30,                # проверяем первые 30 объявлений
            )
            all_items.extend(items)

        new_count = 0
        for item in all_items:
            # Используем ID объявления для дедупликации
            item_id = str(item.id)
            if item_id in seen_ids:
                continue

            seen_ids.add(item_id)
            new_count += 1

            # Формируем сообщение для отправки
            price_text = f"{item.price:,} ₽".replace(",", " ") if item.price else "цена не указана"
            message = (
                f"🆕 Новое объявление PS5\n"
                f"📌 {item.title}\n"
                f"💰 {price_text}\n"
                f"🔗 {item.url}"
            )

            # Отправляем в Telegram
            context.bot.send_message(chat_id=MY_CHAT_ID, text=message)

        if new_count:
            logger.info(f"Отправлено {new_count} новых объявлений")
        else:
            logger.info("Новых объявлений нет")

    except Exception as e:
        logger.error(f"Ошибка мониторинга: {e}")


# ================= Команды Telegram-бота =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Бот мониторинга PS5 (Тюмень) запущен.\n"
        "Каждые 5 минут проверяю Авито, о новых объявлениях сообщу здесь."
    )


async def post_init(application: Application):
    """После запуска бота сразу регистрируем задачу с интервалом 5 минут"""
    # first=10 означает первый запуск через 10 секунд (избегаем одновременного запуска с polling)
    application.job_queue.run_repeating(check_ps5, interval=300, first=10)
    logger.info("Задача мониторинга зарегистрирована (интервал 300 секунд)")


# ================= Запуск =================
def run_bot():
    """Запуск Telegram-бота в фоновом потоке"""
    application = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .post_init(post_init)
        .build()
    )
    application.add_handler(CommandHandler("start", start))
    application.run_polling()


@app.route('/')
def health():
    return "Bot is running", 200


if __name__ == '__main__':
    # Запуск бота в фоновом потоке
    bot_thread = threading.Thread(target=run_bot)
    bot_thread.daemon = True
    bot_thread.start()

    # Запуск Flask, чтобы Render обнаружил открытый порт
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
