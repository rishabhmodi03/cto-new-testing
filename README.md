# Discord Inactivity Monitor Bot

A Discord bot built with [py-cord](https://docs.pycord.dev/en/stable/) that logs message activity to SQLite and reminds inactive verified members when the general discussion channel becomes quiet.

## Features

- Logs all guild message metadata into a local SQLite database using `aiosqlite`.
- Detects whether the configured general channel is currently active based on recent message statistics.
- Identifies verified members who have been inactive for a configurable number of days.
- Periodically notifies inactive verified members when the general channel is quiet, respecting batch sizes and cooldowns to avoid spam.
- Provides slash commands for checking the general channel activity and previewing inactive users.

## Requirements

- Python 3.10+
- Discord bot configured with the following privileged intents enabled in the [Discord Developer Portal](https://discord.com/developers/applications):
  - Guilds
  - Members
  - Message Content

## Setup

1. **Clone and install dependencies**
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Create and populate `.env`**
   Copy the provided example and fill in the required values:
   ```bash
   cp .env.example .env
   ```
   | Variable | Description |
   | --- | --- |
   | `DISCORD_TOKEN` | Bot token from the Discord Developer Portal. |
   | `GUILD_ID` | Target guild (server) ID. |
   | `GENERAL_CHANNEL_ID` | Channel ID where activity is monitored and notifications are sent. |
   | `VERIFIED_ROLE_ID` | Role ID representing verified members to monitor. |
   | `DATABASE_PATH` | (Optional) Path to the SQLite database file. Defaults to `./data/bot.db`. |
   | `CHECK_INTERVAL_HOURS` | Interval (hours) between inactivity checks. Default: `24`. |
   | `INACTIVITY_DAYS` | Number of days without activity to consider a user inactive. Default: `14`. |
   | `GENERAL_ACTIVE_WINDOW_HOURS` | Lookback window (hours) for channel activity stats. Default: `6`. |
   | `GENERAL_ACTIVE_MIN_MESSAGES` | Minimum messages in the window to consider the channel active. Default: `20`. |
   | `GENERAL_ACTIVE_MIN_UNIQUE_AUTHORS` | Minimum unique authors in the window to consider the channel active. Default: `5`. |
   | `NOTIFY_BATCH_SIZE` | Maximum number of users to ping per notification message. Default: `10`. |
   | `NOTIFY_COOLDOWN_HOURS` | Minimum hours between notifications to the same user. Default: `24`. |

3. **Run the bot**
   ```bash
   python -m src.bot
   ```

The bot will automatically create the SQLite database and required tables on startup.
