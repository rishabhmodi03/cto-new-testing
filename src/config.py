from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


@dataclass(slots=True)
class BotConfig:
    token: str
    guild_id: int
    general_channel_id: int
    verified_role_id: int
    database_path: Path
    check_interval_hours: float
    inactivity_days: int
    general_active_window_hours: float
    general_active_min_messages: int
    general_active_min_unique_authors: int
    notify_batch_size: int
    notify_cooldown_hours: float


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Environment variable '{name}' is required.")
    return value


def _get_int(name: str, default: Optional[int] = None) -> int:
    value = os.getenv(name)
    if value is None or value == "":
        if default is None:
            raise ValueError(f"Environment variable '{name}' is required and must be an integer.")
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"Environment variable '{name}' must be an integer.") from exc


def _get_float(name: str, default: Optional[float] = None) -> float:
    value = os.getenv(name)
    if value is None or value == "":
        if default is None:
            raise ValueError(f"Environment variable '{name}' is required and must be a number.")
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"Environment variable '{name}' must be numeric.") from exc


def load_config() -> BotConfig:
    load_dotenv()

    token = _require_env("DISCORD_TOKEN")
    guild_id = _get_int("GUILD_ID")
    general_channel_id = _get_int("GENERAL_CHANNEL_ID")
    verified_role_id = _get_int("VERIFIED_ROLE_ID")

    database_path_value = os.getenv("DATABASE_PATH", "./data/bot.db")
    database_path = Path(database_path_value)

    check_interval_hours = _get_float("CHECK_INTERVAL_HOURS", 24.0)
    inactivity_days = _get_int("INACTIVITY_DAYS", 14)
    general_active_window_hours = _get_float("GENERAL_ACTIVE_WINDOW_HOURS", 6.0)
    general_active_min_messages = _get_int("GENERAL_ACTIVE_MIN_MESSAGES", 20)
    general_active_min_unique_authors = _get_int("GENERAL_ACTIVE_MIN_UNIQUE_AUTHORS", 5)
    notify_batch_size = _get_int("NOTIFY_BATCH_SIZE", 10)
    notify_cooldown_hours = _get_float("NOTIFY_COOLDOWN_HOURS", 24.0)

    return BotConfig(
        token=token,
        guild_id=guild_id,
        general_channel_id=general_channel_id,
        verified_role_id=verified_role_id,
        database_path=database_path,
        check_interval_hours=check_interval_hours,
        inactivity_days=inactivity_days,
        general_active_window_hours=general_active_window_hours,
        general_active_min_messages=general_active_min_messages,
        general_active_min_unique_authors=general_active_min_unique_authors,
        notify_batch_size=notify_batch_size,
        notify_cooldown_hours=notify_cooldown_hours,
    )
