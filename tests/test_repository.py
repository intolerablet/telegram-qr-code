from __future__ import annotations

import pytest

from bot.db import (
    ActiveSessionExistsError,
    DuplicateSerialError,
    InventoryRepository,
    seed_demo_data,
    seed_employees,
)


@pytest.mark.asyncio
async def test_seed_employees_is_idempotent(repo: InventoryRepository) -> None:
    count_first = await seed_employees(repo)
    count_second = await seed_employees(repo)
    assert count_first == 5
    assert count_second == 5


@pytest.mark.asyncio
async def test_create_device_generates_sequential_inventory_numbers(
    repo: InventoryRepository,
) -> None:
    employees = await repo.list_employees()
    d1 = await repo.create_device(
        name="Ноутбук",
        model="ThinkPad E14",
        serial_number="SN-001",
        location="Кабинет 204",
        responsible_employee_id=employees[0].id,
    )
    d2 = await repo.create_device(
        name="Монитор",
        model="Dell P2422H",
        serial_number="SN-002",
        location="Кабинет 205",
        responsible_employee_id=employees[1].id,
    )

    assert d1.inventory_number == "INV-0001"
    assert d2.inventory_number == "INV-0002"
    assert d1.employee_name == employees[0].full_name

    fetched = await repo.get_device_by_inventory_number("inv-0001")
    assert fetched is not None
    assert fetched.id == d1.id


@pytest.mark.asyncio
async def test_duplicate_serial_number_rejected(repo: InventoryRepository) -> None:
    employees = await repo.list_employees()
    await repo.create_device(
        name="Ноутбук",
        model="ThinkPad E14",
        serial_number="SN-DUP-1",
        location="Кабинет 101",
        responsible_employee_id=employees[0].id,
    )

    with pytest.raises(DuplicateSerialError):
        await repo.create_device(
            name="Другой ноутбук",
            model="HP ProBook",
            serial_number="sn-dup-1",
            location="Кабинет 102",
            responsible_employee_id=employees[0].id,
        )


@pytest.mark.asyncio
async def test_update_location_logs_movement_history(repo: InventoryRepository) -> None:
    employees = await repo.list_employees()
    device = await repo.create_device(
        name="Ноутбук",
        model="Lenovo ThinkPad E14",
        serial_number="SN-MOVE-1",
        location="Кабинет 204",
        responsible_employee_id=employees[0].id,
    )

    updated, changed = await repo.update_device_location(
        device.id, "Кабинет 305", changed_by="@tester"
    )
    assert changed is True
    assert updated.location == "Кабинет 305"
    assert updated.movements_count == 1

    updated_same, changed_same = await repo.update_device_location(
        device.id, "Кабинет 305", changed_by="@tester"
    )
    assert changed_same is False
    assert updated_same.movements_count == 1

    movements = await repo.list_movements(device.id)
    assert len(movements) == 1
    assert movements[0].old_location == "Кабинет 204"
    assert movements[0].new_location == "Кабинет 305"
    assert movements[0].changed_by == "@tester"


@pytest.mark.asyncio
async def test_cyrillic_case_insensitive_search(repo: InventoryRepository) -> None:
    await seed_demo_data(repo)

    results_laptop = await repo.search_devices("ноутбук")
    assert len(results_laptop) == 2

    results_room = await repo.search_devices("кабинет 204")
    assert len(results_room) == 2

    results_inv = await repo.search_devices("inv-0001")
    assert len(results_inv) == 1
    assert results_inv[0].model == "Lenovo ThinkPad E14"


@pytest.mark.asyncio
async def test_photos_and_repairs_update_device_status(repo: InventoryRepository) -> None:
    employees = await repo.list_employees()
    device = await repo.create_device(
        name="МФУ",
        model="HP M428",
        serial_number="SN-REP-1",
        location="Кабинет 105",
        responsible_employee_id=employees[1].id,
    )

    photo = await repo.add_photo(device.id, "AgACAgIAAxkBAAIB", "@tester", "Вид спереди")
    assert photo.caption == "Вид спереди"
    assert len(await repo.list_photos(device.id)) == 1

    repair = await repo.add_repair(device.id, "Не захватывает бумагу", "@tester", cost=2500.0)
    assert repair.status == "open"

    in_repair_dev = await repo.get_device_by_id(device.id)
    assert in_repair_dev is not None
    assert in_repair_dev.status == "in_repair"
    assert in_repair_dev.open_repairs_count == 1

    completed = await repo.complete_repair(repair.id)
    assert completed.status == "completed"
    assert completed.completed_at is not None

    restored_dev = await repo.get_device_by_id(device.id)
    assert restored_dev is not None
    assert restored_dev.status == "active"
    assert restored_dev.open_repairs_count == 0


@pytest.mark.asyncio
async def test_inventory_session_lifecycle(repo: InventoryRepository) -> None:
    created_count = await seed_demo_data(repo)
    assert created_count == 6

    devices = await repo.list_devices()
    await repo.update_device_field(devices[-1].id, "status", "written_off")

    session = await repo.start_session("Декабрьская проверка", "@auditor")
    assert session.status == "active"

    with pytest.raises(ActiveSessionExistsError):
        await repo.start_session("Параллельная проверка", "@auditor")

    assert await repo.mark_device_found(session.id, devices[0].id, "@auditor") is True
    assert await repo.mark_device_found(session.id, devices[0].id, "@auditor") is False
    assert await repo.mark_device_found(session.id, devices[1].id, "@auditor") is True

    summary = await repo.get_session_summary(session.id)
    assert summary.total_expected == 5
    assert summary.found_count == 2
    assert summary.missing_count == 3
    assert {d.inventory_number for d in summary.found_devices} == {"INV-0001", "INV-0002"}

    finished = await repo.finish_session(session.id)
    assert finished.session.status == "completed"
    assert finished.session.finished_at is not None
    assert await repo.get_active_session() is None
