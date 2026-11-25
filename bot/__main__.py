import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from bot.keyboards import plans_kb
from bot.plans import PLANS, plan_title

CHANNEL_TITLE = "Закрытый канал"
ABOUT = "Тут посты, которых нет в открытом доступе. Доступ по подписке, выбери срок:"

dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(f"<b>{CHANNEL_TITLE}</b>\n\n{ABOUT}", reply_markup=plans_kb())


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
async def paid(message: Message):
    months = int(message.successful_payment.invoice_payload.split(":")[1])
    await message.answer(f"Оплата прошла, спасибо! Подписка на {plan_title(months)}")


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(os.environ["BOT_TOKEN"], default=DefaultBotProperties(parse_mode="HTML"))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
