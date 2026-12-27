from __future__ import annotations

from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery

from bot.db import InventoryRepository
from bot.keyboards import MenuCB
from bot.services import generate_excel_report, generate_labels_pdf


router = Router(name="exports")


@router.callback_query(MenuCB.filter(F.action == "export_excel"))
async def cb_export_excel(callback: CallbackQuery, repo: InventoryRepository) -> None:
    await callback.answer("Формирую Excel-файл...")
    bundle = await repo.get_export_bundle()
    xlsx_bytes = generate_excel_report(bundle)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    doc = BufferedInputFile(xlsx_bytes, filename=f"inventory_registry_{stamp}.xlsx")
    if callback.message is not None:
        await callback.message.answer_document(
            document=doc,
            caption=(
                f"📊 <b>Реестр оборудования (Excel)</b>\n"
                f"Устройств: {len(bundle.devices)}, перемещений: {len(bundle.movements)}, "
                f"ремонтов: {len(bundle.repairs)}, сессий: {len(bundle.sessions)}."
            ),
        )


@router.callback_query(MenuCB.filter(F.action == "export_pdf"))
async def cb_export_pdf(
    callback: CallbackQuery,
    repo: InventoryRepository,
    bot_username: str,
) -> None:
    devices = await repo.list_devices(exclude_written_off=True)
    if not devices:
        await callback.answer("Нет активного оборудования для генерации этикеток.", show_alert=True)
        return

    await callback.answer("Формирую PDF с этикетками...")
    pdf_bytes = generate_labels_pdf(devices, bot_username)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    doc = BufferedInputFile(pdf_bytes, filename=f"inventory_labels_{stamp}.pdf")
    if callback.message is not None:
        await callback.message.answer_document(
            document=doc,
            caption=(
                f"🏷 <b>PDF с этикетками для печати (A4, сетка 3×7)</b>\n"
                f"Этикеток в файле: {len(devices)}."
            ),
        )
