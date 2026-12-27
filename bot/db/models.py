from __future__ import annotations
from dataclasses import dataclass, field

VALID_DEVICE_STATUSES = ("active", "in_repair", "written_off")
VALID_REPAIR_STATUSES = ("open", "completed")
VALID_SESSION_STATUSES = ("active", "completed")

@dataclass(frozen=True, slots=True)
class Employee:
    id: int
    full_name: str
    department: str
    position: str

@dataclass(frozen=True, slots=True)
class DeviceDetails:
    id: int
    inventory_number: str
    name: str
    model: str
    serial_number: str
    location: str
    responsible_employee_id: int
    employee_name: str
    employee_department: str
    employee_position: str
    status: str
    created_at: str
    updated_at: str
    photos_count: int = 0
    movements_count: int = 0
    repairs_count: int = 0
    open_repairs_count: int = 0


@dataclass(frozen=True, slots=True)
class DevicePhoto:
    id: int
    device_id: int
    telegram_file_id: str
    caption: str
    added_by: str
    created_at: str


@dataclass(frozen=True, slots=True)
class MovementRecord:
    id: int
    device_id: int
    old_location: str
    new_location: str
    changed_by: str
    note: str
    changed_at: str
    inventory_number: str = ""
    device_name: str = ""


@dataclass(frozen=True, slots=True)
class RepairRecord:
    id: int
    device_id: int
    description: str
    status: str
    cost: float | None
    started_at: str
    completed_at: str | None
    recorded_by: str
    inventory_number: str = ""
    device_name: str = ""


@dataclass(frozen=True, slots=True)
class InventorySession:
    id: int
    title: str
    status: str
    started_by: str
    started_at: str
    finished_at: str | None


@dataclass(frozen=True, slots=True)
class SessionSummary:
    session: InventorySession
    found_devices: list[DeviceDetails] = field(default_factory=list)
    missing_devices: list[DeviceDetails] = field(default_factory=list)

    @property
    def total_expected(self) -> int:
        return len(self.found_devices) + len(self.missing_devices)

    @property
    def found_count(self) -> int:
        return len(self.found_devices)

    @property
    def missing_count(self) -> int:
        return len(self.missing_devices)


@dataclass(frozen=True, slots=True)
class SessionExportRow:
    session: InventorySession
    found_count: int
    total_expected: int
    missing_inventory_numbers: list[str]


@dataclass(frozen=True, slots=True)
class ExportBundle:
    devices: list[DeviceDetails]
    movements: list[MovementRecord]
    repairs: list[RepairRecord]
    sessions: list[SessionExportRow]
