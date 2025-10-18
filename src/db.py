from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, Optional, Sequence, Set, Tuple

import aiosqlite


class Database:
    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._conn: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        return self._conn is not None

    async def connect(self) -> None:
        if self._conn is not None:
            return
        if self._path.parent and not self._path.parent.exists():
            self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self._path.as_posix())
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA foreign_keys=ON;")
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def init_schema(self) -> None:
        conn = self._require_connection()
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id TEXT UNIQUE,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                content_length INTEGER NOT NULL,
                is_bot INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                notified_at TEXT NOT NULL
            );
            """
        )
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_author_id ON messages(author_id);")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_channel_id ON messages(channel_id);")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_created_at ON messages(created_at);")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user_id ON notifications(user_id);")
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_notifications_notified_at ON notifications(notified_at);"
        )
        await conn.commit()

    async def log_message(
        self,
        message_id: int,
        guild_id: int,
        channel_id: int,
        author_id: int,
        created_at_iso: str,
        content_length: int,
        is_bot: bool,
    ) -> None:
        conn = self._require_connection()
        async with self._lock:
            await conn.execute(
                """
                INSERT OR IGNORE INTO messages (
                    message_id, guild_id, channel_id, author_id, created_at, content_length, is_bot
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    str(message_id),
                    guild_id,
                    channel_id,
                    author_id,
                    created_at_iso,
                    content_length,
                    1 if is_bot else 0,
                ),
            )
            await conn.commit()

    async def fetch_general_activity_stats(
        self, channel_id: int, since_iso: str
    ) -> Tuple[int, int]:
        conn = self._require_connection()
        async with conn.execute(
            """
            SELECT COUNT(*) AS message_count, COUNT(DISTINCT author_id) AS unique_authors
            FROM messages
            WHERE channel_id = ? AND created_at >= ? AND is_bot = 0;
            """,
            (channel_id, since_iso),
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return 0, 0
        return int(row[0] or 0), int(row[1] or 0)

    async def fetch_last_message_times(
        self, guild_id: int, member_ids: Sequence[int]
    ) -> Dict[int, datetime]:
        if not member_ids:
            return {}
        conn = self._require_connection()
        placeholders = ",".join("?" for _ in member_ids)
        query = (
            "SELECT author_id, MAX(created_at) FROM messages "
            "WHERE guild_id = ? AND author_id IN (" + placeholders + ") AND is_bot = 0 "
            "GROUP BY author_id"
        )
        params = [guild_id, *member_ids]
        async with conn.execute(query, params) as cursor:
            rows = await cursor.fetchall()
        result: Dict[int, datetime] = {}
        for author_id, last_created_at in rows:
            if last_created_at is None:
                continue
            result[int(author_id)] = datetime.fromisoformat(last_created_at)
        return result

    async def fetch_recent_notifications(
        self, guild_id: int, since_iso: str
    ) -> Set[int]:
        conn = self._require_connection()
        async with conn.execute(
            """
            SELECT DISTINCT user_id
            FROM notifications
            WHERE guild_id = ? AND notified_at >= ?;
            """,
            (guild_id, since_iso),
        ) as cursor:
            rows = await cursor.fetchall()
        return {int(row[0]) for row in rows}

    async def record_notifications(
        self,
        guild_id: int,
        channel_id: int,
        user_ids: Sequence[int],
        notified_at_iso: str,
    ) -> None:
        if not user_ids:
            return
        conn = self._require_connection()
        payload = [
            (guild_id, user_id, channel_id, notified_at_iso)
            for user_id in user_ids
        ]
        async with self._lock:
            await conn.executemany(
                """
                INSERT INTO notifications (guild_id, user_id, channel_id, notified_at)
                VALUES (?, ?, ?, ?);
                """,
                payload,
            )
            await conn.commit()

    def _require_connection(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database connection has not been established. Call connect() first.")
        return self._conn
