from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Moscow")

CHANNEL_TITLE = "Закрытый канал"
ABOUT = "Тут посты, которых нет в открытом доступе. Доступ по подписке, выбери срок:"


def fmt_date(dt: datetime) -> str:
    return dt.astimezone(TZ).strftime("%d.%m.%Y %H:%M")
