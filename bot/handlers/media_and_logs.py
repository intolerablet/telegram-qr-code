from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InputMediaPhoto, Message

from bot.db import InventoryRepository
from bot.handlers.common import format_user_label, safe_edit_or_send, show_device_card
from bot.keyboards import (
    DeviceCB,
    RepairCB,
    cancel_kb,
    movements_kb,
    photos_kb,
    repairs_kb,
)
from bot.states import AddPhotoForm, AddRepairForm


router = Router(name="media_and_logs")


@router.callback_query(DeviceCB.filter(F.action == "photos"))
async def cb_device_photos(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    repo: InventoryRepository,
) -> None:
    device = await repo.get_device_by_id(callback_data.device_id)
    if device is None:
        await callback.answer("Устройство не найдено.", show_alert=True)
        return

    photos = await repo.list_photos(device.id)
    if not photos:
        await safe_edit_or_send(
            callback,
            f"<b>📷 Фотографии {html.escape(device.inventory_number)}</b>\n\n"
            "К этому устройству пока не прикреплено ни одной фотографии.",
            reply_markup=photos_kb(device.id),
        )
        await callback.answer()
        return

    if callback.message is not None:
        batch = photos[:10]
        if len(batch) == 1:
            p = batch[0]
            cap = (
                f"<b>{html.escape(device.inventory_number)}</b>"
                + (f" — {html.escape(p.caption)}" if p.caption else "")
                + f"\n<i>Добавил: {html.escape(p.added_by)} ({html.escape(p.created_at)} UTC)</i>"
            )
            await callback.message.answer_photo(photo=p.telegram_file_id, caption=cap)
        else:
            media = [
                InputMediaPhoto(
                    media=p.telegram_file_id,
                    caption=(
                        f"{device.inventory_number}: {p.caption}"
                        if p.caption
                        else f"{device.inventory_number} ({p.created_at} UTC)"
                    ),
                )
                for p in batch
            ]
            await callback.message.answer_media_group(media=media)

        await callback.message.answer(
            f"<b>📷 Фотографии {html.escape(device.inventory_number)}</b> "
            f"(показано {len(batch)} из {len(photos)}):",
            reply_markup=photos_kb(device.id),
        )
    await callback.answer()


