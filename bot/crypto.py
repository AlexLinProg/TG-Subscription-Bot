import aiohttp


class CryptoPayError(Exception):
    pass


class CryptoPay:
    """Минимальный клиент Crypto Pay API (@CryptoBot). Вебхук не нужен, статус проверяю сам."""

    def __init__(self, token: str, testnet: bool = False):
        self.token = token
        self.base = "https://testnet-pay.crypt.bot/api/" if testnet else "https://pay.crypt.bot/api/"

    async def _call(self, method: str, **params):
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(self.base + method, json=params,
                                    headers={"Crypto-Pay-API-Token": self.token}) as resp:
                data = await resp.json(content_type=None)
        if not data.get("ok"):
            raise CryptoPayError(str(data.get("error")))
        return data["result"]

    async def create_invoice(self, asset: str, amount: str, description: str, payload: str,
                             expires_in: int = 3600) -> dict:
        return await self._call("createInvoice", asset=asset, amount=amount, description=description,
                                payload=payload, expires_in=expires_in)

    async def get_invoices(self, invoice_ids: list[int]) -> list[dict]:
        result = await self._call("getInvoices", invoice_ids=",".join(map(str, invoice_ids)))
        return result.get("items", [])
