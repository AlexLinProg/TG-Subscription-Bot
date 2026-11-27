from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from bot.keyboards import plans_kb
from bot.subs import SubscriptionService
from bot.texts import ABOUT, CHANNEL_TITLE, fmt_date

router = Router()


@router.message(CommandStart())
async def start(message: Message, svc: SubscriptionService):
    text = f"<b>{CHANNEL_TITLE}</b>\n\n{ABOUT}"
    if await svc.is_active(message.from_user.id):
        expires = await svc.expires_at(message.from_user.id)
        text += f"\n\nТвоя подписка активна до {fmt_date(expires)}"
    await message.answer(text, reply_markup=plans_kb())


@router.callback_query(F.data == "renew")
async def renew(call: CallbackQuery):
    await call.message.answer("На сколько продлить?", reply_markup=plans_kb())
    await call.answer()
