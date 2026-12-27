from __future__ import annotations

import html

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, User

from bot.db import DeviceDetails, InventoryRepository, InventorySession
from bot.keyboards import device_card_kb


STATUS_LABELS = {
    "active": "🟢 Активно",
    "in_repair": "🟠 В ремонте",
    "written_off": "⚪ Списано",
}


def format_user_label(user: User | None) -> str:
    if user is None:
        return "неизвестный пользователь"
    if user.username:
        return f"@{user.username}"
    full = " ".join(part for part in (user.first_name, user.last_name) if part)
    return full or f"id:{user.id}"


def format_device_card(
    device: DeviceDetails,
    *,
    active_session: InventorySession | None = None,
    found_in_session: bool = False,
    notice: str | None = None,
) -> str:
    status_label = STATUS_LABELS.get(device.status, html.escape(device.status))
    lines: list[str] = []
    if notice:
        lines.append(f"<i>{html.escape(notice)}</i>\n")

    lines.extend(
        [
            f"<b>📦 Карточка устройства {html.escape(device.inventory_number)}</b>",
            f"<b>Статус:</b> {status_label}",
            f"<b>Название:</b> {html.escape(device.name)}",
            f"<b>Модель:</b> {html.escape(device.model)}",
            f"<b>Серийный номер:</b> <code>{html.escape(device.serial_number)}</code>",
            f"<b>Местоположение:</b> 📍 {html.escape(device.location)}",
            (
                f"<b>Ответственный:</b> {html.escape(device.employee_name)} "
                f"({html.escape(device.employee_department)})"
            ),
            (
                f"\n<b>Журналы:</b> фото — {device.photos_count}, "
                f"перемещения — {device.movements_count}, ремонты — {device.repairs_count}"
            ),
            f"<i>Обновлено (UTC): {html.escape(device.updated_at)}</i>",
        ]
    )

    if active_session is not None and device.status != "written_off":
        ses_title = html.escape(active_session.title)
        if found_in_session:
            lines.append(f"\n☑️ <b>Инвентаризация «{ses_title}»:</b> найдено")
        else:
            lines.append(f"\n⏳ <b>Инвентаризация «{ses_title}»:</b> ещё не отмечено")

    return "\n".join(lines)


async def safe_edit_or_send(
    target: Message | CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    *,
    force_new_message: bool = False,
) -> None:
    if isinstance(target, CallbackQuery):
        msg = target.message
        if msg is not None and not force_new_message and getattr(msg, "text", None):
            try:
                await msg.edit_text(text, reply_markup=reply_markup)
                return
            except TelegramBadRequest as exc:
                if "message is not modified" in str(exc).lower():
                    return
        if msg is not None:
            await msg.answer(text, reply_markup=reply_markup)
        return

    await target.answer(text, reply_markup=reply_markup)


async def show_device_card(
    target: Message | CallbackQuery,
    repo: InventoryRepository,
    device_id: int,
    *,
    notice: str | None = None,
    force_new_message: bool = False,
) -> DeviceDetails | None:
    device = await repo.get_device_by_id(device_id)
    if device is None:
        if isinstance(target, CallbackQuery):
            await target.answer("Устройство не найдено.", show_alert=True)
        else:
            await target.answer("Устройство не найдено.")
        return None

    active_session = await repo.get_active_session()
    found = False
    if active_session is not None:
        found = await repo.is_device_found_in_session(active_session.id, device.id)

    text = format_device_card(
        device,
        active_session=active_session,
        found_in_session=found,
        notice=notice,
    )
    kb = device_card_kb(
        device,
        active_session=active_session,
        found_in_session=found,
    )
    await safe_edit_or_send(target, text, kb, force_new_message=force_new_message)
    return device
