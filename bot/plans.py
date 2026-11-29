# месяц считаю ровно за 30 дней, так проще
DAYS_IN_MONTH = 30

METHODS = {"stars": "Звёзды ⭐", "rub": "Картой, рубли", "crypto": "Криптой через CryptoBot"}


def parse_prices(raw: str) -> dict[int, float]:
    """'1:250, 3:650' -> {1: 250.0, 3: 650.0}"""
    prices = {}
    for part in raw.replace(" ", "").split(","):
        if not part:
            continue
        months, price = part.split(":")
        prices[int(months)] = float(price)
    return dict(sorted(prices.items()))


def plan_title(months: int) -> str:
    if months == 1:
        return "1 месяц"
    if months in (2, 3, 4):
        return f"{months} месяца"
    return f"{months} месяцев"
