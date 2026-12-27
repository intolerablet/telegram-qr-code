from __future__ import annotations

from bot.db.repository import InventoryRepository


DEFAULT_EMPLOYEES: tuple[tuple[str, str, str], ...] = (
    ("Иванов Алексей Сергеевич", "ИТ-отдел", "Системный администратор"),
    ("Петрова Елена Викторовна", "Бухгалтерия", "Ведущий бухгалтер"),
    ("Сидоров Дмитрий Михайлович", "Учебный корпус", "Инженер мультимедиа"),
    ("Козлова Ольга Николаевна", "Администрация", "Специалист по закупкам"),
    ("Морозов Игорь Павлович", "Лаборатория", "Инженер-лаборант"),
)

DEMO_DEVICES: tuple[dict[str, object], ...] = (
    {
        "name": "Ноутбук",
        "model": "Lenovo ThinkPad E14",
        "serial_number": "SN-LNV-2026-001",
        "location": "Кабинет 204",
        "employee_index": 0,
    },
    {
        "name": "Монитор",
        "model": "Dell P2422H",
        "serial_number": "SN-DLL-2026-002",
        "location": "Кабинет 204",
        "employee_index": 0,
    },
    {
        "name": "МФУ",
        "model": "HP LaserJet Pro M428fdw",
        "serial_number": "SN-HPL-2026-003",
        "location": "Кабинет 105",
        "employee_index": 1,
    },
    {
        "name": "Проектор",
        "model": "Epson EB-X49",
        "serial_number": "SN-EPS-2026-004",
        "location": "Аудитория 310",
        "employee_index": 2,
    },
    {
        "name": "Ноутбук",
        "model": "ASUS VivoBook 15",
        "serial_number": "SN-ASU-2026-005",
        "location": "Кабинет 112",
        "employee_index": 3,
    },
    {
        "name": "Осциллограф",
        "model": "Rigol DS1054Z",
        "serial_number": "SN-RGL-2026-006",
        "location": "Лаборатория 401",
        "employee_index": 4,
    },
)


async def seed_employees(repo: InventoryRepository) -> int:
    employees = await repo.ensure_employees(DEFAULT_EMPLOYEES)
    return len(employees)


async def seed_demo_data(repo: InventoryRepository) -> int:
    employees = await repo.ensure_employees(DEFAULT_EMPLOYEES)
    if await repo.count_devices() > 0:
        return 0

    created = []
    for item in DEMO_DEVICES:
        emp = employees[int(item["employee_index"])]
        device = await repo.create_device(
            name=str(item["name"]),
            model=str(item["model"]),
            serial_number=str(item["serial_number"]),
            location=str(item["location"]),
            responsible_employee_id=emp.id,
        )
        created.append(device)

    await repo.update_device_location(
        created[3].id,
        "Аудитория 312",
        changed_by="seed (Иванов А.С.)",
        note="Перенос проектора на время конференции",
    )
    await repo.update_device_location(
        created[3].id,
        "Аудитория 310",
        changed_by="seed (Сидоров Д.М.)",
        note="Возврат в штатную аудиторию",
    )

    await repo.add_repair(
        created[2].id,
        description="Замена термоплёнки и профилактическая чистка",
        cost=4500.0,
        recorded_by="seed (Петрова Е.В.)",
        status="completed",
    )

    return len(created)
