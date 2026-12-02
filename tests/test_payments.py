import pytest

from bot.handlers.pay import check_payload, invoice_amount
from tests.conftest import make_settings


@pytest.fixture
def full():
    return make_settings(payments_provider_token="test", prices_rub="1:299,3:799.5",
                         crypto_pay_token="test", prices_crypto="1:3")


def test_methods_hidden_without_tokens():
    plain = make_settings(prices_rub="1:299", prices_crypto="1:3")
    assert plain.methods_for(1) == ["stars"]


def test_methods_with_tokens(full):
    assert full.methods_for(1) == ["stars", "rub", "crypto"]
    assert full.methods_for(3) == ["stars", "rub"]
    assert full.methods_for(5) == []


def test_amounts(full):
    assert invoice_amount(full, "stars", 1) == 250
    assert invoice_amount(full, "rub", 3) == 79950


@pytest.mark.parametrize("payload, currency, total, ok", [
    ("sub:stars:1", "XTR", 250, True),
    ("sub:rub:3", "RUB", 79950, True),
    ("sub:stars:1", "XTR", 1, False),     # цену подменили
    ("sub:rub:1", "XTR", 250, False),     # валюта не та
    ("sub:stars:5", "XTR", 250, False),   # нет тарифа
    ("garbage", "XTR", 250, False),
])
def test_check_payload(full, payload, currency, total, ok):
    assert (check_payload(full, payload, currency, total) is not None) == ok


async def test_crypto_paid_once(svc, bot):
    invoice_id, url = await svc.create_crypto_invoice(10, 1)
    assert url.startswith("https://t.me/CryptoBot")
    await svc.check_crypto()
    assert not await svc.is_active(10)

    svc.crypto.status[invoice_id] = "paid"
    await svc.check_crypto()
    await svc.check_crypto()
    assert await svc.is_active(10)
    assert await svc.stats() == (1, {"USDT": 3})
    assert len(bot.called("create_chat_invite_link")) == 1


async def test_crypto_duplicate_charge_ignored(svc, db):
    invoice_id, _ = await svc.create_crypto_invoice(10, 1)
    # как будто упали между зачислением и сменой статуса
    await svc.pay(10, "crypto", "USDT", 3, 30, f"crypto:{invoice_id}")
    svc.crypto.status[invoice_id] = "paid"
    await svc.check_crypto()
    assert (await db.get_crypto_invoice(invoice_id))["status"] == "paid"
    assert await svc.stats() == (1, {"USDT": 3})


async def test_crypto_expired(svc, db):
    invoice_id, _ = await svc.create_crypto_invoice(10, 3)
    svc.crypto.status[invoice_id] = "expired"
    await svc.check_crypto()
    assert (await db.get_crypto_invoice(invoice_id))["status"] == "expired"
    assert not await svc.is_active(10)
