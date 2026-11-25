import asyncio
from datetime import datetime, timedelta, timezone

from bot.db import Database


class SubscriptionService:
    def __init__(self, db: Database):
        self.db = db
        self._lock = asyncio.Lock()

    def now(self) -> datetime:
        return datetime.now(timezone.utc)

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
            expires = self.now() + timedelta(days=days)
            await self.db.set_expiry(user_id, expires)
            return expires
