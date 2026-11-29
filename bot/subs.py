import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from bot.config import Settings
from bot.db import Database
from bot.keyboards import renew_kb
from bot.texts import fmt_date

log = logging.getLogger(__name__)

IN_CHANNEL = {"member", "administrator", "creator"}
ADMINS = {"administrator", "creator"}


class SubscriptionService:
    def __init__(self, db: Database, bot: Bot, settings: Settings):
        self.db = db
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

    async def grant_access(self, user_id: int, expires: datetime):
        if await self.is_member(user_id):
            # уже в канале, ссылка не нужна
            await self.bot.send_message(user_id, f"Оплата прошла, спасибо! Подписка активна до {self.fmt(expires)}")
            return
        link = await self.make_invite(user_id)
        hours = int(self.invite_ttl.total_seconds() // 3600)
        await self.bot.send_message(
            user_id,
            f"Оплата прошла, спасибо! Подписка активна до {self.fmt(expires)}\n\n"
            f"Вот твоя личная ссылка в канал, она работает {hours} ч:\n{link}",
        )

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
