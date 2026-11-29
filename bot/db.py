from datetime import datetime, timezone

import aiosqlite

FMT = "%Y-%m-%d %H:%M:%S"

SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
    user_id INTEGER PRIMARY KEY,
    expires_at TEXT NOT NULL,
    reminded_3d INTEGER NOT NULL DEFAULT 0,
    reminded_1d INTEGER NOT NULL DEFAULT 0,
    expired INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    method TEXT NOT NULL,
    currency TEXT NOT NULL,
    amount REAL NOT NULL,
    days INTEGER NOT NULL,
    charge_id TEXT UNIQUE,
    refunded INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (
    link TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS crypto_invoices (
    invoice_id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    months INTEGER NOT NULL,
    asset TEXT NOT NULL,
    amount TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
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
            "ON CONFLICT(user_id) DO UPDATE SET expires_at = excluded.expires_at, reminded_3d = 0, reminded_1d = 0, "
            "expired = 0",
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

    async def due_reminders(self, flag: str, now: datetime, until: datetime) -> list[int]:
        # flag - reminded_3d или reminded_1d, снаружи не приходит
        cur = await self.conn.execute(
            f"SELECT user_id FROM subscriptions WHERE {flag} = 0 AND expires_at > ? AND expires_at <= ?",
            (to_db(now), to_db(until)),
        )
        return [row["user_id"] for row in await cur.fetchall()]

    async def mark_reminded(self, user_id: int, *flags: str):
        sets = ", ".join(f"{f} = 1" for f in flags)
        await self.conn.execute(f"UPDATE subscriptions SET {sets} WHERE user_id = ?", (user_id,))
        await self.conn.commit()

    async def expired_users(self, now: datetime) -> list[int]:
        cur = await self.conn.execute(
            "SELECT user_id FROM subscriptions WHERE expired = 0 AND expires_at <= ?", (to_db(now),)
        )
        return [row["user_id"] for row in await cur.fetchall()]

    async def mark_expired(self, user_id: int):
        await self.conn.execute("UPDATE subscriptions SET expired = 1 WHERE user_id = ?", (user_id,))
        await self.conn.commit()

    async def count_active(self, now: datetime) -> int:
        cur = await self.conn.execute("SELECT COUNT(*) FROM subscriptions WHERE expires_at > ?", (to_db(now),))
        return (await cur.fetchone())[0]

    async def revenue(self) -> dict[str, float]:
        cur = await self.conn.execute(
            "SELECT currency, SUM(amount) AS total FROM payments WHERE method != 'manual' AND refunded = 0 "
            "GROUP BY currency"
        )
        return {row["currency"]: row["total"] for row in await cur.fetchall()}

    async def last_star_payment(self, user_id: int) -> aiosqlite.Row | None:
        cur = await self.conn.execute(
            "SELECT * FROM payments WHERE user_id = ? AND method = 'stars' AND refunded = 0 ORDER BY id DESC LIMIT 1",
            (user_id,),
        )
        return await cur.fetchone()

    async def mark_refunded(self, payment_id: int):
        await self.conn.execute("UPDATE payments SET refunded = 1 WHERE id = ?", (payment_id,))
        await self.conn.commit()

    async def add_crypto_invoice(self, invoice_id: int, user_id: int, months: int, asset: str, amount: str,
                                 now: datetime):
        await self.conn.execute(
            "INSERT OR IGNORE INTO crypto_invoices (invoice_id, user_id, months, asset, amount, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (invoice_id, user_id, months, asset, amount, to_db(now)),
        )
        await self.conn.commit()

    async def active_crypto_invoices(self) -> list[aiosqlite.Row]:
        cur = await self.conn.execute("SELECT * FROM crypto_invoices WHERE status = 'active'")
        return list(await cur.fetchall())

    async def get_crypto_invoice(self, invoice_id: int) -> aiosqlite.Row | None:
        cur = await self.conn.execute("SELECT * FROM crypto_invoices WHERE invoice_id = ?", (invoice_id,))
        return await cur.fetchone()

    async def set_crypto_status(self, invoice_id: int, status: str):
        await self.conn.execute("UPDATE crypto_invoices SET status = ? WHERE invoice_id = ?", (status, invoice_id))
        await self.conn.commit()
