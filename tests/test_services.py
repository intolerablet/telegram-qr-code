from __future__ import annotations

from io import BytesIO

import pytest
from openpyxl import load_workbook
from PIL import Image

from bot.db import InventoryRepository, seed_demo_data
from bot.services import (
    build_device_deep_link,
    generate_excel_report,
    generate_labels_pdf,
    generate_qr_png,
    parse_device_deep_link_arg,
)


def test_deep_link_build_and_parse() -> None:
    url = build_device_deep_link("@my_inv_bot", "inv-0001")
    assert url == "https://t.me/my_inv_bot?start=inv_INV-0001"

    assert parse_device_deep_link_arg("inv_INV-0001") == "INV-0001"
    assert parse_device_deep_link_arg("inv_inv-0042") == "INV-0042"
    assert parse_device_deep_link_arg("other_123") is None
    assert parse_device_deep_link_arg("") is None
    assert parse_device_deep_link_arg(None) is None


def test_generate_qr_png_returns_valid_image() -> None:
    url = build_device_deep_link("demo_inventory_bot", "INV-0001")
    png_bytes = generate_qr_png(url, "INV-0001", "Ноутбук Lenovo ThinkPad E14")

    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    img = Image.open(BytesIO(png_bytes))
    assert img.format == "PNG"
    assert img.width >= 200
    assert img.height > img.width


@pytest.mark.asyncio
async def test_generate_excel_report_contains_four_sheets_and_data(
    repo: InventoryRepository,
) -> None:
    await seed_demo_data(repo)
    devices = await repo.list_devices()
    session = await repo.start_session("Тестовая сессия", "@auditor")
    await repo.mark_device_found(session.id, devices[0].id, "@auditor")

    bundle = await repo.get_export_bundle()
    xlsx_bytes = generate_excel_report(bundle)

    wb = load_workbook(BytesIO(xlsx_bytes))
    assert wb.sheetnames == ["Оборудование", "Перемещения", "Ремонты", "Инвентаризации"]

    ws_dev = wb["Оборудование"]
    assert ws_dev.max_row == 7
    assert ws_dev["A2"].value == "INV-0001"
    assert ws_dev["B2"].value == "Ноутбук"
    assert ws_dev["E2"].value == "Кабинет 204"

    ws_moves = wb["Перемещения"]
    assert ws_moves.max_row == 3

    ws_repairs = wb["Ремонты"]
    assert ws_repairs.max_row == 2

    ws_sessions = wb["Инвентаризации"]
    assert ws_sessions.max_row == 2
    assert ws_sessions["B2"].value == "Тестовая сессия"
    assert ws_sessions["G2"].value == 1


@pytest.mark.asyncio
async def test_generate_labels_pdf_multipage_cyrillic(repo: InventoryRepository) -> None:
    employees = await repo.list_employees()
    for i in range(1, 26):
        await repo.create_device(
            name=f"Ноутбук #{i}",
            model="Lenovo ThinkPad E14 Gen 5",
            serial_number=f"SN-PDF-{i:03d}",
            location=f"Кабинет {200 + i}",
            responsible_employee_id=employees[i % len(employees)].id,
        )

    devices = await repo.list_devices()
    pdf_bytes = generate_labels_pdf(devices, "demo_inventory_bot")

    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 5000
    assert pdf_bytes.count(b"/Type /Page\n") + pdf_bytes.count(b"/Type /Page ") >= 2
