import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

from bot.db import Database
from bot.handlers import pay, start
from bot.subs import SubscriptionService


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(os.environ["BOT_TOKEN"], default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher()
    dp.include_routers(start.router, pay.router)

    db = Database(os.getenv("DB_PATH", "subs.db"))
    await db.connect()
    try:
        await dp.start_polling(bot, svc=SubscriptionService(db))
    finally:
        await db.close()
