from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.plans import PLANS, plan_title


def plans_kb() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{plan_title(m)} - {price} ⭐", callback_data=f"plan:{m}")]
        for m, price in PLANS.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def renew_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Продлить", callback_data="renew")]])
