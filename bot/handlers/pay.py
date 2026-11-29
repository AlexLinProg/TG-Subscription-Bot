import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from bot.config import Settings
from bot.crypto import CryptoPayError
from bot.keyboards import crypto_kb, methods_kb
from bot.plans import DAYS_IN_MONTH, plan_title
from bot.subs import SubscriptionService

log = logging.getLogger(__name__)
router = Router()

CURRENCY = {"stars": "XTR", "rub": "RUB"}


def invoice_amount(settings: Settings, method: str, months: int) -> int | None:
    """Сумма для инвойса в минимальных единицах: звёзды как есть, рубли в копейках."""
    price = settings.prices(method).get(months)
    if price is None:
        return None
    return int(price) if method == "stars" else round(price * 100)


def check_payload(settings: Settings, payload: str, currency: str, total: int) -> tuple[str, int] | None:
    # sub:<способ>:<месяцы>, и сумма должна совпасть с текущей ценой
    try:
        prefix, method, months = payload.split(":")
        months = int(months)
    except ValueError:
        return None
    if prefix != "sub" or CURRENCY.get(method) != currency:
        return None
    if invoice_amount(settings, method, months) != total:
        return None
    return method, months


async def send_invoice(message: Message, settings: Settings, method: str, months: int):
    await message.answer_invoice(
        title=f"Подписка на {plan_title(months)}",
        description=f"Доступ в «{settings.channel_title}» на {plan_title(months)}",
        payload=f"sub:{method}:{months}",
        currency=CURRENCY[method],
        prices=[LabeledPrice(label=plan_title(months), amount=invoice_amount(settings, method, months))],
        # для звёзд токен провайдера не нужен
        provider_token=settings.payments_provider_token if method == "rub" else None,
    )


@router.callback_query(F.data.startswith("plan:"))
async def choose_plan(call: CallbackQuery, settings: Settings):
    months = int(call.data.split(":")[1])
    methods = settings.methods_for(months)
    if not methods:
        await call.answer("Такого тарифа нет", show_alert=True)
        return
    if methods == ["stars"]:
        await send_invoice(call.message, settings, "stars", months)
    else:
        await call.message.answer(f"{plan_title(months)}. Как удобнее оплатить?",
                                  reply_markup=methods_kb(months, methods))
    await call.answer()


@router.callback_query(F.data.startswith("pay:"))
async def choose_method(call: CallbackQuery, settings: Settings, svc: SubscriptionService):
    _, method, months = call.data.split(":")
    months = int(months)
    if method not in settings.methods_for(months):
        await call.answer("Этот способ сейчас недоступен", show_alert=True)
        return
    if method == "crypto":
        try:
            invoice_id, url = await svc.create_crypto_invoice(call.from_user.id, months)
        except (CryptoPayError, OSError) as e:
            log.warning("crypto pay: %s", e)
            await call.answer("Не получилось создать счёт, попробуй чуть позже", show_alert=True)
            return
        price = settings.prices("crypto")[months]
        await call.message.answer(
            f"Счёт на {price:g} {settings.crypto_asset}, действует час. После оплаты доступ придёт сам, "
            f"обычно в течение минуты",
            reply_markup=crypto_kb(url, invoice_id),
        )
    else:
        await send_invoice(call.message, settings, method, months)
    await call.answer()


@router.callback_query(F.data.startswith("check:"))
async def check_crypto(call: CallbackQuery, svc: SubscriptionService):
    invoice_id = int(call.data.split(":")[1])
    invoice = await svc.db.get_crypto_invoice(invoice_id)
    if invoice is None or invoice["user_id"] != call.from_user.id:
        await call.answer()
        return
    if invoice["status"] == "active":
        try:
            await svc.check_crypto(only=invoice_id)
        except (CryptoPayError, OSError) as e:
            log.warning("crypto pay: %s", e)
        invoice = await svc.db.get_crypto_invoice(invoice_id)
    answers = {"paid": "Оплата пришла)", "expired": "Счёт истёк, создай новый через /start"}
    await call.answer(answers.get(invoice["status"], "Оплата пока не пришла, проверь чуть позже"), show_alert=True)


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery, settings: Settings):
    if check_payload(settings, query.invoice_payload, query.currency, query.total_amount) is None:
        await query.answer(ok=False, error_message="Цена или тариф поменялись, выбери заново через /start")
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def paid(message: Message, svc: SubscriptionService):
    sp = message.successful_payment
    _, method, months = sp.invoice_payload.split(":")
    amount = sp.total_amount if method == "stars" else sp.total_amount / 100
    expires = await svc.pay(message.from_user.id, method, sp.currency, amount,
                            int(months) * DAYS_IN_MONTH, sp.telegram_payment_charge_id)
    if expires is None:
        await message.answer("Этот платёж уже учтён")
        return
    await svc.grant_access(message.from_user.id, expires)
