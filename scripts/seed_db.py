from __future__ import annotations

import asyncio

from bot.config import load_config
from bot.db import InventoryRepository, init_db, seed_demo_data, seed_employees


async def _run() -> None:
    config = load_config(require_token=False)
    await init_db(config.db_path)

    repo = InventoryRepository(config.db_path)
    emp_count = await seed_employees(repo)
    created_devices = await seed_demo_data(repo)
    total_devices = await repo.count_devices()

    print(f"База данных: {config.db_path.resolve()}")
    print(f"Сотрудников в справочнике: {emp_count}")
    if created_devices:
        print(f"Добавлено тестовых устройств: {created_devices}")
    else:
        print(f"Тестовые устройства уже присутствуют (всего в БД: {total_devices})")

    print("\nСписок оборудования в БД:")
    for dev in await repo.list_devices():
        print(
            f"  - {dev.inventory_number} | {dev.name} {dev.model} | "
            f"{dev.location} | {dev.employee_name}"
        )


if __name__ == "__main__":
    asyncio.run(_run())
