from __future__ import annotations
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
import aiosqlite

from bot.db.connection import open_connection
from bot.db.models import (
    VALID_DEVICE_STATUSES,
    DeviceDetails,
    DevicePhoto,
    Employee,
    ExportBundle,
    InventorySession,
    MovementRecord,
    RepairRecord,
    SessionExportRow,
    SessionSummary,
)


class InventoryError(Exception):
    pass


class DuplicateSerialError(InventoryError):
    pass


class DeviceNotFoundError(InventoryError):
    pass


class RepairNotFoundError(InventoryError):
    pass


class SessionNotFoundError(InventoryError):
    pass


class ActiveSessionExistsError(InventoryError):
    pass


def utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
_DEVICE_SELECT = """
SELECT
    d.id,
    d.inventory_number,
    d.name,
    d.model,
    d.serial_number,
    d.location,
    d.responsible_employee_id,
    e.full_name AS employee_name,
    e.department AS employee_department,
    e.position AS employee_position,
    d.status,
    d.created_at,
    d.updated_at,
    (SELECT COUNT(*) FROM device_photos p WHERE p.device_id = d.id) AS photos_count,
    (SELECT COUNT(*) FROM movement_history m WHERE m.device_id = d.id) AS movements_count,
    (SELECT COUNT(*) FROM repairs r WHERE r.device_id = d.id) AS repairs_count,
    (SELECT COUNT(*) FROM repairs r WHERE r.device_id = d.id AND r.status = 'open') AS open_repairs_count
FROM devices d
JOIN employees e ON e.id = d.responsible_employee_id
"""


def _row_to_employee(row: aiosqlite.Row) -> Employee:
    return Employee(
        id=int(row["id"]),
        full_name=str(row["full_name"]),
        department=str(row["department"]),
        position=str(row["position"]),
    )


