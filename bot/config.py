from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict

from bot.plans import METHODS, parse_prices


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str
    channel_id: int
    channel_title: str = "Закрытый канал"
    channel_about: str = "Тут посты, которых нет в открытом доступе."
    # id админов бота через запятую
    admin_ids: str = ""

    # срок в месяцах: цена. звёзды есть всегда, остальное по желанию
    prices_stars: str = "1:250,2:450,3:650,6:1200,12:2200"
    prices_rub: str = ""
    # токен провайдера из BotFather (ЮKassa), без него рубли не показываю
    payments_provider_token: str = ""
    # крипта через @CryptoBot - Crypto Pay - Create App
    crypto_pay_token: str = ""
    crypto_testnet: bool = False
    crypto_asset: str = "USDT"
    prices_crypto: str = ""

    db_path: str = "subs.db"
    check_interval_min: int = 10
    invite_ttl_hours: int = 24
    timezone: str = "Europe/Moscow"
    # если телега у сервера не открывается: http://user:pass@host:port или socks5://...
    proxy_url: str = ""

    @property
    def stars_prices(self) -> dict[int, int]:
        return {m: int(p) for m, p in parse_prices(self.prices_stars).items()}

    def prices(self, method: str) -> dict[int, float]:
        if method == "stars":
            return self.stars_prices
        if method == "rub" and self.payments_provider_token:
            return parse_prices(self.prices_rub)
        if method == "crypto" and self.crypto_pay_token:
            return parse_prices(self.prices_crypto)
        return {}

    def methods_for(self, months: int) -> list[str]:
        return [m for m in METHODS if months in self.prices(m)]

    @property
    def admins(self) -> set[int]:
        return {int(x) for x in self.admin_ids.replace(" ", "").split(",") if x}

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)
