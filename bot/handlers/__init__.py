from aiogram import Dispatcher

from bot.handlers.devices import router as devices_router
from bot.handlers.exports import router as exports_router
from bot.handlers.inventory import router as inventory_router
from bot.handlers.media_and_logs import router as media_router
from bot.handlers.start import router as start_router


def register_routers(dp: Dispatcher) -> None:
    dp.include_router(start_router)
    dp.include_router(devices_router)
    dp.include_router(media_router)
    dp.include_router(inventory_router)
    dp.include_router(exports_router)