def _row_to_device_details(row: aiosqlite.Row) -> DeviceDetails:
    return DeviceDetails(
        id=int(row["id"]),
        inventory_number=str(row["inventory_number"]),
        name=str(row["name"]),
        model=str(row["model"]),
        serial_number=str(row["serial_number"]),
        location=str(row["location"]),
        responsible_employee_id=int(row["responsible_employee_id"]),
        employee_name=str(row["employee_name"]),
        employee_department=str(row["employee_department"]),
        employee_position=str(row["employee_position"]),
        status=str(row["status"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        photos_count=int(row["photos_count"]),
        movements_count=int(row["movements_count"]),
        repairs_count=int(row["repairs_count"]),
        open_repairs_count=int(row["open_repairs_count"]),
    )


def _row_to_session(row: aiosqlite.Row) -> InventorySession:
    return InventorySession(
        id=int(row["id"]),
        title=str(row["title"]),
        status=str(row["status"]),
        started_by=str(row["started_by"]),
        started_at=str(row["started_at"]),
        finished_at=str(row["finished_at"]) if row["finished_at"] is not None else None,
    )


class InventoryRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
    async def ensure_employees(self, employees: Iterable[tuple[str, str, str]]) -> list[Employee]:
        async with open_connection(self.db_path) as conn:
            for full_name, department, position in employees:
                await conn.execute(
                    """
                    INSERT OR IGNORE INTO employees (full_name, department, position)
                    VALUES (?, ?, ?)
                    """,
                    (full_name.strip(), department.strip(), position.strip()),
                )
            await conn.commit()
        return await self.list_employees()

    async def list_employees(self) -> list[Employee]:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                "SELECT id, full_name, department, position FROM employees ORDER BY id ASC"
            )
            rows = await cursor.fetchall()
            return [_row_to_employee(r) for r in rows]

    async def get_employee(self, employee_id: int) -> Employee | None:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                "SELECT id, full_name, department, position FROM employees WHERE id = ?",
                (employee_id,),
            )
            row = await cursor.fetchone()
            return _row_to_employee(row) if row else None
    async def serial_exists(self, serial_number: str, exclude_device_id: int | None = None) -> bool:
        cleaned = serial_number.strip()
        async with open_connection(self.db_path) as conn:
            if exclude_device_id is None:
                cursor = await conn.execute(
                    "SELECT 1 FROM devices WHERE py_lower(serial_number) = py_lower(?) LIMIT 1",
                    (cleaned,),
                )
            else:
                cursor = await conn.execute(
                    """
                    SELECT 1 FROM devices
                    WHERE py_lower(serial_number) = py_lower(?) AND id != ?
                    LIMIT 1
                    """,
                    (cleaned, exclude_device_id),
                )
            return await cursor.fetchone() is not None

    async def create_device(
        self,
        *,
        name: str,
        model: str,
        serial_number: str,
        location: str,
        responsible_employee_id: int,
        status: str = "active",
    ) -> DeviceDetails:
        if status not in VALID_DEVICE_STATUSES:
            raise ValueError(f"Недопустимый статус устройства: {status}")

        cleaned_serial = serial_number.strip()
        now = utc_now_str()

        async with open_connection(self.db_path) as conn:
            await conn.execute("BEGIN IMMEDIATE")
            try:
                dup_cur = await conn.execute(
                    "SELECT 1 FROM devices WHERE py_lower(serial_number) = py_lower(?) LIMIT 1",
                    (cleaned_serial,),
                )
                if await dup_cur.fetchone() is not None:
                    raise DuplicateSerialError(
                        f"Устройство с серийным номером «{cleaned_serial}» уже существует."
                    )

                seq_cur = await conn.execute(
                    """
                    SELECT COALESCE(MAX(CAST(SUBSTR(inventory_number, 5) AS INTEGER)), 0)
                    FROM devices
                    WHERE inventory_number LIKE 'INV-%'
                    """
                )
                max_num = int((await seq_cur.fetchone())[0])
                inventory_number = f"INV-{max_num + 1:04d}"

                cur = await conn.execute(
                    """
                    INSERT INTO devices (
                        inventory_number, name, model, serial_number, location,
                        responsible_employee_id, status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        inventory_number,
                        name.strip(),
                        model.strip(),
                        cleaned_serial,
                        location.strip(),
                        responsible_employee_id,
                        status,
                        now,
                        now,
                    ),
                )
                device_id = int(cur.lastrowid)
                await conn.commit()
            except sqlite3.IntegrityError as exc:
                await conn.rollback()
                if "serial_number" in str(exc):
                    raise DuplicateSerialError(
                        f"Устройство с серийным номером «{cleaned_serial}» уже существует."
                    ) from exc
                raise
            except Exception:
                await conn.rollback()
                raise

        device = await self.get_device_by_id(device_id)
        if device is None:
            raise DeviceNotFoundError(f"Не удалось прочитать созданное устройство #{device_id}")
        return device

    async def get_device_by_id(self, device_id: int) -> DeviceDetails | None:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(f"{_DEVICE_SELECT} WHERE d.id = ?", (device_id,))
            row = await cursor.fetchone()
            return _row_to_device_details(row) if row else None

    async def get_device_by_inventory_number(self, inventory_number: str) -> DeviceDetails | None:
        normalized = inventory_number.strip().upper()
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                f"{_DEVICE_SELECT} WHERE UPPER(d.inventory_number) = ?",
                (normalized,),
            )
            row = await cursor.fetchone()
            return _row_to_device_details(row) if row else None

    async def count_devices(self) -> int:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute("SELECT COUNT(*) FROM devices")
            return int((await cursor.fetchone())[0])

    async def list_devices(
        self,
        *,
        limit: int | None = None,
        offset: int = 0,
        exclude_written_off: bool = False,
    ) -> list[DeviceDetails]:
        where_clause = "WHERE d.status != 'written_off'" if exclude_written_off else ""
        sql = f"{_DEVICE_SELECT} {where_clause} ORDER BY d.id ASC"
        params: list[object] = []
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])

        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(sql, params)
            rows = await cursor.fetchall()
            return [_row_to_device_details(r) for r in rows]

    async def search_devices(self, query: str, limit: int = 20) -> list[DeviceDetails]:
        pattern = f"%{query.strip().lower()}%"
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                f"""
                {_DEVICE_SELECT}
                WHERE py_lower(d.inventory_number) LIKE ?
                   OR py_lower(d.name) LIKE ?
                   OR py_lower(d.model) LIKE ?
                   OR py_lower(d.serial_number) LIKE ?
                   OR py_lower(d.location) LIKE ?
                   OR py_lower(e.full_name) LIKE ?
                ORDER BY d.id ASC
                LIMIT ?
                """,
                (pattern, pattern, pattern, pattern, pattern, pattern, limit),
            )
            rows = await cursor.fetchall()
            return [_row_to_device_details(r) for r in rows]

    async def update_device_location(
        self,
        device_id: int,
        new_location: str,
        changed_by: str,
        note: str = "",
    ) -> tuple[DeviceDetails, bool]:
        cleaned_loc = new_location.strip()
        if not cleaned_loc:
            raise ValueError("Местоположение не может быть пустым.")

        now = utc_now_str()
        async with open_connection(self.db_path) as conn:
            await conn.execute("BEGIN IMMEDIATE")
            try:
                cur = await conn.execute(
                    "SELECT location FROM devices WHERE id = ?", (device_id,)
                )
                row = await cur.fetchone()
                if row is None:
                    raise DeviceNotFoundError(f"Устройство #{device_id} не найдено.")

                old_location = str(row["location"])
                if old_location == cleaned_loc:
                    await conn.rollback()
                    device = await self.get_device_by_id(device_id)
                    assert device is not None
                    return device, False

                await conn.execute(
                    "UPDATE devices SET location = ?, updated_at = ? WHERE id = ?",
                    (cleaned_loc, now, device_id),
                )
                await conn.execute(
                    """
                    INSERT INTO movement_history (
                        device_id, old_location, new_location, changed_by, note, changed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (device_id, old_location, cleaned_loc, changed_by.strip(), note.strip(), now),
                )
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise

        updated = await self.get_device_by_id(device_id)
        if updated is None:
            raise DeviceNotFoundError(f"Устройство #{device_id} не найдено.")
        return updated, True

    async def update_device_field(
        self,
        device_id: int,
        field: str,
        value: str | int,
    ) -> DeviceDetails:
        allowed_fields = {
            "name",
            "model",
            "serial_number",
            "responsible_employee_id",
            "status",
        }
        if field not in allowed_fields:
            raise ValueError(f"Поле «{field}» недоступно для редактирования.")

        if field == "status" and value not in VALID_DEVICE_STATUSES:
            raise ValueError(f"Недопустимый статус: {value}")

        cleaned_value: str | int = value.strip() if isinstance(value, str) else int(value)
        if isinstance(cleaned_value, str) and not cleaned_value:
            raise ValueError("Значение поля не может быть пустым.")

        now = utc_now_str()
        async with open_connection(self.db_path) as conn:
            await conn.execute("BEGIN IMMEDIATE")
            try:
                exists_cur = await conn.execute("SELECT 1 FROM devices WHERE id = ?", (device_id,))
                if await exists_cur.fetchone() is None:
                    raise DeviceNotFoundError(f"Устройство #{device_id} не найдено.")

                if field == "serial_number":
                    dup_cur = await conn.execute(
                        """
                        SELECT 1 FROM devices
                        WHERE py_lower(serial_number) = py_lower(?) AND id != ?
                        LIMIT 1
                        """,
                        (str(cleaned_value), device_id),
                    )
                    if await dup_cur.fetchone() is not None:
                        raise DuplicateSerialError(
                            f"Серийный номер «{cleaned_value}» уже используется другим устройством."
                        )

                await conn.execute(
                    f"UPDATE devices SET {field} = ?, updated_at = ? WHERE id = ?",
                    (cleaned_value, now, device_id),
                )
                await conn.commit()
            except sqlite3.IntegrityError as exc:
                await conn.rollback()
                if "serial_number" in str(exc):
                    raise DuplicateSerialError(
                        f"Серийный номер «{cleaned_value}» уже используется."
                    ) from exc
                raise
            except Exception:
                await conn.rollback()
                raise

        updated = await self.get_device_by_id(device_id)
        if updated is None:
            raise DeviceNotFoundError(f"Устройство #{device_id} не найдено.")
        return updated

    async def add_photo(
        self,
        device_id: int,
        telegram_file_id: str,
        added_by: str,
        caption: str = "",
    ) -> DevicePhoto:
        now = utc_now_str()
        async with open_connection(self.db_path) as conn:
            cur = await conn.execute(
                """
                INSERT INTO device_photos (device_id, telegram_file_id, caption, added_by, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (device_id, telegram_file_id.strip(), caption.strip(), added_by.strip(), now),
            )
            photo_id = int(cur.lastrowid)
            await conn.commit()

        return DevicePhoto(
            id=photo_id,
            device_id=device_id,
            telegram_file_id=telegram_file_id.strip(),
            caption=caption.strip(),
            added_by=added_by.strip(),
            created_at=now,
        )

    async def list_photos(self, device_id: int) -> list[DevicePhoto]:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                """
                SELECT id, device_id, telegram_file_id, caption, added_by, created_at
                FROM device_photos
                WHERE device_id = ?
                ORDER BY id DESC
                """,
                (device_id,),
            )
            rows = await cursor.fetchall()
            return [
                DevicePhoto(
                    id=int(r["id"]),
                    device_id=int(r["device_id"]),
                    telegram_file_id=str(r["telegram_file_id"]),
                    caption=str(r["caption"]),
                    added_by=str(r["added_by"]),
                    created_at=str(r["created_at"]),
                )
                for r in rows
            ]

    async def list_movements(
        self, device_id: int | None = None, limit: int | None = 15
    ) -> list[MovementRecord]:
        sql = """
        SELECT
            m.id, m.device_id, m.old_location, m.new_location,
            m.changed_by, m.note, m.changed_at,
            d.inventory_number, d.name AS device_name
        FROM movement_history m
        JOIN devices d ON d.id = m.device_id
        """
        params: list[object] = []
        if device_id is not None:
            sql += " WHERE m.device_id = ?"
            params.append(device_id)
        sql += " ORDER BY m.id DESC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(sql, params)
            rows = await cursor.fetchall()
            return [
                MovementRecord(
                    id=int(r["id"]),
                    device_id=int(r["device_id"]),
                    old_location=str(r["old_location"]),
                    new_location=str(r["new_location"]),
                    changed_by=str(r["changed_by"]),
                    note=str(r["note"]),
                    changed_at=str(r["changed_at"]),
                    inventory_number=str(r["inventory_number"]),
                    device_name=str(r["device_name"]),
                )
                for r in rows
            ]

    async def add_repair(
        self,
        device_id: int,
        description: str,
        recorded_by: str,
        cost: float | None = None,
        status: str = "open",
    ) -> RepairRecord:
        if cost is not None and cost < 0:
            raise ValueError("Стоимость ремонта не может быть отрицательной.")
        if status not in ("open", "completed"):
            raise ValueError(f"Недопустимый статус ремонта: {status}")

        now = utc_now_str()
        completed_at = now if status == "completed" else None

        async with open_connection(self.db_path) as conn:
            await conn.execute("BEGIN IMMEDIATE")
            try:
                dev_cur = await conn.execute(
                    "SELECT status, inventory_number, name FROM devices WHERE id = ?",
                    (device_id,),
                )
                dev_row = await dev_cur.fetchone()
                if dev_row is None:
                    raise DeviceNotFoundError(f"Устройство #{device_id} не найдено.")

                cur = await conn.execute(
                    """
                    INSERT INTO repairs (
                        device_id, description, status, cost, started_at, completed_at, recorded_by
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        device_id,
                        description.strip(),
                        status,
                        cost,
                        now,
                        completed_at,
                        recorded_by.strip(),
                    ),
                )
                repair_id = int(cur.lastrowid)

                if status == "open" and dev_row["status"] != "written_off":
                    await conn.execute(
                        "UPDATE devices SET status = 'in_repair', updated_at = ? WHERE id = ?",
                        (now, device_id),
                    )
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise

        return RepairRecord(
            id=repair_id,
            device_id=device_id,
            description=description.strip(),
            status=status,
            cost=cost,
            started_at=now,
            completed_at=completed_at,
            recorded_by=recorded_by.strip(),
            inventory_number=str(dev_row["inventory_number"]),
            device_name=str(dev_row["name"]),
        )

    async def complete_repair(self, repair_id: int) -> RepairRecord:
        now = utc_now_str()
        async with open_connection(self.db_path) as conn:
            await conn.execute("BEGIN IMMEDIATE")
            try:
                cur = await conn.execute(
                    """
                    SELECT r.*, d.inventory_number, d.name AS device_name, d.status AS device_status
                    FROM repairs r
                    JOIN devices d ON d.id = r.device_id
                    WHERE r.id = ?
                    """,
                    (repair_id,),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RepairNotFoundError(f"Ремонт #{repair_id} не найден.")

                device_id = int(row["device_id"])
                await conn.execute(
                    "UPDATE repairs SET status = 'completed', completed_at = ? WHERE id = ?",
                    (now, repair_id),
                )

                open_cur = await conn.execute(
                    "SELECT COUNT(*) FROM repairs WHERE device_id = ? AND status = 'open'",
                    (device_id,),
                )
                remaining_open = int((await open_cur.fetchone())[0])
                if remaining_open == 0 and row["device_status"] == "in_repair":
                    await conn.execute(
                        "UPDATE devices SET status = 'active', updated_at = ? WHERE id = ?",
                        (now, device_id),
                    )
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise

        return RepairRecord(
            id=repair_id,
            device_id=device_id,
            description=str(row["description"]),
            status="completed",
            cost=float(row["cost"]) if row["cost"] is not None else None,
            started_at=str(row["started_at"]),
            completed_at=now,
            recorded_by=str(row["recorded_by"]),
            inventory_number=str(row["inventory_number"]),
            device_name=str(row["device_name"]),
        )

    async def list_repairs(
        self, device_id: int | None = None, limit: int | None = 20
    ) -> list[RepairRecord]:
        sql = """
        SELECT
            r.id, r.device_id, r.description, r.status, r.cost,
            r.started_at, r.completed_at, r.recorded_by,
            d.inventory_number, d.name AS device_name
        FROM repairs r
        JOIN devices d ON d.id = r.device_id
        """
        params: list[object] = []
        if device_id is not None:
            sql += " WHERE r.device_id = ?"
            params.append(device_id)
        sql += " ORDER BY r.id DESC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(sql, params)
            rows = await cursor.fetchall()
            return [
                RepairRecord(
                    id=int(r["id"]),
                    device_id=int(r["device_id"]),
                    description=str(r["description"]),
                    status=str(r["status"]),
                    cost=float(r["cost"]) if r["cost"] is not None else None,
                    started_at=str(r["started_at"]),
                    completed_at=str(r["completed_at"]) if r["completed_at"] is not None else None,
                    recorded_by=str(r["recorded_by"]),
                    inventory_number=str(r["inventory_number"]),
                    device_name=str(r["device_name"]),
                )
                for r in rows
            ]


    async def get_active_session(self) -> InventorySession | None:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                """
                SELECT id, title, status, started_by, started_at, finished_at
                FROM inventory_sessions
                WHERE status = 'active'
                ORDER BY id DESC
                LIMIT 1
                """
            )
            row = await cursor.fetchone()
            return _row_to_session(row) if row else None

    async def get_session(self, session_id: int) -> InventorySession | None:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                """
                SELECT id, title, status, started_by, started_at, finished_at
                FROM inventory_sessions
                WHERE id = ?
                """,
                (session_id,),
            )
            row = await cursor.fetchone()
            return _row_to_session(row) if row else None

    async def list_sessions(self, limit: int = 20) -> list[InventorySession]:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                """
                SELECT id, title, status, started_by, started_at, finished_at
                FROM inventory_sessions
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = await cursor.fetchall()
            return [_row_to_session(r) for r in rows]

    async def start_session(self, title: str, started_by: str) -> InventorySession:
        cleaned_title = title.strip()
        if not cleaned_title:
            raise ValueError("Название сессии не может быть пустым.")

        now = utc_now_str()
        async with open_connection(self.db_path) as conn:
            await conn.execute("BEGIN IMMEDIATE")
            try:
                active_cur = await conn.execute(
                    "SELECT id FROM inventory_sessions WHERE status = 'active' LIMIT 1"
                )
                if await active_cur.fetchone() is not None:
                    raise ActiveSessionExistsError(
                        "Уже запущена активная инвентаризационная сессия. Сначала завершите её."
                    )

                cur = await conn.execute(
                    """
                    INSERT INTO inventory_sessions (title, status, started_by, started_at)
                    VALUES (?, 'active', ?, ?)
                    """,
                    (cleaned_title, started_by.strip(), now),
                )
                session_id = int(cur.lastrowid)
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise

        return InventorySession(
            id=session_id,
            title=cleaned_title,
            status="active",
            started_by=started_by.strip(),
            started_at=now,
            finished_at=None,
        )

    async def mark_device_found(
        self, session_id: int, device_id: int, found_by: str
    ) -> bool:
        now = utc_now_str()
        async with open_connection(self.db_path) as conn:
            ses_cur = await conn.execute(
                "SELECT status FROM inventory_sessions WHERE id = ?", (session_id,)
            )
            ses_row = await ses_cur.fetchone()
            if ses_row is None:
                raise SessionNotFoundError(f"Сессия #{session_id} не найдена.")
            if ses_row["status"] != "active":
                raise InventoryError("Нельзя отмечать технику в завершённой сессии.")

            cur = await conn.execute(
                """
                INSERT OR IGNORE INTO inventory_session_items (session_id, device_id, found_by, found_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, device_id, found_by.strip(), now),
            )
            await conn.commit()
            return cur.rowcount > 0

    async def is_device_found_in_session(self, session_id: int, device_id: int) -> bool:
        async with open_connection(self.db_path) as conn:
            cursor = await conn.execute(
                """
                SELECT 1 FROM inventory_session_items
                WHERE session_id = ? AND device_id = ?
                LIMIT 1
                """,
                (session_id, device_id),
            )
            return await cursor.fetchone() is not None

    async def get_session_summary(self, session_id: int) -> SessionSummary:
        session = await self.get_session(session_id)
        if session is None:
            raise SessionNotFoundError(f"Сессия #{session_id} не найдена.")

        async with open_connection(self.db_path) as conn:
            found_cur = await conn.execute(
                f"""
                {_DEVICE_SELECT}
                JOIN inventory_session_items si ON si.device_id = d.id
                WHERE si.session_id = ?
                ORDER BY d.id ASC
                """,
                (session_id,),
            )
            found_rows = await found_cur.fetchall()
            found_devices = [_row_to_device_details(r) for r in found_rows]
            found_ids = {d.id for d in found_devices}

            expected_cur = await conn.execute(
                f"{_DEVICE_SELECT} WHERE d.status != 'written_off' ORDER BY d.id ASC"
            )
            expected_rows = await expected_cur.fetchall()
            missing_devices = [
                _row_to_device_details(r)
                for r in expected_rows
                if int(r["id"]) not in found_ids
            ]

        return SessionSummary(
            session=session,
            found_devices=found_devices,
            missing_devices=missing_devices,
        )

    async def finish_session(self, session_id: int) -> SessionSummary:
        now = utc_now_str()
        async with open_connection(self.db_path) as conn:
            cur = await conn.execute(
                """
                UPDATE inventory_sessions
                SET status = 'completed', finished_at = ?
                WHERE id = ? AND status = 'active'
                """,
                (now, session_id),
            )
            await conn.commit()
            if cur.rowcount == 0:
                existing = await self.get_session(session_id)
                if existing is None:
                    raise SessionNotFoundError(f"Сессия #{session_id} не найдена.")
        return await self.get_session_summary(session_id)

    async def get_export_bundle(self) -> ExportBundle:
        devices = await self.list_devices(limit=None)
        movements = await self.list_movements(device_id=None, limit=None)
        repairs = await self.list_repairs(device_id=None, limit=None)
        sessions = await self.list_sessions(limit=100)

        session_rows: list[SessionExportRow] = []
        for session in sessions:
            summary = await self.get_session_summary(session.id)
            session_rows.append(
                SessionExportRow(
                    session=session,
                    found_count=summary.found_count,
                    total_expected=summary.total_expected,
                    missing_inventory_numbers=[d.inventory_number for d in summary.missing_devices],
                )
            )

        return ExportBundle(
            devices=devices,
            movements=movements,
            repairs=repairs,
            sessions=session_rows,
        )
