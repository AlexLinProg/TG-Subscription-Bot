from datetime import timedelta

from bot.db import Database
from bot.subs import SubscriptionService
from tests.conftest import START


async def test_first_payment_from_now(svc):
    expires = await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    assert expires == START + timedelta(days=30)
    assert await svc.is_active(10)


async def test_renew_from_current_end(svc, clock):
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    clock.shift(days=10)
    expires = await svc.pay(10, "stars", "XTR", 450, 60, "ch2")
    assert expires == START + timedelta(days=90)


async def test_renew_after_end_from_now(svc, clock):
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    clock.shift(days=45)
    expires = await svc.pay(10, "stars", "XTR", 250, 30, "ch2")
    assert expires == clock.now + timedelta(days=30)


async def test_same_payment_counts_once(svc):
    first = await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    again = await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    assert again is None
    assert await svc.expires_at(10) == first
    assert await svc.stats() == (1, {"XTR": 250})


async def reminders(bot, user_id):
    return [t for t in bot.texts(user_id) if "закончится" in t]


async def test_reminders_exactly_once(svc, bot, clock):
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    for _ in range(4):
        await svc.tick()
    assert await reminders(bot, 10) == []

    clock.shift(days=27, minutes=10)  # осталось чуть меньше 3 дней
    for _ in range(3):
        await svc.tick()
        clock.shift(hours=1)
    texts = await reminders(bot, 10)
    assert len(texts) == 1 and "3 дня" in texts[0]

    clock.now = START + timedelta(days=29, hours=1)
    for _ in range(3):
        await svc.tick()
        clock.shift(minutes=10)
    texts = await reminders(bot, 10)
    assert len(texts) == 2 and "сутки" in texts[1]


async def test_short_subscription_gets_only_last_reminder(svc, bot):
    await svc.pay(10, "manual", "-", 0, 1, None)  # 1 день, сразу попадает в окно «за сутки»
    await svc.tick()
    await svc.tick()
    texts = await reminders(bot, 10)
    assert len(texts) == 1 and "сутки" in texts[0]


async def test_renew_resets_reminders(svc, bot, clock):
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    clock.shift(days=28)
    await svc.tick()
    await svc.pay(10, "stars", "XTR", 250, 30, "ch2")
    await svc.tick()
    assert len(await reminders(bot, 10)) == 1
    clock.shift(days=29)
    await svc.tick()
    assert len(await reminders(bot, 10)) == 2


async def test_expired_user_kicked_once(svc, bot, clock):
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    bot.members[10] = "member"
    clock.shift(days=30, minutes=1)
    await svc.tick()
    await svc.tick()
    assert not await svc.is_active(10)
    assert len(bot.called("ban_chat_member")) == 1
    unban = bot.called("unban_chat_member")
    assert len(unban) == 1 and unban[0][2] == {"only_if_banned": True}
    assert sum("закончилась" in t for t in bot.texts(10)) == 1


async def test_admins_are_not_kicked(svc, bot, clock):
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    await svc.pay(11, "stars", "XTR", 250, 30, "ch2")
    bot.members.update({10: "administrator", 11: "creator"})
    clock.shift(days=31)
    await svc.tick()
    assert bot.called("ban_chat_member") == []
    assert not any("закончилась" in t for t in bot.texts(10) + bot.texts(11))


async def test_nothing_repeats_after_restart(tmp_path, bot, settings, clock):
    path = str(tmp_path / "subs.db")
    db = Database(path)
    await db.connect()
    svc = SubscriptionService(db, bot, settings)
    svc.now = clock
    await svc.pay(10, "stars", "XTR", 250, 30, "ch1")
    bot.members[10] = "member"
    clock.shift(days=28)
    await svc.tick()
    await db.close()

    db = Database(path)
    await db.connect()
    svc = SubscriptionService(db, bot, settings)
    svc.now = clock
    await svc.tick()
    assert len(await reminders(bot, 10)) == 1
    clock.shift(days=3)
    await svc.tick()
    await db.close()

    db = Database(path)
    await db.connect()
    svc = SubscriptionService(db, bot, settings)
    svc.now = clock
    await svc.tick()
    assert len(bot.called("ban_chat_member")) == 1
    await db.close()
