from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.db import InventoryRepository
from bot.handlers.common import safe_edit_or_send, show_device_card
from bot.keyboards import MenuCB, main_menu_kb
from bot.services import parse_device_deep_link_arg


router = Router(name="start")


async def _show_main_menu(
    target: Message | CallbackQuery,
    repo: InventoryRepository,
    *,
    prefix: str | None = None,
) -> None:
    total = await repo.count_devices()
    active_session = await repo.get_active_session()

    lines: list[str] = []
    if prefix:
        lines.append(f"<i>{html.escape(prefix)}</i>\n")

    lines.extend(
        [
            "<b>📦 Инвентаризация оборудования</b>",
            f"Устройств в базе: <b>{total}</b>",
        ]
    )
    if active_session is not None:
        summary = await repo.get_session_summary(active_session.id)
        lines.append(
            f"Активная проверка: <b>«{html.escape(active_session.title)}»</b> "
            f"({summary.found_count}/{summary.total_expected})"
        )
    lines.append("\nВыберите действие или отсканируйте QR-код на устройстве:")

    await safe_edit_or_send(
        target,
        "\n".join(lines),
        reply_markup=main_menu_kb(has_active_session=active_session is not None),
    )


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    await state.clear()

    inv_number = parse_device_deep_link_arg(command.args)
    if inv_number is not None:
        device = await repo.get_device_by_inventory_number(inv_number)
        if device is None:
            await _show_main_menu(
                message,
                repo,
                prefix=f"⚠️ Устройство с номером {inv_number} не найдено в базе.",
            )
            return

        await show_device_card(
            message,
            repo,
            device.id,
            notice=f"Открыто по QR-коду ({device.inventory_number})",
        )
        return

    await _show_main_menu(message, repo)


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext, repo: InventoryRepository) -> None:
    await state.clear()
    await _show_main_menu(message, repo)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, repo: InventoryRepository) -> None:
    current = await state.get_state()
    await state.clear()
    prefix = "Текущее действие отменено." if current else None
    await _show_main_menu(message, repo, prefix=prefix)


@router.callback_query(MenuCB.filter(F.action == "home"))
async def cb_home(
    callback: CallbackQuery,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    await state.clear()
    await _show_main_menu(callback, repo)
    await callback.answer()


@router.callback_query(MenuCB.filter(F.action == "cancel"))
async def cb_cancel(
    callback: CallbackQuery,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    await state.clear()
    await _show_main_menu(callback, repo, prefix="Действие отменено.")
    await callback.answer("Отменено")
