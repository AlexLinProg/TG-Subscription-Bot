from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.plans import METHODS, plan_title


def plans_kb(prices: dict[int, int]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{plan_title(m)} - {price} ⭐", callback_data=f"plan:{m}")]
        for m, price in prices.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def renew_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Продлить", callback_data="renew")]])


def methods_kb(months: int, methods: list[str]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=METHODS[m], callback_data=f"pay:{m}:{months}")] for m in methods]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def crypto_kb(url: str, invoice_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Оплатить", url=url)],
        [InlineKeyboardButton(text="Я оплатил, проверить", callback_data=f"check:{invoice_id}")],
    ])
