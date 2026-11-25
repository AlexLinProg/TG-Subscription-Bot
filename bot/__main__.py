import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from bot.keyboards import plans_kb
from bot.plans import plan_title

CHANNEL_TITLE = "Закрытый канал"
ABOUT = "Тут посты, которых нет в открытом доступе. Доступ по подписке, выбери срок:"

dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(f"<b>{CHANNEL_TITLE}</b>\n\n{ABOUT}", reply_markup=plans_kb())


@dp.callback_query(F.data.startswith("plan:"))
async def choose_plan(call: CallbackQuery):
    months = int(call.data.split(":")[1])
    await call.message.answer(f"Выбран тариф: {plan_title(months)}. Оплату скоро прикручу")
    await call.answer()


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(os.environ["BOT_TOKEN"], default=DefaultBotProperties(parse_mode="HTML"))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
