import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession

from bot.config import Settings
from bot.crypto import CryptoPay
from bot.db import Database
from bot.handlers import admin, join, pay, start
from bot.scheduler import every
from bot.subs import SubscriptionService


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_routers(admin.router, start.router, pay.router, join.router)
    return dp


async def main():
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    session = AiohttpSession(proxy=settings.proxy_url) if settings.proxy_url else None
    bot = Bot(settings.bot_token, session=session, default=DefaultBotProperties(parse_mode="HTML"))
    dp = build_dispatcher()

    db = Database(settings.db_path)
    await db.connect()
    crypto = CryptoPay(settings.crypto_pay_token, settings.crypto_testnet) if settings.crypto_pay_token else None
    svc = SubscriptionService(db, bot, settings, crypto)
    tasks = [asyncio.create_task(every(settings.check_interval_min * 60, svc.tick))]
    if crypto:
        # крипту проверяю почаще, человек ждёт доступ сразу после оплаты
        tasks.append(asyncio.create_task(every(30, svc.check_crypto)))
    try:
        await dp.start_polling(bot, svc=svc, settings=settings)
    finally:
        for task in tasks:
            task.cancel()
        await db.close()
