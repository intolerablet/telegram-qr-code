from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass(frozen=True, slots=True)
class Config:
    bot_token: str
    db_path: Path
    bot_username: str
    auto_seed_demo: bool


def load_config(require_token: bool = True, env_path: Path | None = None) -> Config:
    load_dotenv(dotenv_path=env_path)

    token = os.getenv("BOT_TOKEN", "").strip()
    if require_token and (not token or token == "your_telegram_bot_token_here"):
        raise RuntimeError(
            "Не задан BOT_TOKEN. Скопируйте .env.example в .env и укажите "
            "токен Telegram-бота, полученный у @BotFather."
        )

    db_path = Path(os.getenv("DB_PATH", "data/inventory.db").strip() or "data/inventory.db")
    bot_username = os.getenv("BOT_USERNAME", "inventory_demo_bot").strip().lstrip("@")
    auto_seed_demo = _parse_bool(os.getenv("AUTO_SEED_DEMO"), default=True)

    return Config(
        bot_token=token,
        db_path=db_path,
        bot_username=bot_username or "inventory_demo_bot",
        auto_seed_demo=auto_seed_demo,
    )
