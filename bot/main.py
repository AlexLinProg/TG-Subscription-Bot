import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

from bot.db import Database
from bot.handlers import join, pay, start
from bot.scheduler import every
from bot.subs import SubscriptionService


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(os.environ["BOT_TOKEN"], default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher()
    dp.include_routers(start.router, pay.router, join.router)

    db = Database(os.getenv("DB_PATH", "subs.db"))
    await db.connect()
    svc = SubscriptionService(db, bot, int(os.environ["CHANNEL_ID"]))
    interval = int(os.getenv("CHECK_INTERVAL_MIN", "10")) * 60
    checker = asyncio.create_task(every(interval, svc.tick))
    try:
        await dp.start_polling(bot, svc=svc)
    finally:
        checker.cancel()
        await db.close()
