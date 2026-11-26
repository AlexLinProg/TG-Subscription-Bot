from datetime import datetime, timezone

import aiosqlite

FMT = "%Y-%m-%d %H:%M:%S"

SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
    user_id INTEGER PRIMARY KEY,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    method TEXT NOT NULL,
    currency TEXT NOT NULL,
    amount REAL NOT NULL,
    days INTEGER NOT NULL,
    charge_id TEXT UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (
    link TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);
"""


# в базе всё время в UTC
def to_db(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(FMT)


def from_db(value: str) -> datetime:
    return datetime.strptime(value, FMT).replace(tzinfo=timezone.utc)


class Database:
    def __init__(self, path: str):
        self.path = path
        self.conn: aiosqlite.Connection | None = None

    async def connect(self):
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.executescript(SCHEMA)
        await self.conn.commit()

    async def close(self):
        if self.conn:
            await self.conn.close()

    async def get_expiry(self, user_id: int) -> datetime | None:
        cur = await self.conn.execute("SELECT expires_at FROM subscriptions WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return from_db(row["expires_at"]) if row else None

    async def set_expiry(self, user_id: int, expires_at: datetime):
        await self.conn.execute(
            "INSERT INTO subscriptions (user_id, expires_at) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET expires_at = excluded.expires_at",
            (user_id, to_db(expires_at)),
        )
        await self.conn.commit()

    async def add_payment(self, user_id: int, method: str, currency: str, amount: float, days: int,
                          charge_id: str | None, now: datetime) -> bool:
        # charge_id уникальный, повторный платёж просто не вставится
        cur = await self.conn.execute(
            "INSERT OR IGNORE INTO payments (user_id, method, currency, amount, days, charge_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, method, currency, amount, days, charge_id, to_db(now)),
        )
        await self.conn.commit()
        return cur.rowcount == 1

    async def add_invite(self, link: str, user_id: int, expires_at: datetime):
        await self.conn.execute(
            "INSERT OR REPLACE INTO invites (link, user_id, expires_at) VALUES (?, ?, ?)",
            (link, user_id, to_db(expires_at)),
        )
        await self.conn.commit()

    async def use_invite(self, link: str) -> bool:
        cur = await self.conn.execute("UPDATE invites SET used = 1 WHERE link = ? AND used = 0", (link,))
        await self.conn.commit()
        return cur.rowcount == 1
