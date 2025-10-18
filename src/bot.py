from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Iterable, List, Sequence

import discord
from discord.ext import commands, tasks

from . import activity
from .config import BotConfig, load_config
from .db import Database


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
    )


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _chunked(sequence: Sequence[discord.Member], size: int) -> Iterable[List[discord.Member]]:
    for index in range(0, len(sequence), size):
        yield list(sequence[index : index + size])


class InactivityBot(commands.Bot):
    def __init__(self, config: BotConfig, database: Database) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True
        intents.message_content = True

        super().__init__(command_prefix=commands.when_mentioned_or("!"), intents=intents)
        self.config = config
        self.db = database
        self._ready_once = asyncio.Event()

    async def setup_hook(self) -> None:
        await self.db.connect()
        await self.db.init_schema()
        self.inactivity_notifier.change_interval(hours=self.config.check_interval_hours)
        if not self.inactivity_notifier.is_running():
            self.inactivity_notifier.start()

    async def close(self) -> None:
        try:
            await super().close()
        finally:
            await self.db.close()

    async def on_ready(self) -> None:
        logging.info("Logged in as %s (ID: %s)", self.user, self.user and self.user.id)
        guild = self.get_guild(self.config.guild_id)
        if guild is None:
            logging.warning("Guild with ID %s not found. Ensure the bot is in the guild.", self.config.guild_id)
        else:
            channel = guild.get_channel(self.config.general_channel_id)
            if channel is None:
                logging.warning(
                    "Channel with ID %s not found in guild %s.",
                    self.config.general_channel_id,
                    guild.name,
                )
            role = guild.get_role(self.config.verified_role_id)
            if role is None:
                logging.warning(
                    "Verified role ID %s not found in guild %s.",
                    self.config.verified_role_id,
                    guild.name,
                )
        self._ready_once.set()

    async def on_message(self, message: discord.Message) -> None:
        if message.guild is None:
            return
        if message.author.bot:
            return

        created_at = message.created_at.astimezone(timezone.utc)
        content_length = len(message.content or "")

        channel_id = message.channel.id
        if isinstance(message.channel, discord.Thread) and message.channel.parent:
            channel_id = message.channel.parent.id

        await self.db.log_message(
            message_id=message.id,
            guild_id=message.guild.id,
            channel_id=channel_id,
            author_id=message.author.id,
            created_at_iso=created_at.isoformat(),
            content_length=content_length,
            is_bot=False,
        )

        await self.process_commands(message)

    @tasks.loop(hours=1.0)
    async def inactivity_notifier(self) -> None:
        await self._ready_once.wait()
        guild = self.get_guild(self.config.guild_id)
        if guild is None:
            logging.debug("Skipping inactivity check - guild unavailable.")
            return
        channel = guild.get_channel(self.config.general_channel_id)
        if not isinstance(channel, discord.TextChannel):
            logging.debug("Skipping inactivity check - general channel unavailable or invalid type.")
            return

        general_active = await activity.is_general_active(
            self.db,
            self.config.general_channel_id,
            self.config.general_active_window_hours,
            self.config.general_active_min_messages,
            self.config.general_active_min_unique_authors,
        )
        if general_active:
            logging.info("General channel is active. Skipping notifications.")
            return

        inactive_members = await activity.find_inactive_verified_users(
            self.db,
            guild,
            self.config.verified_role_id,
            self.config.inactivity_days,
        )
        if not inactive_members:
            logging.info("No inactive verified users found.")
            return

        cooldown_since = _now_utc() - timedelta(hours=self.config.notify_cooldown_hours)
        recently_notified = await self.db.fetch_recent_notifications(
            guild.id, cooldown_since.isoformat()
        )
        candidates = [member for member in inactive_members if member.id not in recently_notified]
        if not candidates:
            logging.info("All inactive users were notified recently; skipping notifications.")
            return

        batch_size = max(1, self.config.notify_batch_size)
        timestamp = _now_utc().isoformat()
        sent_user_ids: List[int] = []
        for batch in _chunked(candidates, batch_size):
            mentions = " ".join(member.mention for member in batch)
            message = (
                f"Hey {mentions}, the conversation in {channel.mention} could use your voice! "
                "Drop by and say hello."
            )
            try:
                await channel.send(message)
            except discord.HTTPException as exc:
                logging.error("Failed to send inactivity notification: %s", exc)
                continue
            sent_user_ids.extend(member.id for member in batch)

        if sent_user_ids:
            await self.db.record_notifications(guild.id, channel.id, sent_user_ids, timestamp)
            logging.info("Recorded notifications for %d users.", len(sent_user_ids))

    @inactivity_notifier.before_loop
    async def before_inactivity_notifier(self) -> None:
        await self._ready_once.wait()

    async def cog_load(self) -> None:  # placeholder to satisfy mypy if used
        return

    async def on_application_command_error(self, ctx: discord.ApplicationContext, error: Exception) -> None:
        logging.error("Error handling slash command %s: %s", ctx.command, error)
        await ctx.respond("An error occurred while processing this command.", ephemeral=True)

    def register_commands(self) -> None:
        @self.slash_command(name="general_active", description="Check if the general channel is active.")
        async def general_active(ctx: discord.ApplicationContext) -> None:
            message_count, unique_authors = await activity.get_general_activity_stats(
                self.db, self.config.general_channel_id, self.config.general_active_window_hours
            )
            is_active = message_count >= self.config.general_active_min_messages or unique_authors >= self.config.general_active_min_unique_authors
            response = (
                f"General channel active: {'Yes' if is_active else 'No'}\n"
                f"Messages (window): {message_count}\n"
                f"Unique authors (window): {unique_authors}"
            )
            await ctx.respond(response, ephemeral=True)

        @self.slash_command(name="inactive_preview", description="Preview inactive verified users.")
        async def inactive_preview(ctx: discord.ApplicationContext) -> None:
            guild = self.get_guild(self.config.guild_id)
            if guild is None:
                await ctx.respond("Guild data is not available right now.", ephemeral=True)
                return
            inactive_members = await activity.find_inactive_verified_users(
                self.db,
                guild,
                self.config.verified_role_id,
                self.config.inactivity_days,
            )
            if not inactive_members:
                await ctx.respond("No inactive verified users right now!", ephemeral=True)
                return
            sample = ", ".join(member.display_name for member in inactive_members[:10])
            if len(inactive_members) > 10:
                sample += ", ..."
            await ctx.respond(
                f"Inactive verified users: {len(inactive_members)}\nSample: {sample}",
                ephemeral=True,
            )


def main() -> None:
    _setup_logging()
    config = load_config()
    database = Database(config.database_path)
    bot = InactivityBot(config, database)
    bot.register_commands()
    bot.run(config.token)


if __name__ == "__main__":
    main()
