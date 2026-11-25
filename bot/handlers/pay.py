from aiogram import F, Router
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from bot.plans import DAYS_IN_MONTH, PLANS, plan_title
from bot.subs import SubscriptionService
from bot.texts import CHANNEL_TITLE, fmt_date

router = Router()


@router.callback_query(F.data.startswith("plan:"))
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


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def paid(message: Message, svc: SubscriptionService):
    sp = message.successful_payment
    months = int(sp.invoice_payload.split(":")[1])
    expires = await svc.pay(message.from_user.id, "stars", sp.currency, sp.total_amount,
                            months * DAYS_IN_MONTH, sp.telegram_payment_charge_id)
    if expires is None:
        await message.answer("Этот платёж уже учтён")
        return
    await message.answer(f"Оплата прошла, спасибо! Подписка активна до {fmt_date(expires)}")
