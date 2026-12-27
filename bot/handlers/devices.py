from __future__ import annotations

import html
import math

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from bot.db import DuplicateSerialError, InventoryRepository
from bot.handlers.common import format_user_label, safe_edit_or_send, show_device_card
from bot.keyboards import (
    DeviceCB,
    DeviceListCB,
    EditFieldCB,
    EmployeePickCB,
    MenuCB,
    StatusPickCB,
    cancel_kb,
    device_list_kb,
    edit_fields_kb,
    employees_kb,
    search_results_kb,
    status_pick_kb,
)
from bot.services import build_device_deep_link, generate_qr_png
from bot.states import EditDeviceForm, RegisterDeviceForm, SearchDeviceForm


router = Router(name="devices")

PAGE_SIZE = 6
MAX_FIELD_LEN = 120

EDIT_FIELD_PROMPTS = {
    "name": "Введите новое <b>название</b> устройства (например: Ноутбук):",
    "model": "Введите новую <b>модель</b> устройства (например: Lenovo ThinkPad E14):",
    "serial_number": "Введите новый <b>серийный номер</b> устройства:",
}

EDIT_FIELD_TITLES = {
    "name": "Название",
    "model": "Модель",
    "serial_number": "Серийный номер",
}


async def _send_device_qr(
    target_message: Message,
    bot_username: str,
    *,
    inventory_number: str,
    name: str,
    model: str,
) -> None:
    url = build_device_deep_link(bot_username, inventory_number)
    png_bytes = generate_qr_png(url, inventory_number, f"{name} {model}")
    photo = BufferedInputFile(png_bytes, filename=f"qr_{inventory_number}.png")
    caption = (
        f"<b>QR-код для {html.escape(inventory_number)}</b>\n"
        f"{html.escape(name)} {html.escape(model)}\n"
        f"Ссылка: <code>{html.escape(url)}</code>"
    )
    await target_message.answer_photo(photo=photo, caption=caption)


