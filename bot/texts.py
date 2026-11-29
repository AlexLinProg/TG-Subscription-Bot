from datetime import datetime
from zoneinfo import ZoneInfo


def fmt_date(dt: datetime, tz: ZoneInfo) -> str:
    return dt.astimezone(tz).strftime("%d.%m.%Y %H:%M")
