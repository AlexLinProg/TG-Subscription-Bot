from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from bot.config import Settings
from bot.keyboards import plans_kb
from bot.subs import SubscriptionService

router = Router()


@router.message(CommandStart())
async def start(message: Message, svc: SubscriptionService, settings: Settings):
    text = f"<b>{settings.channel_title}</b>\n\n{settings.channel_about}\n\nВыбери срок подписки:"
    if await svc.is_active(message.from_user.id):
        expires = await svc.expires_at(message.from_user.id)
        text += f"\n\nТвоя подписка активна до {svc.fmt(expires)}"
    await message.answer(text, reply_markup=plans_kb(settings.stars_prices))


@router.callback_query(F.data == "renew")
async def renew(call: CallbackQuery, settings: Settings):
    await call.message.answer("На сколько продлить?", reply_markup=plans_kb(settings.stars_prices))
    await call.answer()
