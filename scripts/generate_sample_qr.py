from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from bot.config import load_config
from bot.db import InventoryRepository, init_db, seed_demo_data
from bot.services import build_device_deep_link, generate_labels_pdf, generate_qr_png


async def _run(bot_username: str | None, inv_number: str, out_dir: Path, with_pdf: bool) -> None:
    config = load_config(require_token=False)
    username = (bot_username or config.bot_username).strip().lstrip("@")

    await init_db(config.db_path)
    repo = InventoryRepository(config.db_path)
    await seed_demo_data(repo)

    device = await repo.get_device_by_inventory_number(inv_number)
    if device is None:
        raise SystemExit(f"Устройство {inv_number} не найдено в БД ({config.db_path}).")

    out_dir.mkdir(parents=True, exist_ok=True)
    url = build_device_deep_link(username, device.inventory_number)
    qr_bytes = generate_qr_png(url, device.inventory_number, f"{device.name} {device.model}")

    qr_path = out_dir / f"sample_qr_{device.inventory_number}.png"
    qr_path.write_bytes(qr_bytes)
    print(f"QR-код сохранён: {qr_path.resolve()}")
    print(f"Deep link: {url}")

    if with_pdf:
        devices = await repo.list_devices(exclude_written_off=True)
        pdf_bytes = generate_labels_pdf(devices, username)
        pdf_path = out_dir / "sample_labels.pdf"
        pdf_path.write_bytes(pdf_bytes)
        print(f"PDF с этикетками ({len(devices)} шт.) сохранён: {pdf_path.resolve()}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Генерация примера QR-кода устройства для отчёта по практике."
    )
    parser.add_argument(
        "--bot-username",
        default=None,
        help="Username Telegram-бота без @ (по умолчанию берётся из .env BOT_USERNAME).",
    )
    parser.add_argument(
        "--inv",
        default="INV-0001",
        help="Инвентарный номер устройства (по умолчанию INV-0001).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("artifacts"),
        help="Каталог для сохранения файлов (по умолчанию artifacts/).",
    )
    parser.add_argument(
        "--with-pdf",
        action="store_true",
        help="Дополнительно сгенерировать пример PDF-листа с этикетками всех устройств.",
    )
    args = parser.parse_args()
    asyncio.run(_run(args.bot_username, args.inv, args.out_dir, args.with_pdf))


if __name__ == "__main__":
    main()
