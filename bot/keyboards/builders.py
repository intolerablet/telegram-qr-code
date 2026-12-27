from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.db.models import DeviceDetails, Employee, InventorySession, RepairRecord
from bot.keyboards.callbacks import (
    DeviceCB,
    DeviceListCB,
    EditFieldCB,
    EmployeePickCB,
    MenuCB,
    RepairCB,
    SessionCB,
    SessionMarkCB,
    StatusPickCB,
)


def main_menu_kb(has_active_session: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Зарегистрировать устройство", callback_data=MenuCB(action="register"))
    builder.button(text="📋 Список техники", callback_data=DeviceListCB(page=0))
    builder.button(text="🔍 Поиск устройства", callback_data=MenuCB(action="search"))
    inv_label = "✅ Инвентаризация (идёт проверка)" if has_active_session else "✅ Инвентаризация"
    builder.button(text=inv_label, callback_data=SessionCB(action="dashboard"))
    builder.button(text="📊 Экспорт в Excel", callback_data=MenuCB(action="export_excel"))
    builder.button(text="🏷 PDF с этикетками", callback_data=MenuCB(action="export_pdf"))
    builder.adjust(1, 2, 1, 2)
    return builder.as_markup()


def cancel_kb(back_device_id: int | None = None) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if back_device_id is not None:
        builder.button(
            text="❌ Отмена (к карточке)",
            callback_data=DeviceCB(action="view", device_id=back_device_id),
        )
    else:
        builder.button(text="❌ Отмена", callback_data=MenuCB(action="cancel"))
    return builder.as_markup()


def employees_kb(
    employees: list[Employee],
    *,
    mode: str,
    device_id: int = 0,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for emp in employees:
        short_name = emp.full_name.split()[0] + " " + "".join(
            f"{part[0]}." for part in emp.full_name.split()[1:3]
        )
        builder.button(
            text=f"👤 {short_name} ({emp.department})",
            callback_data=EmployeePickCB(mode=mode, employee_id=emp.id, device_id=device_id),
        )
    if mode == "edit" and device_id:
        builder.button(
            text="⬅️ Назад к карточке",
            callback_data=DeviceCB(action="view", device_id=device_id),
        )
    else:
        builder.button(text="❌ Отмена", callback_data=MenuCB(action="cancel"))
    builder.adjust(1)
    return builder.as_markup()


def device_list_kb(
    devices: list[DeviceDetails],
    *,
    page: int,
    total_pages: int,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for dev in devices:
        label = f"{dev.inventory_number} · {dev.name} ({dev.location})"
        if len(label) > 54:
            label = label[:53] + "…"
        builder.button(text=label, callback_data=DeviceCB(action="view", device_id=dev.id))
    builder.adjust(1)

    nav = InlineKeyboardBuilder()
    if page > 0:
        nav.button(text="⬅️ Назад", callback_data=DeviceListCB(page=page - 1))
    nav.button(text=f"Стр. {page + 1}/{max(total_pages, 1)}", callback_data=DeviceListCB(page=page))
    if page + 1 < total_pages:
        nav.button(text="Вперёд ➡️", callback_data=DeviceListCB(page=page + 1))
    builder.attach(nav)

    footer = InlineKeyboardBuilder()
    footer.button(text="🔍 Поиск", callback_data=MenuCB(action="search"))
    footer.button(text="➕ Добавить", callback_data=MenuCB(action="register"))
    footer.button(text="🏠 Меню", callback_data=MenuCB(action="home"))
    footer.adjust(3)
    builder.attach(footer)
    return builder.as_markup()


def search_results_kb(devices: list[DeviceDetails]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for dev in devices:
        label = f"{dev.inventory_number} · {dev.name} — {dev.location}"
        if len(label) > 54:
            label = label[:53] + "…"
        builder.button(text=label, callback_data=DeviceCB(action="view", device_id=dev.id))
    builder.button(text="🔍 Новый поиск", callback_data=MenuCB(action="search"))
    builder.button(text="🏠 Главное меню", callback_data=MenuCB(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def device_card_kb(
    device: DeviceDetails,
    *,
    active_session: InventorySession | None = None,
    found_in_session: bool = False,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if active_session is not None and device.status != "written_off":
        if found_in_session:
            builder.button(
                text="☑️ Найдено в активной сессии",
                callback_data=SessionCB(action="dashboard", session_id=active_session.id),
            )
        else:
            builder.button(
                text="✅ Отметить найденным в сессии",
                callback_data=DeviceCB(action="mark_found", device_id=device.id),
            )

    builder.button(
        text="📍 Сменить кабинет",
        callback_data=DeviceCB(action="move", device_id=device.id),
    )
    builder.button(
        text="✏️ Редактировать",
        callback_data=DeviceCB(action="edit_menu", device_id=device.id),
    )
    builder.button(
        text="📱 QR-код",
        callback_data=DeviceCB(action="qr", device_id=device.id),
    )
    builder.button(
        text=f"📷 Фото ({device.photos_count})",
        callback_data=DeviceCB(action="photos", device_id=device.id),
    )
    builder.button(
        text=f"🚚 Перемещения ({device.movements_count})",
        callback_data=DeviceCB(action="movements", device_id=device.id),
    )
    builder.button(
        text=f"🔧 Ремонты ({device.repairs_count})",
        callback_data=DeviceCB(action="repairs", device_id=device.id),
    )
    builder.button(text="📋 К списку", callback_data=DeviceListCB(page=0))
    builder.button(text="🏠 Меню", callback_data=MenuCB(action="home"))

    if active_session is not None and device.status != "written_off":
        builder.adjust(1, 2, 2, 2, 2)
    else:
        builder.adjust(2, 2, 2, 2)
    return builder.as_markup()


def edit_fields_kb(device_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Название", callback_data=EditFieldCB(device_id=device_id, field="name"))
    builder.button(text="💻 Модель", callback_data=EditFieldCB(device_id=device_id, field="model"))
    builder.button(
        text="🔢 Серийный номер",
        callback_data=EditFieldCB(device_id=device_id, field="serial_number"),
    )
    builder.button(
        text="👤 Ответственный",
        callback_data=EditFieldCB(device_id=device_id, field="responsible"),
    )
    builder.button(text="🏷 Статус", callback_data=EditFieldCB(device_id=device_id, field="status"))
    builder.button(
        text="⬅️ Назад к карточке",
        callback_data=DeviceCB(action="view", device_id=device_id),
    )
    builder.adjust(2, 2, 1, 1)
    return builder.as_markup()


def status_pick_kb(device_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="🟢 Активно",
        callback_data=StatusPickCB(device_id=device_id, status="active"),
    )
    builder.button(
        text="🟠 В ремонте",
        callback_data=StatusPickCB(device_id=device_id, status="in_repair"),
    )
    builder.button(
        text="⚪ Списано",
        callback_data=StatusPickCB(device_id=device_id, status="written_off"),
    )
    builder.button(
        text="⬅️ Назад",
        callback_data=DeviceCB(action="edit_menu", device_id=device_id),
    )
    builder.adjust(1)
    return builder.as_markup()


def photos_kb(device_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="➕ Добавить фото",
        callback_data=DeviceCB(action="add_photo", device_id=device_id),
    )
    builder.button(
        text="⬅️ Назад к карточке",
        callback_data=DeviceCB(action="view", device_id=device_id),
    )
    builder.adjust(1)
    return builder.as_markup()


def movements_kb(device_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="📍 Сменить кабинет",
        callback_data=DeviceCB(action="move", device_id=device_id),
    )
    builder.button(
        text="⬅️ Назад к карточке",
        callback_data=DeviceCB(action="view", device_id=device_id),
    )
    builder.adjust(1)
    return builder.as_markup()


def repairs_kb(device_id: int, repairs: list[RepairRecord]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="➕ Добавить ремонт",
        callback_data=DeviceCB(action="add_repair", device_id=device_id),
    )
    for rep in repairs:
        if rep.status == "open":
            builder.button(
                text=f"✅ Завершить ремонт #{rep.id}",
                callback_data=RepairCB(action="complete", repair_id=rep.id, device_id=device_id),
            )
    builder.button(
        text="⬅️ Назад к карточке",
        callback_data=DeviceCB(action="view", device_id=device_id),
    )
    builder.adjust(1)
    return builder.as_markup()


def session_dashboard_kb(
    active_session: InventorySession | None,
    *,
    found_count: int = 0,
    missing_count: int = 0,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if active_session is None:
        builder.button(text="🚀 Начать новую сессию", callback_data=SessionCB(action="start"))
    else:
        builder.button(
            text=f"✅ Найденные ({found_count})",
            callback_data=SessionCB(action="found", session_id=active_session.id),
        )
        builder.button(
            text=f"❌ Отсутствующие ({missing_count})",
            callback_data=SessionCB(action="missing", session_id=active_session.id),
        )
        builder.button(
            text="🏁 Завершить сессию",
            callback_data=SessionCB(action="finish", session_id=active_session.id),
        )
    builder.button(text="📚 Архив сессий", callback_data=SessionCB(action="archive"))
    builder.button(text="🏠 Главное меню", callback_data=MenuCB(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def session_devices_kb(
    session: InventorySession,
    devices: list[DeviceDetails],
    *,
    allow_quick_mark: bool,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for dev in devices[:20]:
        if allow_quick_mark and session.status == "active":
            builder.button(
                text=f"📄 {dev.inventory_number} · {dev.name}",
                callback_data=DeviceCB(action="view", device_id=dev.id),
            )
            builder.button(
                text="✅ Отметить",
                callback_data=SessionMarkCB(session_id=session.id, device_id=dev.id),
            )
        else:
            builder.button(
                text=f"📄 {dev.inventory_number} · {dev.name} ({dev.location})",
                callback_data=DeviceCB(action="view", device_id=dev.id),
            )

    if allow_quick_mark and session.status == "active":
        builder.adjust(2)
    else:
        builder.adjust(1)

    footer = InlineKeyboardBuilder()
    back_action = "dashboard" if session.status == "active" else "view"
    footer.button(
        text="⬅️ К сводке сессии",
        callback_data=SessionCB(action=back_action, session_id=session.id),
    )
    footer.button(text="🏠 Меню", callback_data=MenuCB(action="home"))
    footer.adjust(2)
    builder.attach(footer)
    return builder.as_markup()


def session_archive_kb(sessions: list[InventorySession]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ses in sessions[:15]:
        icon = "🟢" if ses.status == "active" else "🏁"
        label = f"{icon} #{ses.id} {ses.title}"
        if len(label) > 52:
            label = label[:51] + "…"
        builder.button(text=label, callback_data=SessionCB(action="view", session_id=ses.id))
    builder.button(text="⬅️ К инвентаризации", callback_data=SessionCB(action="dashboard"))
    builder.button(text="🏠 Меню", callback_data=MenuCB(action="home"))
    builder.adjust(1)
    return builder.as_markup()
