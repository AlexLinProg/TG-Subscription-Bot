import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

from bot.config import Settings
from bot.db import Database
from bot.handlers import admin, join, pay, start
from bot.scheduler import every
from bot.subs import SubscriptionService


async def main():
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher()
    dp.include_routers(admin.router, start.router, pay.router, join.router)

    db = Database(settings.db_path)
    await db.connect()
    svc = SubscriptionService(db, bot, settings)
    checker = asyncio.create_task(every(settings.check_interval_min * 60, svc.tick))
    try:
        await dp.start_polling(bot, svc=svc, settings=settings)
    finally:
        checker.cancel()
        await db.close()
