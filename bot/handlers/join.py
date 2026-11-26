from aiogram import Router
from aiogram.types import ChatJoinRequest

from bot.subs import SubscriptionService

router = Router()


@router.chat_join_request()
async def join_request(request: ChatJoinRequest, svc: SubscriptionService):
    if request.chat.id != svc.channel_id:
        return
    link = request.invite_link.invite_link if request.invite_link else None
    await svc.on_join_request(request.from_user.id, link)
