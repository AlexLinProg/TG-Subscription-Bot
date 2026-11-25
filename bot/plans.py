# срок в месяцах: цена в звёздах
PLANS = {1: 250, 2: 450, 3: 650, 6: 1200, 12: 2200}


def plan_title(months: int) -> str:
    if months == 1:
        return "1 месяц"
    if months in (2, 3, 4):
        return f"{months} месяца"
    return f"{months} месяцев"


# месяц считаю ровно за 30 дней, так проще
DAYS_IN_MONTH = 30
