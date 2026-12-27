from __future__ import annotations

import pytest
from aiogram import Dispatcher

from bot.db import InventoryRepository, seed_demo_data
from bot.handlers import register_routers
from bot.handlers.common import format_device_card
from bot.keyboards import (
    DeviceCB,
    DeviceListCB,
    EditFieldCB,
    EmployeePickCB,
    MenuCB,
    RepairCB,
    SessionCB,
    SessionMarkCB,
    StatusPickCB,
    device_card_kb,
    main_menu_kb,
)


def test_register_routers_succeeds() -> None:
    dp = Dispatcher()
    register_routers(dp)
    assert len(dp.sub_routers) == 5


def test_callback_data_fits_telegram_64_byte_limit() -> None:
    samples = [
        MenuCB(action="export_excel").pack(),
        DeviceListCB(page=999).pack(),
        DeviceCB(action="mark_found", device_id=999999).pack(),
        EditFieldCB(device_id=999999, field="serial_number").pack(),
        EmployeePickCB(mode="register", employee_id=999, device_id=999999).pack(),
        StatusPickCB(device_id=999999, status="written_off").pack(),
        RepairCB(action="complete", repair_id=999999, device_id=999999).pack(),
        SessionCB(action="dashboard", session_id=999999).pack(),
        SessionMarkCB(session_id=999999, device_id=999999).pack(),
    ]
    for packed in samples:
        assert len(packed.encode("utf-8")) <= 64, f"Callback слишком длинный: {packed}"


@pytest.mark.asyncio
async def test_format_device_card_escapes_html_and_shows_session_state(
    repo: InventoryRepository,
) -> None:
    await seed_demo_data(repo)
    employees = await repo.list_employees()
    special = await repo.create_device(
        name="Ноутбук <Тест> & Co",
        model="ThinkPad",
        serial_number="SN-HTML-1",
        location="Кабинет 204",
        responsible_employee_id=employees[0].id,
    )
    session = await repo.start_session("Проверка <Q4>", "@auditor")

    card_not_found = format_device_card(special, active_session=session, found_in_session=False)
    assert "&lt;Тест&gt; &amp; Co" in card_not_found
    assert "ещё не отмечено" in card_not_found

    kb_not_found = device_card_kb(special, active_session=session, found_in_session=False)
    flat_texts = [btn.text for row in kb_not_found.inline_keyboard for btn in row]
    assert "✅ Отметить найденным в сессии" in flat_texts

    card_found = format_device_card(special, active_session=session, found_in_session=True)
    assert "найдено" in card_found

    menu = main_menu_kb(has_active_session=True)
    menu_texts = [btn.text for row in menu.inline_keyboard for btn in row]
    assert any("идёт проверка" in t for t in menu_texts)
