from tests.conftest import CHANNEL


async def test_paid_user_gets_link_and_approved(svc, bot):
    expires = await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    await svc.grant_access(10, expires)
    link_call = bot.called("create_chat_invite_link")[0]
    assert link_call[2]["creates_join_request"] is True
    link = "https://t.me/+link1"
    assert link in bot.texts(10)[0]

    assert await svc.on_join_request(10, link) is True
    assert bot.called("approve_chat_join_request") == [("approve_chat_join_request", (CHANNEL, 10), {})]
    assert bot.called("revoke_chat_invite_link") == [("revoke_chat_invite_link", (CHANNEL, link), {})]


async def test_link_revoked_only_once(svc, bot):
    expires = await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    await svc.grant_access(10, expires)
    await svc.on_join_request(10, "https://t.me/+link1")
    await svc.on_join_request(10, "https://t.me/+link1")
    assert len(bot.called("revoke_chat_invite_link")) == 1


async def test_without_subscription_declined(svc, bot):
    assert await svc.on_join_request(20, "https://t.me/+someone_else") is False
    assert bot.called("decline_chat_join_request") == [("decline_chat_join_request", (CHANNEL, 20), {})]
    assert bot.called("approve_chat_join_request") == []
    assert "/start" in bot.texts(20)[0]


async def test_expired_declined(svc, bot, clock):
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    clock.shift(days=31)
    assert await svc.on_join_request(10) is False


async def test_member_renewal_without_link(svc, bot):
    bot.members[10] = "member"
    expires = await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    await svc.grant_access(10, expires)
    assert bot.called("create_chat_invite_link") == []
    assert "ссылка" not in bot.texts(10)[0]


async def test_give_and_revoke(svc, bot):
    await svc.give(30, 7)
    assert await svc.is_active(30)
    bot.members[30] = "member"
    assert await svc.revoke(30) is True
    assert not await svc.is_active(30)
    assert len(bot.called("ban_chat_member")) == 1
    assert await svc.revoke(30) is False
    # ручная выдача не выручка
    assert (await svc.stats())[1] == {}


async def test_refund_last_star_payment(svc, bot, clock):
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    await svc.pay(10, "stars", "XTR", 450, 60, "ch2")
    assert await svc.refund(10) == 450
    assert bot.called("refund_star_payment")[0][1] == (10, "ch2")
    assert await svc.is_active(10)
    assert await svc.refund(10) == 250
    assert not await svc.is_active(10)
    assert await svc.refund(10) is None
    assert await svc.stats() == (0, {})
