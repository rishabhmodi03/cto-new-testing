from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Sequence, Tuple

import discord

from .db import Database


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


async def get_general_activity_stats(db: Database, channel_id: int, window_hours: float) -> Tuple[int, int]:
    since = _now_utc() - timedelta(hours=window_hours)
    return await db.fetch_general_activity_stats(channel_id, since.isoformat())


async def is_general_active(
    db: Database,
    channel_id: int,
    window_hours: float,
    min_messages: int,
    min_unique_authors: int,
) -> bool:
    message_count, unique_authors = await get_general_activity_stats(db, channel_id, window_hours)
    return message_count >= min_messages or unique_authors >= min_unique_authors


async def find_inactive_verified_users(
    db: Database,
    guild: discord.Guild,
    verified_role_id: int,
    inactivity_days: int,
) -> List[discord.Member]:
    role = guild.get_role(verified_role_id)
    if role is None:
        return []

    verified_members: Sequence[discord.Member] = [member for member in role.members if not member.bot]
    if not verified_members:
        return []

    threshold = _now_utc() - timedelta(days=inactivity_days)
    member_ids = [member.id for member in verified_members]
    last_message_map = await db.fetch_last_message_times(guild.id, member_ids)

    inactive_members: List[discord.Member] = []
    for member in verified_members:
        last_message_time = last_message_map.get(member.id)
        if last_message_time is None:
            inactive_members.append(member)
            continue
        last_message_time = _ensure_aware(last_message_time)
        if last_message_time < threshold:
            inactive_members.append(member)

    inactive_members.sort(key=lambda m: m.display_name.lower())
    return inactive_members
