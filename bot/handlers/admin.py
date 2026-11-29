from aiogram import Router
from aiogram.filters import Command, CommandObject, Filter
from aiogram.types import Message

from bot.config import Settings
from bot.subs import SubscriptionService


class IsAdmin(Filter):
    async def __call__(self, message: Message, settings: Settings) -> bool:
        return message.from_user is not None and message.from_user.id in settings.admins


router = Router()
router.message.filter(IsAdmin())


def parse_ints(command: CommandObject, count: int) -> list[int] | None:
    parts = (command.args or "").split()
    if len(parts) != count or not all(p.lstrip("-").isdigit() for p in parts):
        return None
    return [int(p) for p in parts]


@router.message(Command("stats"))
async def stats(message: Message, svc: SubscriptionService):
    active, revenue = await svc.stats()
    lines = [f"Активных подписок: {active}", "", "Выручка:"]
    lines += [f"{currency}: {total:g}" for currency, total in revenue.items()] or ["пока ничего"]
    await message.answer("\n".join(lines))


@router.message(Command("give"))
async def give(message: Message, command: CommandObject, svc: SubscriptionService):
    args = parse_ints(command, 2)
    if not args or args[1] <= 0:
        await message.answer("Так: /give <id> <дни>")
        return
    expires = await svc.give(args[0], args[1])
    await message.answer(f"Готово, у {args[0]} доступ до {svc.fmt(expires)}")


@router.message(Command("revoke"))
async def revoke(message: Message, command: CommandObject, svc: SubscriptionService):
    args = parse_ints(command, 1)
    if not args:
        await message.answer("Так: /revoke <id>")
        return
    if await svc.revoke(args[0]):
        await message.answer(f"Забрал доступ у {args[0]}")
    else:
        await message.answer("У него и так нет активной подписки")
