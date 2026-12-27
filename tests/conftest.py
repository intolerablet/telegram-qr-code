from __future__ import annotations

from pathlib import Path

import pytest
import pytest_asyncio

from bot.db import InventoryRepository, init_db, seed_employees


@pytest_asyncio.fixture
async def repo(tmp_path: Path) -> InventoryRepository:
    db_path = tmp_path / "test_inventory.db"
    await init_db(db_path)
    repository = InventoryRepository(db_path)
    await seed_employees(repository)
    return repository
