from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.db import ActiveSessionExistsError, InventoryRepository, SessionNotFoundError
from bot.handlers.common import format_user_label, safe_edit_or_send, show_device_card
from bot.keyboards import (
    DeviceCB,
    SessionCB,
    SessionMarkCB,
    cancel_kb,
    session_archive_kb,
    session_dashboard_kb,
    session_devices_kb,
)
from bot.states import InventorySessionForm


router = Router(name="inventory")


async def _render_dashboard(
    target: Message | CallbackQuery,
    repo: InventoryRepository,
    *,
    notice: str | None = None,
) -> None:
    active = await repo.get_active_session()
    lines: list[str] = []
    if notice:
        lines.append(f"<i>{html.escape(notice)}</i>\n")

    if active is None:
        lines.extend(
            [
                "<b>✅ Инвентаризационные сессии</b>",
                "\nСейчас нет активной проверки.",
                "Запустите новую сессию, чтобы отмечать найденную технику "
                "при сканировании QR-кодов и видеть список отсутствующих устройств.",
            ]
        )
        await safe_edit_or_send(target, "\n".join(lines), reply_markup=session_dashboard_kb(None))
        return

    summary = await repo.get_session_summary(active.id)
    lines.extend(
        [
            f"<b>✅ Активная сессия #{active.id}: «{html.escape(active.title)}»</b>",
            f"Начата: {html.escape(active.started_at)} UTC ({html.escape(active.started_by)})",
            f"Прогресс: <b>найдено {summary.found_count} из {summary.total_expected}</b>",
            f"Отсутствует: <b>{summary.missing_count}</b>",
            "\n<i>Сканируйте QR-коды на технике и нажимайте «Отметить найденным» в карточке "
            "или отмечайте устройства прямо из списка отсутствующих.</i>",
        ]
    )
    await safe_edit_or_send(
        target,
        "\n".join(lines),
        reply_markup=session_dashboard_kb(
            active,
            found_count=summary.found_count,
            missing_count=summary.missing_count,
        ),
    )


async def _render_session_devices(
    target: Message | CallbackQuery,
    repo: InventoryRepository,
    session_id: int,
    *,
    kind: str,
    notice: str | None = None,
) -> None:
    try:
        summary = await repo.get_session_summary(session_id)
    except SessionNotFoundError:
        if isinstance(target, CallbackQuery):
            await target.answer("Сессия не найдена.", show_alert=True)
        return

    devices = summary.found_devices if kind == "found" else summary.missing_devices
    title_prefix = "✅ Найденные устройства" if kind == "found" else "❌ Отсутствующие устройства"

    lines: list[str] = []
    if notice:
        lines.append(f"<i>{html.escape(notice)}</i>\n")
    lines.append(
        f"<b>{title_prefix} — «{html.escape(summary.session.title)}»</b> "
        f"({len(devices)} шт.)\n"
    )

    if not devices:
        empty_msg = (
            "Пока ни одно устройство не отмечено найденным."
            if kind == "found"
            else "🎉 Все устройства из реестра найдены!"
        )
        lines.append(empty_msg)
    else:
        for dev in devices[:20]:
            lines.append(
                f"• <b>{html.escape(dev.inventory_number)}</b> — {html.escape(dev.name)} "
                f"({html.escape(dev.location)}, {html.escape(dev.employee_name)})"
            )
        if len(devices) > 20:
            lines.append(f"\n<i>Показаны первые 20 из {len(devices)}. Полный список — в Excel-отчёте.</i>")

    await safe_edit_or_send(
        target,
        "\n".join(lines),
        reply_markup=session_devices_kb(
            summary.session,
            devices,
            allow_quick_mark=(kind == "missing"),
        ),
    )


