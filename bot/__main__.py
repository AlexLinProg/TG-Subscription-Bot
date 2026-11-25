import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from bot.keyboards import plans_kb
from bot.db import Database
from bot.plans import DAYS_IN_MONTH, PLANS, plan_title
from bot.subs import SubscriptionService
from bot.texts import fmt_date

CHANNEL_TITLE = "Закрытый канал"
ABOUT = "Тут посты, которых нет в открытом доступе. Доступ по подписке, выбери срок:"

dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message, svc: SubscriptionService):
    text = f"<b>{CHANNEL_TITLE}</b>\n\n{ABOUT}"
    if await svc.is_active(message.from_user.id):
        expires = await svc.expires_at(message.from_user.id)
        text += f"\n\nТвоя подписка активна до {fmt_date(expires)}"
    await message.answer(text, reply_markup=plans_kb())


@dp.callback_query(F.data.startswith("plan:"))
async def choose_plan(call: CallbackQuery):
    months = int(call.data.split(":")[1])
    if months not in PLANS:
        await call.answer("Такого тарифа нет", show_alert=True)
        return
    # звёзды: валюта XTR, токен провайдера не нужен
    await call.message.answer_invoice(
        title=f"Подписка на {plan_title(months)}",
        description=f"Доступ в «{CHANNEL_TITLE}» на {plan_title(months)}",
        payload=f"sub:{months}",
        currency="XTR",
        prices=[LabeledPrice(label=plan_title(months), amount=PLANS[months])],
    )
    await call.answer()


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def paid(message: Message, svc: SubscriptionService):
    sp = message.successful_payment
    months = int(sp.invoice_payload.split(":")[1])
    expires = await svc.pay(message.from_user.id, "stars", sp.currency, sp.total_amount,
                            months * DAYS_IN_MONTH, sp.telegram_payment_charge_id)
    if expires is None:
        await message.answer("Этот платёж уже учтён")
        return
    await message.answer(f"Оплата прошла, спасибо! Подписка активна до {fmt_date(expires)}")


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(os.environ["BOT_TOKEN"], default=DefaultBotProperties(parse_mode="HTML"))
    db = Database(os.getenv("DB_PATH", "subs.db"))
    await db.connect()
    try:
        await dp.start_polling(bot, svc=SubscriptionService(db))
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