@router.callback_query(MenuCB.filter(F.action == "register"))
async def cb_register_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(RegisterDeviceForm.name)
    await safe_edit_or_send(
        callback,
        "<b>➕ Регистрация нового устройства (шаг 1 из 5)</b>\n\n"
        "Введите <b>название</b> устройства (например: <code>Ноутбук</code>, <code>Монитор</code>, <code>МФУ</code>):",
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.message(RegisterDeviceForm.name, F.text)
async def reg_step_name(message: Message, state: FSMContext) -> None:
    value = message.text.strip()
    if not value or len(value) > MAX_FIELD_LEN:
        await message.answer(
            f"Введите непустое название длиной до {MAX_FIELD_LEN} символов.",
            reply_markup=cancel_kb(),
        )
        return
    await state.update_data(name=value)
    await state.set_state(RegisterDeviceForm.model)
    await message.answer(
        "<b>Шаг 2 из 5.</b> Введите <b>модель</b> устройства "
        "(например: <code>Lenovo ThinkPad E14</code>):",
        reply_markup=cancel_kb(),
    )


@router.message(RegisterDeviceForm.model, F.text)
async def reg_step_model(message: Message, state: FSMContext) -> None:
    value = message.text.strip()
    if not value or len(value) > MAX_FIELD_LEN:
        await message.answer(
            f"Введите непустую модель длиной до {MAX_FIELD_LEN} символов.",
            reply_markup=cancel_kb(),
        )
        return
    await state.update_data(model=value)
    await state.set_state(RegisterDeviceForm.serial_number)
    await message.answer(
        "<b>Шаг 3 из 5.</b> Введите <b>серийный номер</b> устройства "
        "(должен быть уникальным):",
        reply_markup=cancel_kb(),
    )


@router.message(RegisterDeviceForm.serial_number, F.text)
async def reg_step_serial(
    message: Message, state: FSMContext, repo: InventoryRepository
) -> None:
    value = message.text.strip()
    if not value or len(value) > MAX_FIELD_LEN:
        await message.answer(
            f"Введите корректный серийный номер длиной до {MAX_FIELD_LEN} символов.",
            reply_markup=cancel_kb(),
        )
        return

    if await repo.serial_exists(value):
        await message.answer(
            f"⚠️ Серийный номер <code>{html.escape(value)}</code> уже зарегистрирован.\n"
            "Введите другой серийный номер:",
            reply_markup=cancel_kb(),
        )
        return

    await state.update_data(serial_number=value)
    await state.set_state(RegisterDeviceForm.location)
    await message.answer(
        "<b>Шаг 4 из 5.</b> Введите <b>местоположение / номер кабинета</b> "
        "(например: <code>Кабинет 204</code>):",
        reply_markup=cancel_kb(),
    )


@router.message(RegisterDeviceForm.location, F.text)
async def reg_step_location(
    message: Message, state: FSMContext, repo: InventoryRepository
) -> None:
    value = message.text.strip()
    if not value or len(value) > MAX_FIELD_LEN:
        await message.answer(
            f"Введите местоположение длиной до {MAX_FIELD_LEN} символов.",
            reply_markup=cancel_kb(),
        )
        return

    employees = await repo.list_employees()
    if not employees:
        await state.clear()
        await message.answer("⚠️ Список сотрудников пуст. Перезапустите бота для инициализации справочника.")
        return

    await state.update_data(location=value)
    await state.set_state(RegisterDeviceForm.responsible_employee)
    await message.answer(
        "<b>Шаг 5 из 5.</b> Выберите <b>ответственного сотрудника</b> из списка:",
        reply_markup=employees_kb(employees, mode="register"),
    )


@router.callback_query(
    RegisterDeviceForm.responsible_employee,
    EmployeePickCB.filter(F.mode == "register"),
)
async def reg_step_employee(
    callback: CallbackQuery,
    callback_data: EmployeePickCB,
    state: FSMContext,
    repo: InventoryRepository,
    bot_username: str,
) -> None:
    data = await state.get_data()
    try:
        device = await repo.create_device(
            name=str(data["name"]),
            model=str(data["model"]),
            serial_number=str(data["serial_number"]),
            location=str(data["location"]),
            responsible_employee_id=callback_data.employee_id,
        )
    except DuplicateSerialError as exc:
        await state.set_state(RegisterDeviceForm.serial_number)
        await safe_edit_or_send(
            callback,
            f"⚠️ {html.escape(str(exc))}\nВведите другой серийный номер:",
            reply_markup=cancel_kb(),
        )
        await callback.answer("Серийный номер занят", show_alert=True)
        return

    await state.clear()
    await show_device_card(
        callback,
        repo,
        device.id,
        notice=f"✅ Устройство зарегистрировано! Присвоен номер {device.inventory_number}.",
    )
    if callback.message is not None:
        await _send_device_qr(
            callback.message,
            bot_username,
            inventory_number=device.inventory_number,
            name=device.name,
            model=device.model,
        )
    await callback.answer("Устройство сохранено ✅")


@router.callback_query(DeviceListCB.filter())
async def cb_device_list(
    callback: CallbackQuery,
    callback_data: DeviceListCB,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    await state.clear()
    total = await repo.count_devices()
    if total == 0:
        await safe_edit_or_send(
            callback,
            "<b>📋 Список оборудования</b>\n\nВ базе пока нет ни одного устройства.",
            reply_markup=device_list_kb([], page=0, total_pages=1),
        )
        await callback.answer()
        return

    total_pages = max(1, math.ceil(total / PAGE_SIZE))
    page = min(max(callback_data.page, 0), total_pages - 1)
    devices = await repo.list_devices(limit=PAGE_SIZE, offset=page * PAGE_SIZE)

    text = (
        f"<b>📋 Список оборудования</b> (всего: {total})\n"
        "Нажмите на устройство, чтобы открыть его карточку:"
    )
    await safe_edit_or_send(
        callback,
        text,
        reply_markup=device_list_kb(devices, page=page, total_pages=total_pages),
    )
    await callback.answer()


@router.callback_query(MenuCB.filter(F.action == "search"))
async def cb_search_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(SearchDeviceForm.waiting_query)
    await safe_edit_or_send(
        callback,
        "<b>🔍 Поиск оборудования</b>\n\n"
        "Введите часть инвентарного номера, названия, модели, серийного номера, "
        "кабинета или фамилии ответственного:",
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.message(SearchDeviceForm.waiting_query, F.text)
async def search_process(
    message: Message, state: FSMContext, repo: InventoryRepository
) -> None:
    query = message.text.strip()
    if not query:
        await message.answer("Введите текст для поиска.", reply_markup=cancel_kb())
        return

    await state.clear()
    results = await repo.search_devices(query)
    if not results:
        await message.answer(
            f"По запросу <code>{html.escape(query)}</code> ничего не найдено.",
            reply_markup=search_results_kb([]),
        )
        return

    await message.answer(
        f"<b>🔍 Результаты поиска по «{html.escape(query)}»</b> (найдено: {len(results)}):",
        reply_markup=search_results_kb(results),
    )


@router.callback_query(DeviceCB.filter(F.action == "view"))
async def cb_device_view(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    await state.clear()
    await show_device_card(callback, repo, callback_data.device_id)
    await callback.answer()


@router.callback_query(DeviceCB.filter(F.action == "qr"))
async def cb_device_qr(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    repo: InventoryRepository,
    bot_username: str,
) -> None:
    device = await repo.get_device_by_id(callback_data.device_id)
    if device is None:
        await callback.answer("Устройство не найдено.", show_alert=True)
        return
    if callback.message is not None:
        await _send_device_qr(
            callback.message,
            bot_username,
            inventory_number=device.inventory_number,
            name=device.name,
            model=device.model,
        )
    await callback.answer("QR-код отправлен")


@router.callback_query(DeviceCB.filter(F.action == "move"))
async def cb_device_move_start(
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
    await state.set_state(EditDeviceForm.waiting_location)
    await state.update_data(device_id=device.id)
    await safe_edit_or_send(
        callback,
        f"<b>📍 Смена местоположения для {html.escape(device.inventory_number)}</b>\n"
        f"Текущий кабинет: <b>{html.escape(device.location)}</b>\n\n"
        "Введите новое местоположение (например: <code>Кабинет 305</code>):",
        reply_markup=cancel_kb(back_device_id=device.id),
    )
    await callback.answer()


@router.message(EditDeviceForm.waiting_location, F.text)
async def edit_location_finish(
    message: Message, state: FSMContext, repo: InventoryRepository
) -> None:
    new_loc = message.text.strip()
    data = await state.get_data()
    device_id = int(data["device_id"])

    if not new_loc or len(new_loc) > MAX_FIELD_LEN:
        await message.answer(
            f"Введите корректное местоположение длиной до {MAX_FIELD_LEN} символов.",
            reply_markup=cancel_kb(back_device_id=device_id),
        )
        return

    _, changed = await repo.update_device_location(
        device_id,
        new_loc,
        changed_by=format_user_label(message.from_user),
    )
    await state.clear()
    notice = (
        f"✅ Местоположение изменено на «{new_loc}» и записано в историю перемещений."
        if changed
        else "ℹ️ Местоположение совпадает с текущим."
    )
    await show_device_card(message, repo, device_id, notice=notice)


@router.callback_query(DeviceCB.filter(F.action == "edit_menu"))
async def cb_device_edit_menu(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    await state.clear()
    device = await repo.get_device_by_id(callback_data.device_id)
    if device is None:
        await callback.answer("Устройство не найдено.", show_alert=True)
        return

    await safe_edit_or_send(
        callback,
        f"<b>✏️ Редактирование {html.escape(device.inventory_number)}</b> "
        f"({html.escape(device.name)} {html.escape(device.model)})\n\n"
        "Выберите поле для изменения:",
        reply_markup=edit_fields_kb(device.id),
    )
    await callback.answer()


@router.callback_query(EditFieldCB.filter())
async def cb_edit_field_pick(
    callback: CallbackQuery,
    callback_data: EditFieldCB,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    device = await repo.get_device_by_id(callback_data.device_id)
    if device is None:
        await callback.answer("Устройство не найдено.", show_alert=True)
        return

    if callback_data.field == "responsible":
        employees = await repo.list_employees()
        await safe_edit_or_send(
            callback,
            f"<b>👤 Выбор ответственного для {html.escape(device.inventory_number)}</b>\n"
            f"Текущий: {html.escape(device.employee_name)}",
            reply_markup=employees_kb(employees, mode="edit", device_id=device.id),
        )
        await callback.answer()
        return

    if callback_data.field == "status":
        await safe_edit_or_send(
            callback,
            f"<b>🏷 Выбор статуса для {html.escape(device.inventory_number)}</b>",
            reply_markup=status_pick_kb(device.id),
        )
        await callback.answer()
        return

    prompt = EDIT_FIELD_PROMPTS.get(callback_data.field)
    if prompt is None:
        await callback.answer("Неизвестное поле.", show_alert=True)
        return

    await state.set_state(EditDeviceForm.waiting_text_value)
    await state.update_data(device_id=device.id, field=callback_data.field)
    await safe_edit_or_send(
        callback,
        f"<b>✏️ {html.escape(device.inventory_number)}</b>\n\n{prompt}",
        reply_markup=cancel_kb(back_device_id=device.id),
    )
    await callback.answer()


@router.message(EditDeviceForm.waiting_text_value, F.text)
async def edit_text_field_finish(
    message: Message, state: FSMContext, repo: InventoryRepository
) -> None:
    value = message.text.strip()
    data = await state.get_data()
    device_id = int(data["device_id"])
    field = str(data["field"])

    if not value or len(value) > MAX_FIELD_LEN:
        await message.answer(
            f"Введите непустое значение длиной до {MAX_FIELD_LEN} символов.",
            reply_markup=cancel_kb(back_device_id=device_id),
        )
        return

    try:
        await repo.update_device_field(device_id, field, value)
    except DuplicateSerialError as exc:
        await message.answer(
            f"⚠️ {html.escape(str(exc))}\nВведите другой серийный номер:",
            reply_markup=cancel_kb(back_device_id=device_id),
        )
        return

    await state.clear()
    title = EDIT_FIELD_TITLES.get(field, field)
    await show_device_card(message, repo, device_id, notice=f"✅ Поле «{title}» обновлено.")


@router.callback_query(EmployeePickCB.filter(F.mode == "edit"))
async def cb_edit_employee_finish(
    callback: CallbackQuery,
    callback_data: EmployeePickCB,
    repo: InventoryRepository,
) -> None:
    await repo.update_device_field(
        callback_data.device_id,
        "responsible_employee_id",
        callback_data.employee_id,
    )
    await show_device_card(
        callback,
        repo,
        callback_data.device_id,
        notice="✅ Ответственный сотрудник обновлён.",
    )
    await callback.answer("Сохранено ✅")


@router.callback_query(StatusPickCB.filter())
async def cb_edit_status_finish(
    callback: CallbackQuery,
    callback_data: StatusPickCB,
    repo: InventoryRepository,
) -> None:
    await repo.update_device_field(callback_data.device_id, "status", callback_data.status)
    await show_device_card(
        callback,
        repo,
        callback_data.device_id,
        notice="✅ Статус устройства обновлён.",
    )
    await callback.answer("Статус обновлён ✅")
