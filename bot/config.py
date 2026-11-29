from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict

from bot.plans import parse_prices


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str
    channel_id: int
    channel_title: str = "Закрытый канал"
    channel_about: str = "Тут посты, которых нет в открытом доступе."
    # id админов бота через запятую
    admin_ids: str = ""

    # срок в месяцах: цена в звёздах
    prices_stars: str = "1:250,2:450,3:650,6:1200,12:2200"

    db_path: str = "subs.db"
    check_interval_min: int = 10
    invite_ttl_hours: int = 24
    timezone: str = "Europe/Moscow"

    @property
    def stars_prices(self) -> dict[int, int]:
        return {m: int(p) for m, p in parse_prices(self.prices_stars).items()}

    @property
    def admins(self) -> set[int]:
        return {int(x) for x in self.admin_ids.replace(" ", "").split(",") if x}

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)
