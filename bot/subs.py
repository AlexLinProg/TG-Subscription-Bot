import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from bot.config import Settings
from bot.crypto import CryptoPay
from bot.db import Database
from bot.keyboards import renew_kb
from bot.plans import DAYS_IN_MONTH, plan_title
from bot.texts import fmt_date

log = logging.getLogger(__name__)

IN_CHANNEL = {"member", "administrator", "creator"}
ADMINS = {"administrator", "creator"}


class SubscriptionService:
    def __init__(self, db: Database, bot: Bot, settings: Settings, crypto: CryptoPay | None = None):
        self.db = db
        self.crypto = crypto
        self.bot = bot
        self.settings = settings
        self.channel_id = settings.channel_id
        self.invite_ttl = timedelta(hours=settings.invite_ttl_hours)
        self._lock = asyncio.Lock()

    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    def fmt(self, dt: datetime) -> str:
        return fmt_date(dt, self.settings.tz)

    async def expires_at(self, user_id: int) -> datetime | None:
        return await self.db.get_expiry(user_id)

    async def is_active(self, user_id: int) -> bool:
        expires = await self.db.get_expiry(user_id)
        return expires is not None and expires > self.now()

    async def pay(self, user_id: int, method: str, currency: str, amount: float, days: int,
                  charge_id: str | None) -> datetime | None:
        """Возвращает новую дату окончания или None, если такой платёж уже был."""
        async with self._lock:
            if not await self.db.add_payment(user_id, method, currency, amount, days, charge_id, self.now()):
                return None
            return await self._extend(user_id, days)

    async def _extend(self, user_id: int, days: int) -> datetime:
        # продление идёт от текущего конца подписки, если она ещё не кончилась
        current = await self.db.get_expiry(user_id)
        base = max(current, self.now()) if current else self.now()
        expires = base + timedelta(days=days)
        await self.db.set_expiry(user_id, expires)
        return expires

    async def make_invite(self, user_id: int) -> str:
        # ссылка с заявкой: просто так по ней не зайти, заявку одобряю только с подпиской
        expires = self.now() + self.invite_ttl
        link = await self.bot.create_chat_invite_link(
            self.channel_id, name=f"sub {user_id}", expire_date=expires, creates_join_request=True,
        )
        await self.db.add_invite(link.invite_link, user_id, expires)
        return link.invite_link

    async def is_member(self, user_id: int) -> bool:
        try:
            member = await self.bot.get_chat_member(self.channel_id, user_id)
        except TelegramAPIError:
            return False
        return member.status in IN_CHANNEL or (member.status == "restricted" and member.is_member)

    async def grant_access(self, user_id: int, expires: datetime, intro: str = "Оплата прошла, спасибо!"):
        text = f"{intro} Подписка активна до {self.fmt(expires)}"
        # если уже в канале, ссылка не нужна
        if not await self.is_member(user_id):
            link = await self.make_invite(user_id)
            hours = int(self.invite_ttl.total_seconds() // 3600)
            text += f"\n\nВот твоя личная ссылка в канал, она работает {hours} ч:\n{link}"
        await self.bot.send_message(user_id, text)

    async def on_join_request(self, user_id: int, link: str | None = None) -> bool:
        if await self.is_active(user_id):
            await self.bot.approve_chat_join_request(self.channel_id, user_id)
            # ссылка своё отработала, отзываю, чтобы её не пустили по рукам
            if link and await self.db.use_invite(link):
                try:
                    await self.bot.revoke_chat_invite_link(self.channel_id, link)
                except TelegramAPIError as e:
                    log.info("не смог отозвать ссылку: %s", e)
            return True
        await self.bot.decline_chat_join_request(self.channel_id, user_id)
        try:
            await self.bot.send_message(user_id, "Подписки нет или она закончилась. Оформить можно тут: /start")
        except TelegramAPIError as e:
            log.info("не смог написать %s: %s", user_id, e)
        return False

    async def _notify(self, user_id: int, text: str, **kwargs):
        try:
            await self.bot.send_message(user_id, text, **kwargs)
        except TelegramAPIError as e:
            log.info("не смог написать %s: %s", user_id, e)

    async def send_reminders(self):
        now = self.now()
        # отмечаю до отправки: лучше одно потерянное напоминание, чем два одинаковых
        # сначала за сутки, тогда напоминание за 3 дня уже не нужно
        for user_id in await self.db.due_reminders("reminded_1d", now, now + timedelta(days=1)):
            await self.db.mark_reminded(user_id, "reminded_1d", "reminded_3d")
            expires = await self.db.get_expiry(user_id)
            await self._notify(user_id, f"Подписка закончится меньше чем через сутки, {self.fmt(expires)}. "
                                        f"Продлить?", reply_markup=renew_kb())
        for user_id in await self.db.due_reminders("reminded_3d", now, now + timedelta(days=3)):
            await self.db.mark_reminded(user_id, "reminded_3d")
            expires = await self.db.get_expiry(user_id)
            await self._notify(user_id, f"Подписка закончится через 3 дня, {self.fmt(expires)}. Продлить?",
                               reply_markup=renew_kb())

    async def kick(self, user_id: int) -> str:
        member = await self.bot.get_chat_member(self.channel_id, user_id)
        if member.status in ADMINS:
            return "admin"
        if member.status not in IN_CHANNEL and not (member.status == "restricted" and member.is_member):
            return "absent"
        # бан и сразу разбан: из канала вылетает, но после оплаты сможет вернуться
        await self.bot.ban_chat_member(self.channel_id, user_id)
        await self.bot.unban_chat_member(self.channel_id, user_id, only_if_banned=True)
        return "kicked"

    async def expire_subscriptions(self):
        for user_id in await self.db.expired_users(self.now()):
            await self.db.mark_expired(user_id)
            try:
                status = await self.kick(user_id)
            except TelegramAPIError as e:
                log.warning("не смог убрать %s из канала: %s", user_id, e)
                status = "error"
            if status != "admin":
                await self._notify(user_id, "Подписка закончилась, доступ к каналу закрыт. Продлить?",
                                   reply_markup=renew_kb())

    async def tick(self):
        await self.send_reminders()
        await self.expire_subscriptions()

    async def create_crypto_invoice(self, user_id: int, months: int) -> tuple[int, str]:
        price = self.settings.prices("crypto")[months]
        amount = f"{price:g}"
        asset = self.settings.crypto_asset
        invoice = await self.crypto.create_invoice(
            asset, amount, f"Подписка на {plan_title(months)}", payload=f"{user_id}:{months}",
        )
        await self.db.add_crypto_invoice(invoice["invoice_id"], user_id, months, asset, amount, self.now())
        return invoice["invoice_id"], invoice["bot_invoice_url"]

    async def check_crypto(self, only: int | None = None):
        rows = await self.db.active_crypto_invoices()
        if only is not None:
            rows = [r for r in rows if r["invoice_id"] == only]
        if not rows or self.crypto is None:
            return
        by_id = {r["invoice_id"]: r for r in rows}
        for item in await self.crypto.get_invoices(list(by_id)):
            row = by_id.get(item["invoice_id"])
            if row is None:
                continue
            if item["status"] == "paid":
                # сначала платёж, потом статус: если упадём посередине, повтор просто не пройдёт
                expires = await self.pay(row["user_id"], "crypto", row["asset"], float(row["amount"]),
                                         row["months"] * DAYS_IN_MONTH, f"crypto:{row['invoice_id']}")
                await self.db.set_crypto_status(row["invoice_id"], "paid")
                if expires:
                    try:
                        await self.grant_access(row["user_id"], expires)
                    except TelegramAPIError as e:
                        log.warning("оплата крипты прошла, но написать %s не вышло: %s", row["user_id"], e)
            elif item["status"] == "expired":
                await self.db.set_crypto_status(row["invoice_id"], "expired")

    # дальше всё для админки

    async def give(self, user_id: int, days: int) -> datetime:
        async with self._lock:
            await self.db.add_payment(user_id, "manual", "-", 0, days, None, self.now())
            expires = await self._extend(user_id, days)
        try:
            await self.grant_access(user_id, expires, intro="Тебе выдали доступ к каналу.")
        except TelegramAPIError as e:
            log.info("не смог написать %s: %s", user_id, e)
        return expires

    async def _close(self, user_id: int, text: str):
        await self.db.set_expiry(user_id, self.now())
        await self.db.mark_expired(user_id)
        try:
            await self.kick(user_id)
        except TelegramAPIError as e:
            log.warning("не смог убрать %s из канала: %s", user_id, e)
        await self._notify(user_id, text)

    async def revoke(self, user_id: int) -> bool:
        if not await self.is_active(user_id):
            return False
        await self._close(user_id, "Доступ к каналу закрыт")
        return True

    async def refund(self, user_id: int) -> int | None:
        """Возвращает звёзды за последнюю оплату и срезает её дни. Отдаёт сумму или None."""
        async with self._lock:
            payment = await self.db.last_star_payment(user_id)
            if payment is None:
                return None
            await self.bot.refund_star_payment(user_id, payment["charge_id"])
            await self.db.mark_refunded(payment["id"])
            expires = await self.db.get_expiry(user_id)
            new_expires = expires - timedelta(days=payment["days"]) if expires else self.now()
            if new_expires > self.now():
                await self.db.set_expiry(user_id, new_expires)
                await self._notify(user_id, f"Звёзды вернули, подписка теперь до {self.fmt(new_expires)}")
            else:
                await self._close(user_id, "Звёзды вернули, доступ к каналу закрыт")
            return int(payment["amount"])

    async def stats(self) -> tuple[int, dict[str, float]]:
        return await self.db.count_active(self.now()), await self.db.revenue()