@router.callback_query(DeviceCB.filter(F.action == "add_photo"))
async def cb_add_photo_start(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    device = await repo.get_device_by_id(callback_data.device_id)
    if device is None:
        await callback.answer("Устройство не найдено.", show_alert=True)
        return

    await state.clear()
    await state.set_state(AddPhotoForm.waiting_photo)
    await state.update_data(device_id=device.id)
    await safe_edit_or_send(
        callback,
        f"<b>📷 Добавление фото к {html.escape(device.inventory_number)}</b>\n\n"
        "Отправьте фотографию устройства (можно добавить подпись к фото).",
        reply_markup=cancel_kb(back_device_id=device.id),
    )
    await callback.answer()


@router.message(AddPhotoForm.waiting_photo, F.photo)
async def add_photo_receive(
    message: Message, state: FSMContext, repo: InventoryRepository
) -> None:
    data = await state.get_data()
    device_id = int(data["device_id"])

    file_id = message.photo[-1].file_id
    caption = (message.caption or "").strip()[:200]
    await repo.add_photo(
        device_id=device_id,
        telegram_file_id=file_id,
        added_by=format_user_label(message.from_user),
        caption=caption,
    )
    await state.clear()
    await show_device_card(
        message,
        repo,
        device_id,
        notice="✅ Фотография сохранена в карточке устройства.",
    )


@router.message(AddPhotoForm.waiting_photo)
async def add_photo_invalid(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    device_id = int(data.get("device_id", 0)) or None
    await message.answer(
        "Пожалуйста, отправьте именно <b>фотографию</b> (не текстовое сообщение) или нажмите «Отмена».",
        reply_markup=cancel_kb(back_device_id=device_id),
    )


@router.callback_query(DeviceCB.filter(F.action == "movements"))
async def cb_device_movements(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    repo: InventoryRepository,
) -> None:
    device = await repo.get_device_by_id(callback_data.device_id)
    if device is None:
        await callback.answer("Устройство не найдено.", show_alert=True)
        return

    movements = await repo.list_movements(device.id, limit=15)
    lines = [
        f"<b>🚚 История перемещений {html.escape(device.inventory_number)}</b>",
        f"Текущее местоположение: <b>{html.escape(device.location)}</b>\n",
    ]
    if not movements:
        lines.append("Перемещений пока не зафиксировано.")
    else:
        for idx, move in enumerate(movements, start=1):
            note_part = f"\n   <i>Комментарий: {html.escape(move.note)}</i>" if move.note else ""
            lines.append(
                f"{idx}. <b>{html.escape(move.old_location)}</b> → "
                f"<b>{html.escape(move.new_location)}</b>\n"
                f"   {html.escape(move.changed_at)} UTC · {html.escape(move.changed_by)}"
                f"{note_part}"
            )

    await safe_edit_or_send(
        callback,
        "\n".join(lines),
        reply_markup=movements_kb(device.id),
    )
    await callback.answer()


async def _render_repairs(
    target: Message | CallbackQuery,
    repo: InventoryRepository,
    device_id: int,
    *,
    notice: str | None = None,
) -> None:
    device = await repo.get_device_by_id(device_id)
    if device is None:
        if isinstance(target, CallbackQuery):
            await target.answer("Устройство не найдено.", show_alert=True)
        return

    repairs = await repo.list_repairs(device.id, limit=15)
    lines: list[str] = []
    if notice:
        lines.append(f"<i>{html.escape(notice)}</i>\n")
    lines.append(f"<b>🔧 Ремонты {html.escape(device.inventory_number)}</b>\n")

    if not repairs:
        lines.append("Записей о ремонте пока нет.")
    else:
        for rep in repairs:
            badge = "🟠 Открыт" if rep.status == "open" else "🟢 Завершён"
            cost_str = f"{rep.cost:,.2f} ₽".replace(",", " ") if rep.cost is not None else "не указана"
            dates = f"начат {rep.started_at}" + (
                f", завершён {rep.completed_at}" if rep.completed_at else ""
            )
            lines.append(
                f"<b>#{rep.id}</b> [{badge}] — {html.escape(rep.description)}\n"
                f"   Стоимость: {html.escape(cost_str)} · {html.escape(dates)} UTC"
            )

    await safe_edit_or_send(target, "\n".join(lines), reply_markup=repairs_kb(device.id, repairs))


@router.callback_query(DeviceCB.filter(F.action == "repairs"))
async def cb_device_repairs(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    repo: InventoryRepository,
) -> None:
    await _render_repairs(callback, repo, callback_data.device_id)
    await callback.answer()


@router.callback_query(DeviceCB.filter(F.action == "add_repair"))
async def cb_add_repair_start(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    device = await repo.get_device_by_id(callback_data.device_id)
    if device is None:
        await callback.answer("Устройство не найдено.", show_alert=True)
        return

    await state.clear()
    await state.set_state(AddRepairForm.waiting_description)
    await state.update_data(device_id=device.id)
    await safe_edit_or_send(
        callback,
        f"<b>🔧 Новая запись о ремонте для {html.escape(device.inventory_number)}</b>\n\n"
        "Опишите неисправность или выполняемые работы:",
        reply_markup=cancel_kb(back_device_id=device.id),
    )
    await callback.answer()


@router.message(AddRepairForm.waiting_description, F.text)
async def add_repair_step_desc(message: Message, state: FSMContext) -> None:
    desc = message.text.strip()
    data = await state.get_data()
    device_id = int(data["device_id"])

    if not desc or len(desc) > 500:
        await message.answer(
            "Введите описание ремонта (от 1 до 500 символов).",
            reply_markup=cancel_kb(back_device_id=device_id),
        )
        return

    await state.update_data(description=desc)
    await state.set_state(AddRepairForm.waiting_cost)
    await message.answer(
        "Введите ориентировочную <b>стоимость ремонта в рублях</b> "
        "(например: <code>3500</code>) или отправьте <code>-</code>, если стоимость неизвестна:",
        reply_markup=cancel_kb(back_device_id=device_id),
    )


@router.message(AddRepairForm.waiting_cost, F.text)
async def add_repair_step_cost(
    message: Message, state: FSMContext, repo: InventoryRepository
) -> None:
    raw = message.text.strip()
    data = await state.get_data()
    device_id = int(data["device_id"])
    desc = str(data["description"])

    cost: float | None
    if raw in {"-", "—", "нет", "0"}:
        cost = 0.0 if raw == "0" else None
    else:
        try:
            cost = float(raw.replace(" ", "").replace(",", "."))
            if cost < 0:
                raise ValueError
        except ValueError:
            await message.answer(
                "Введите неотрицательное число (например: <code>2500</code>) или <code>-</code>:",
                reply_markup=cancel_kb(back_device_id=device_id),
            )
            return

    await repo.add_repair(
        device_id=device_id,
        description=desc,
        recorded_by=format_user_label(message.from_user),
        cost=cost,
        status="open",
    )
    await state.clear()
    await _render_repairs(
        message,
        repo,
        device_id,
        notice="✅ Ремонт добавлен. Статус устройства переведён в «В ремонте».",
    )


@router.callback_query(RepairCB.filter(F.action == "complete"))
async def cb_complete_repair(
    callback: CallbackQuery,
    callback_data: RepairCB,
    repo: InventoryRepository,
) -> None:
    await repo.complete_repair(callback_data.repair_id)
    await _render_repairs(
        callback,
        repo,
        callback_data.device_id,
        notice=f"✅ Ремонт #{callback_data.repair_id} отмечен как завершённый.",
    )
    await callback.answer("Ремонт завершён ✅")