@router.callback_query(SessionCB.filter(F.action == "dashboard"))
async def cb_session_dashboard(
    callback: CallbackQuery,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    await state.clear()
    await _render_dashboard(callback, repo)
    await callback.answer()


@router.callback_query(SessionCB.filter(F.action == "start"))
async def cb_session_start(
    callback: CallbackQuery,
    state: FSMContext,
    repo: InventoryRepository,
) -> None:
    active = await repo.get_active_session()
    if active is not None:
        await _render_dashboard(
            callback,
            repo,
            notice="Уже идёт активная сессия. Завершите её перед началом новой.",
        )
        await callback.answer()
        return

    await state.set_state(InventorySessionForm.waiting_title)
    await safe_edit_or_send(
        callback,
        "<b>🚀 Запуск инвентаризационной сессии</b>\n\n"
        "Введите название проверки (например: <code>Плановая проверка, декабрь 2026</code>):",
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.message(InventorySessionForm.waiting_title, F.text)
async def session_start_finish(
    message: Message, state: FSMContext, repo: InventoryRepository
) -> None:
    title = message.text.strip()
    if not title or len(title) > 120:
        await message.answer(
            "Введите название сессии (от 1 до 120 символов).",
            reply_markup=cancel_kb(),
        )
        return

    await state.clear()
    try:
        await repo.start_session(title=title, started_by=format_user_label(message.from_user))
    except ActiveSessionExistsError as exc:
        await _render_dashboard(message, repo, notice=str(exc))
        return

    await _render_dashboard(message, repo, notice="✅ Инвентаризационная сессия запущена!")


@router.callback_query(DeviceCB.filter(F.action == "mark_found"))
async def cb_mark_found_from_card(
    callback: CallbackQuery,
    callback_data: DeviceCB,
    repo: InventoryRepository,
) -> None:
    active = await repo.get_active_session()
    if active is None:
        await callback.answer("Нет активной инвентаризационной сессии.", show_alert=True)
        await show_device_card(callback, repo, callback_data.device_id)
        return

    is_new = await repo.mark_device_found(
        active.id,
        callback_data.device_id,
        found_by=format_user_label(callback.from_user),
    )
    notice = (
        f"✅ Устройство отмечено найденным в сессии «{active.title}»."
        if is_new
        else f"ℹ️ Устройство уже было отмечено в сессии «{active.title}»."
    )
    await show_device_card(callback, repo, callback_data.device_id, notice=notice)
    await callback.answer("Отмечено найденным ✅" if is_new else "Уже отмечено")


@router.callback_query(SessionMarkCB.filter())
async def cb_mark_found_from_missing_list(
    callback: CallbackQuery,
    callback_data: SessionMarkCB,
    repo: InventoryRepository,
) -> None:
    try:
        await repo.mark_device_found(
            callback_data.session_id,
            callback_data.device_id,
            found_by=format_user_label(callback.from_user),
        )
    except Exception as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await _render_session_devices(
        callback,
        repo,
        callback_data.session_id,
        kind="missing",
        notice="✅ Устройство отмечено найденным.",
    )
    await callback.answer("Отмечено ✅")


@router.callback_query(SessionCB.filter(F.action == "found"))
async def cb_session_found(
    callback: CallbackQuery,
    callback_data: SessionCB,
    repo: InventoryRepository,
) -> None:
    await _render_session_devices(callback, repo, callback_data.session_id, kind="found")
    await callback.answer()


@router.callback_query(SessionCB.filter(F.action == "missing"))
async def cb_session_missing(
    callback: CallbackQuery,
    callback_data: SessionCB,
    repo: InventoryRepository,
) -> None:
    await _render_session_devices(callback, repo, callback_data.session_id, kind="missing")
    await callback.answer()


@router.callback_query(SessionCB.filter(F.action == "finish"))
async def cb_session_finish(
    callback: CallbackQuery,
    callback_data: SessionCB,
    repo: InventoryRepository,
) -> None:
    try:
        summary = await repo.finish_session(callback_data.session_id)
    except SessionNotFoundError:
        await callback.answer("Сессия не найдена.", show_alert=True)
        return

    missing_nums = ", ".join(d.inventory_number for d in summary.missing_devices) or "нет"
    notice = (
        f"🏁 Сессия «{summary.session.title}» завершена. "
        f"Найдено: {summary.found_count}/{summary.total_expected}. "
        f"Отсутствуют: {missing_nums}."
    )
    await _render_dashboard(callback, repo, notice=notice)
    await callback.answer("Сессия завершена 🏁")


@router.callback_query(SessionCB.filter(F.action == "archive"))
async def cb_session_archive(callback: CallbackQuery, repo: InventoryRepository) -> None:
    sessions = await repo.list_sessions(limit=15)
    if not sessions:
        text = "<b>📚 Архив инвентаризаций</b>\n\nСессии ещё не проводились."
    else:
        text = (
            "<b>📚 Архив инвентаризаций</b>\n\n"
            "Выберите сессию, чтобы посмотреть итоги проверки:"
        )
    await safe_edit_or_send(callback, text, reply_markup=session_archive_kb(sessions))
    await callback.answer()


@router.callback_query(SessionCB.filter(F.action == "view"))
async def cb_session_view(
    callback: CallbackQuery,
    callback_data: SessionCB,
    repo: InventoryRepository,
) -> None:
    try:
        summary = await repo.get_session_summary(callback_data.session_id)
    except SessionNotFoundError:
        await callback.answer("Сессия не найдена.", show_alert=True)
        return

    ses = summary.session
    if ses.status == "active":
        await _render_dashboard(callback, repo)
        await callback.answer()
        return

    missing_str = (
        "\n".join(
            f"• {html.escape(d.inventory_number)} — {html.escape(d.name)} ({html.escape(d.location)})"
            for d in summary.missing_devices[:15]
        )
        or "Все устройства найдены ✅"
    )
    lines = [
        f"<b>🏁 Итоги сессии #{ses.id}: «{html.escape(ses.title)}»</b>",
        f"Начата: {html.escape(ses.started_at)} UTC ({html.escape(ses.started_by)})",
        f"Завершена: {html.escape(ses.finished_at or '—')} UTC",
        f"Результат: <b>найдено {summary.found_count} из {summary.total_expected}</b>",
        f"\n<b>Отсутствовали ({summary.missing_count}):</b>",
        missing_str,
    ]
    await safe_edit_or_send(
        callback,
        "\n".join(lines),
        reply_markup=session_archive_kb(await repo.list_sessions(limit=15)),
    )
    await callback.answer()
