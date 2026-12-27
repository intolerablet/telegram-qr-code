from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from bot.config import load_config
from bot.db import InventoryRepository, init_db, seed_demo_data, seed_employees
from bot.handlers import register_routers


logger = logging.getLogger(__name__)


async def run_bot() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    config = load_config(require_token=True)
    await init_db(config.db_path)

    repo = InventoryRepository(config.db_path)
    emp_count = await seed_employees(repo)
    logger.info("База данных инициализирована (%s). Сотрудников: %d", config.db_path, emp_count)

    if config.auto_seed_demo:
        seeded = await seed_demo_data(repo)
        if seeded:
            logger.info("Добавлены демонстрационные устройства: %d шт.", seeded)

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    me = await bot.get_me()
    bot_username = me.username or config.bot_username
    logger.info("Бот запущен как @%s", bot_username)

    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Главное меню / открыть карточку по QR"),
            BotCommand(command="menu", description="Открыть главное меню"),
            BotCommand(command="cancel", description="Отменить текущее действие"),
        ]
    )

    dp = Dispatcher(storage=MemoryStorage())
    dp["repo"] = repo
    dp["bot_username"] = bot_username
    register_routers(dp)

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
