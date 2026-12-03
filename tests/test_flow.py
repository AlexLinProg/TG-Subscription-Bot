"""Прогон настоящих апдейтов через диспетчер, вместо сети фейковая сессия."""
from datetime import datetime, timezone

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (AnswerPreCheckoutQuery, ApproveChatJoinRequest, CreateChatInviteLink,
                             DeclineChatJoinRequest, GetChatMember, SendMessage)
from aiogram.types import Chat, ChatInviteLink, ChatMemberLeft, Message, Update, User

from bot.main import build_dispatcher
from bot.subs import SubscriptionService
from tests.conftest import CHANNEL

DP = build_dispatcher()  # роутеры цепляются к диспетчеру один раз
USER = {"id": 10, "is_bot": False, "first_name": "Вася"}
ADMIN = {"id": 1, "is_bot": False, "first_name": "Админ"}


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.requests = []

    async def make_request(self, bot, method, timeout=None):
        self.requests.append(method)
        if isinstance(method, GetChatMember):
            return ChatMemberLeft(user=User(id=method.user_id, is_bot=False, first_name="x"))
        if isinstance(method, CreateChatInviteLink):
            return ChatInviteLink(invite_link="https://t.me/+fresh", creator=User(id=99, is_bot=True, first_name="b"),
                                  creates_join_request=True, is_primary=False, is_revoked=False)
        if isinstance(method, SendMessage):
            return Message(message_id=1, date=datetime.now(timezone.utc),
                           chat=Chat(id=method.chat_id, type="private"), text=method.text)
        return True

    async def stream_content(self, *args, **kwargs):
        raise NotImplementedError

    async def close(self):
        pass

    def sent(self, kind):
        return [r for r in self.requests if isinstance(r, kind)]


@pytest.fixture
def tg(db, settings, clock):
    session = FakeSession()
    bot = Bot("123:test", session=session)
    svc = SubscriptionService(db, bot, settings)
    svc.now = clock

    async def feed(**update):
        await DP.feed_update(bot, Update(update_id=1, **update), svc=svc, settings=settings)

    return session, svc, feed


def message(text=None, user=USER, **extra):
    return {"message_id": 5, "date": 0, "chat": {"id": user["id"], "type": "private"}, "from": user,
            "text": text, **extra}


def payment(charge_id="charge-1", payload="sub:stars:1", total=250):
    return message(successful_payment={"currency": "XTR", "total_amount": total, "invoice_payload": payload,
                                       "telegram_payment_charge_id": charge_id,
                                       "provider_payment_charge_id": ""})


async def test_successful_payment_twice(tg):
    session, svc, feed = tg
    await feed(message=payment())
    await feed(message=payment())
    assert await svc.is_active(10)
    texts = [m.text for m in session.sent(SendMessage)]
    assert "https://t.me/+fresh" in texts[0]
    assert texts[1] == "Этот платёж уже учтён"
    assert (await svc.stats())[1] == {"XTR": 250}


async def test_pre_checkout_wrong_price(tg):
    session, svc, feed = tg
    query = {"id": "q1", "from": USER, "currency": "XTR", "total_amount": 1, "invoice_payload": "sub:stars:1"}
    await feed(pre_checkout_query=query)
    answer = session.sent(AnswerPreCheckoutQuery)[0]
    assert answer.ok is False

    await feed(pre_checkout_query={**query, "total_amount": 250})
    assert session.sent(AnswerPreCheckoutQuery)[1].ok is True


async def test_give_only_for_admin(tg):
    session, svc, feed = tg
    await feed(message=message("/give 10 5", user=USER))
    assert not await svc.is_active(10)
    await feed(message=message("/give 10 5", user=ADMIN))
    assert await svc.is_active(10)


async def test_join_request_update(tg):
    session, svc, feed = tg
    request = {"chat": {"id": CHANNEL, "type": "channel", "title": "test"}, "from": USER, "user_chat_id": 10,
               "date": 0, "invite_link": {"invite_link": "https://t.me/+fresh", "creator": ADMIN | {"is_bot": True},
                                          "creates_join_request": True, "is_primary": False, "is_revoked": False}}
    await feed(chat_join_request=request)
    assert session.sent(DeclineChatJoinRequest)
    await feed(message=payment())
    await feed(chat_join_request=request)
    assert session.sent(ApproveChatJoinRequest)
