from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from bot.db.models import ExportBundle


DEVICE_STATUS_RU = {
    "active": "Активно",
    "in_repair": "В ремонте",
    "written_off": "Списано",
}

REPAIR_STATUS_RU = {
    "open": "Открыт",
    "completed": "Завершён",
}

SESSION_STATUS_RU = {
    "active": "Активна",
    "completed": "Завершена",
}

_HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
_HEADER_ALIGNMENT = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _style_sheet(ws: Worksheet, headers: list[str], rows: list[list[object]], autofilter: bool = False) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = _HEADER_ALIGNMENT

    for row in rows:
        ws.append(row)

    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 24

    if autofilter and headers:
        last_col = get_column_letter(len(headers))
        ws.auto_filter.ref = f"A1:{last_col}{max(len(rows) + 1, 1)}"

    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = len(str(headers[col_idx - 1]))
        for row_idx in range(2, len(rows) + 2):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 48)


def generate_excel_report(bundle: ExportBundle) -> bytes:
    wb = Workbook()

    ws_devices = wb.active
    ws_devices.title = "Оборудование"
    _style_sheet(
        ws_devices,
        headers=[
            "Инв. номер",
            "Название",
            "Модель",
            "Серийный номер",
            "Местоположение",
            "Ответственный",
            "Отдел",
            "Статус",
            "Фото",
            "Перемещений",
            "Ремонтов",
            "Дата добавления (UTC)",
            "Обновлено (UTC)",
        ],
        rows=[
            [
                d.inventory_number,
                d.name,
                d.model,
                d.serial_number,
                d.location,
                d.employee_name,
                d.employee_department,
                DEVICE_STATUS_RU.get(d.status, d.status),
                d.photos_count,
                d.movements_count,
                d.repairs_count,
                d.created_at,
                d.updated_at,
            ]
            for d in bundle.devices
        ],
        autofilter=True,
    )

    ws_moves = wb.create_sheet(title="Перемещения")
    _style_sheet(
        ws_moves,
        headers=[
            "Инв. номер",
            "Устройство",
            "Прежнее место",
            "Новое место",
            "Кто изменил",
            "Комментарий",
            "Дата (UTC)",
        ],
        rows=[
            [
                m.inventory_number,
                m.device_name,
                m.old_location,
                m.new_location,
                m.changed_by,
                m.note,
                m.changed_at,
            ]
            for m in bundle.movements
        ],
    )

    ws_repairs = wb.create_sheet(title="Ремонты")
    _style_sheet(
        ws_repairs,
        headers=[
            "ID",
            "Инв. номер",
            "Устройство",
            "Описание работ",
            "Статус",
            "Стоимость, руб.",
            "Начат (UTC)",
            "Завершён (UTC)",
            "Записал",
        ],
        rows=[
            [
                r.id,
                r.inventory_number,
                r.device_name,
                r.description,
                REPAIR_STATUS_RU.get(r.status, r.status),
                r.cost if r.cost is not None else "",
                r.started_at,
                r.completed_at or "",
                r.recorded_by,
            ]
            for r in bundle.repairs
        ],
    )

    ws_sessions = wb.create_sheet(title="Инвентаризации")
    _style_sheet(
        ws_sessions,
        headers=[
            "ID",
            "Название сессии",
            "Статус",
            "Запустил",
            "Начата (UTC)",
            "Завершена (UTC)",
            "Найдено",
            "Всего к проверке",
            "Отсутствующие инв. номера",
        ],
        rows=[
            [
                s.session.id,
                s.session.title,
                SESSION_STATUS_RU.get(s.session.status, s.session.status),
                s.session.started_by,
                s.session.started_at,
                s.session.finished_at or "",
                s.found_count,
                s.total_expected,
                ", ".join(s.missing_inventory_numbers),
            ]
            for s in bundle.sessions
        ],
    )

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
