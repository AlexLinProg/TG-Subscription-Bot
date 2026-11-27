import asyncio
import logging

log = logging.getLogger(__name__)


async def every(seconds: float, job):
    """Свой маленький планировщик: крутит задачу по кругу, ошибки только пишет в лог."""
    while True:
        try:
            await job()
        except Exception:
            log.exception("фоновая задача %s упала", getattr(job, "__name__", job))
        await asyncio.sleep(seconds)
