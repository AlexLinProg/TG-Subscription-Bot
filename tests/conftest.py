from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from bot.config import Settings
from bot.db import Database
from bot.subs import SubscriptionService

CHANNEL = -1001000000000
START = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


class FakeBot:
    """Вместо настоящего бота: запоминает вызовы, участников канала держит в словаре."""

    def __init__(self):
        self.calls = []
        self.members = {}
        self._links = 0

    def __getattr__(self, name):
        async def method(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            if name == "create_chat_invite_link":
                self._links += 1
                return SimpleNamespace(invite_link=f"https://t.me/+link{self._links}")
            if name == "get_chat_member":
                return SimpleNamespace(status=self.members.get(args[1], "left"), is_member=False)
            return True
        return method

    def called(self, name: str) -> list:
        return [c for c in self.calls if c[0] == name]

    def texts(self, user_id: int) -> list[str]:
        return [c[1][1] for c in self.called("send_message") if c[1][0] == user_id]


class FakeCrypto:
    def __init__(self):
        self.status = {}
        self._next = 100

    async def create_invoice(self, asset, amount, description, payload, expires_in=3600):
        self._next += 1
        self.status[self._next] = "active"
        return {"invoice_id": self._next, "bot_invoice_url": f"https://t.me/CryptoBot?start=IV{self._next}"}

    async def get_invoices(self, invoice_ids):
        return [{"invoice_id": i, "status": self.status[i]} for i in invoice_ids if i in self.status]


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def shift(self, **kwargs):
        self.now += timedelta(**kwargs)


def make_settings(**kwargs) -> Settings:
    return Settings(_env_file=None, bot_token="123:test", channel_id=CHANNEL, admin_ids="1", **kwargs)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def bot():
    return FakeBot()


@pytest.fixture
async def db(tmp_path):
    database = Database(str(tmp_path / "test.db"))
    await database.connect()
    yield database
    await database.close()


@pytest.fixture
def settings():
    return make_settings(crypto_pay_token="test", prices_crypto="1:3,3:8")


@pytest.fixture
def svc(db, bot, settings, clock):
    service = SubscriptionService(db, bot, settings, FakeCrypto())
    service.now = clock
    return service
