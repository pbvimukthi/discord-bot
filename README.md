# 🌸 Mimi — TechyHub™ Discord Bot

A lightweight, modular Python Discord bot built with **`discord.py`**, **SQLite (WAL mode)**, and **Cloudflare Workers AI (`@cf/zai-org/glm-4.7-flash`)**.

Mimi serves as an all-in-one community assistant for **TechyHub™**, featuring mention-triggered AI chat, playful mention responses, voice activity leveling with automatic role rewards, an interactive button-based support ticket system with transcripts, automated birthday announcements, welcome greetings, and full server moderation tools.

---

## ✨ Features

- **🤖 Mention-Based AI Chatbot (Cloudflare Workers AI)**
  - Mention `@Mimi <your question>` anywhere in the server to chat with **`@cf/zai-org/glm-4.7-flash`**.
  - Fully asynchronous HTTP requests via a pooled `aiohttp.ClientSession` for fast, non-blocking responses.
  - Automatically splits responses exceeding Discord's 2,000-character limit while preserving fenced code blocks (` ```lang ... ``` `).
  - Deduplicates message IDs to avoid duplicate replies, ignores empty mentions and other bots, and handles API errors/timeouts gracefully without leaking tokens.
  - Built-in instant local replies for playful greetings and banter before calling the AI API.
- **🎙️ Voice Time Leveling & Auto-Roles**
  - Tracks active time spent in voice and stage channels (automatically excluding bots and the server AFK channel).
  - Persists sessions to SQLite every 60 seconds and flushes active sessions cleanly on shutdown so members never lose time.
  - Awards **1 XP per 6 seconds** (`10 XP/min`) and automatically grants 7 cumulative milestone rank roles (with optional congratulatory DMs).
- **🎫 Interactive Support Ticket System**
  - Deployable ticket panel with persistent Discord UI buttons (**Create Ticket**, **Close Ticket**, **Reopen**, **Delete**) that continue working across bot restarts.
  - Creates private channels with scoped permissions for the ticket creator, bot, and configured staff role.
  - Automatically generates `.txt` transcripts upon closing and archives a copy to the moderation log channel.
- **🎂 Automated Birthday System**
  - Runs a daily midnight check in the configured IANA timezone (default: `Asia/Colombo`), plus a 5-second startup catch-up check so wishes are never missed after downtime.
  - Supports leap-day birthdays (`29-02`, celebrated on `28-02` in non-leap years) and logs sent wishes per year to prevent duplicates.
- **🛡️ Moderation & Logging**
  - Complete moderation toolkit (`warn`, `warnings`, `clearwarnings`, `timeout`, `untimeout`, `kick`, `ban`, `unban`, `purge`) with role-hierarchy validation and automatic embed logging to the mod log channel.
- **👋 Welcome Greetings & Utilities**
  - Welcomes newly joined non-bot members in the configured welcome channel and includes server/user/avatar/ping/help utilities.

---

## ⚙️ How the Bot Works

1. **Startup (`main.py`)**
   - Loads `.env` configuration via `python-dotenv` and validates that `DISCORD_TOKEN` is set.
   - Initializes `data/mimi.sqlite` with WAL mode and foreign keys enabled, creating tables and indexes if they do not exist.
   - Registers persistent ticket button views in `setup_hook()` and loads all 6 Cog extensions from `src/cogs/`.
2. **Event Lifecycle (`src/cogs/events.py` & `main.py`)**
   - **`on_ready`**: Sets presence (`Watching TechyHub™ | ?help 💕`), starts the background `BirthdayService` scheduler, and starts `VoiceService` (syncing any members already in voice channels).
   - **`on_message`**: Ignores bots/DMs and deduplicates message IDs. If Mimi is mentioned with text, checks `mention_chat.py` for instant playful responses and otherwise queries `ai_service.py` (Cloudflare Workers AI). Non-mention messages fall through to prefix command processing.
   - **`on_member_join`**: Sends a welcome message in the configured welcome channel.
   - **`on_voice_state_update`**: Tracks joins, leaves, channel switches, and AFK transitions.
3. **Graceful Shutdown**
   - On `SIGINT` / `SIGTERM`, stops background schedulers, flushes all active voice sessions to SQLite, closes the `aiohttp` client session, disconnects from Discord, and closes the SQLite connection cleanly.

---

## 📋 Commands

> **Note:** The default command prefix is `!` (configured as `?` in `.env` via `PREFIX`). Examples below use `?`.

### 🤖 AI & Mention Chat
| Trigger | Description |
| :--- | :--- |
| `@Mimi <question>` | Ask Mimi anything using Cloudflare Workers AI (`@cf/zai-org/glm-4.7-flash`). |
| `@Mimi hi` / `good morning` / `thanks` / etc. | Triggers instant built-in friendly or playful replies. |

### ⚙️ General Commands
| Command | Aliases | Usage | Description |
| :--- | :--- | :--- | :--- |
| `?help` | `commands`, `cmds` | `?help [command]` | Show all commands or details for a specific command. |
| `?ping` | — | `?ping` | Display roundtrip latency and WebSocket heartbeat ping. |
| `?avatar` | `av`, `pfp` | `?avatar [@user]` | Show a user's high-resolution avatar and direct link. |
| `?serverinfo` | `guildinfo`, `server` | `?serverinfo` | Display server statistics, owner, channels, boosts, and roles. |
| `?userinfo` | `whois`, `uinfo` | `?userinfo [@user]` | Display member profile, join date, account age, and roles. |

### 🎂 Birthday Commands
| Command | Aliases | Usage | Permission | Description |
| :--- | :--- | :--- | :--- | :--- |
| `?birthday` | `bday` | `?birthday` | Everyone | View your registered birthday. |
| `?birthday set` | — | `?birthday set DD-MM` | Everyone | Register or update your birthday (supports `29-02`). |
| `?birthday remove` | `delete` | `?birthday remove` | Everyone | Remove your registered birthday. |
| `?birthday help` | — | `?birthday help` | Everyone | Show birthday command usage guide. |
| `?birthday set @user` | — | `?birthday set @user DD-MM` | Manage Server | Register/update another member's birthday. |
| `?birthday remove @user` | — | `?birthday remove @user` | Manage Server | Remove another member's birthday. |
| `?birthday list` | — | `?birthday list` | Manage Server | List up to 30 registered server birthdays chronologically. |

### 🎙️ Voice Leveling Commands
| Command | Aliases | Usage | Permission | Description |
| :--- | :--- | :--- | :--- | :--- |
| `?voicetime` | `vt`, `voice` | `?voicetime [@user]` | Everyone | View total voice time, XP, leaderboard rank, and current tier. |
| `?voicerank` | `vrank` | `?voicerank [@user]` | Everyone | View voice rank progress bar and all 7 milestone tiers. |
| `?voicetop` | `vtop`, `voiceleaderboard`, `vlb` | `?voicetop` | Everyone | Show the Top 10 server voice activity leaderboard. |
| `?setupvoice` | `setupvoiceranks` | `?setupvoice` | Manage Roles | Automatically create/link and save all 7 voice rank roles. |

#### Voice Rank Milestones
Previous rank roles are retained as members unlock higher tiers:

| Tier | Role Name | Required Voice Time |
| :--- | :--- | :--- |
| 1 | `Quiet One 🗣️` | 0 hours |
| 2 | `Chatterbox 💬` | 5 hours |
| 3 | `Talkative 🎙️` | 15 hours |
| 4 | `Social Butterfly 🦋` | 35 hours |
| 5 | `Professional Yapper 📢` | 70 hours |
| 6 | `Yap God 👑` | 120 hours |
| 7 | `Yap Overlord 🔥` | 200 hours |

### 🎫 Ticket Commands
| Command | Aliases | Usage | Permission | Description |
| :--- | :--- | :--- | :--- | :--- |
| `?ticketpanel` | `ticketsetup`, `ticketsend` | `?ticketpanel` | Manage Server | Deploy the interactive ticket creation panel in the current channel. |
| `?ticket close` | — | `?ticket close` | Inside ticket | Close the ticket, lock sender permissions, and generate a `.txt` transcript. |
| `?ticket reopen` | — | `?ticket reopen` | Inside ticket | Reopen a closed ticket and restore user permissions. |
| `?ticket delete` | — | `?ticket delete` | Staff Role / Manage Channels / Admin | Delete the ticket channel after a 5-second countdown. |

### 🛡️ Moderation Commands
| Command | Aliases | Usage | Permission | Description |
| :--- | :--- | :--- | :--- | :--- |
| `?warn` | — | `?warn @user [reason]` | Moderate Members | Issue and save a warning in SQLite (attempts to DM user). |
| `?warnings` | `warns` | `?warnings @user` | Moderate Members | View a member's recorded warnings. |
| `?clearwarnings` | `clearwarns`, `resetwarns` | `?clearwarnings @user` | Moderate Members | Clear all warnings for a member. |
| `?timeout` | `mute` | `?timeout @user <duration> [reason]` | Moderate Members | Timeout a member (`s`, `m`, `h`, `d`, `w` — up to 28 days). |
| `?untimeout` | `unmute` | `?untimeout @user [reason]` | Moderate Members | Remove an active timeout early. |
| `?kick` | — | `?kick @user [reason]` | Kick Members | Kick a member from the server. |
| `?ban` | — | `?ban @user [reason]` | Ban Members | Ban a member from the server. |
| `?unban` | — | `?unban <USER_ID> [reason]` | Ban Members | Unban a user by their 17–20 digit Discord User ID. |
| `?purge` | `clear`, `prune` | `?purge <1-100>` | Manage Messages | Bulk-delete 1 to 100 recent messages in the channel. |

---

## 📁 Project Structure

```text
.
├── main.py                              # Bot entrypoint, MimiBot class, mention/AI dispatch & graceful shutdown
├── requirements.txt                     # Python dependencies
├── .env                                 # Environment variables (gitignored)
├── data/
│   └── mimi.sqlite                      # SQLite database (auto-created on first run)
├── src/
│   ├── cogs/
│   │   ├── birthday.py                  # ?birthday command
│   │   ├── events.py                    # on_ready, on_member_join, on_voice_state_update, error handler
│   │   ├── general.py                   # ?help, ?ping, ?avatar, ?serverinfo, ?userinfo
│   │   ├── moderation.py                # ?warn, ?warnings, ?clearwarnings, ?timeout, ?untimeout, ?kick, ?ban, ?unban, ?purge
│   │   ├── tickets.py                   # ?ticketpanel, ?ticket
│   │   └── voice.py                     # ?setupvoice, ?voicetime, ?voicerank, ?voicetop
│   ├── config/
│   │   ├── config.py                    # Loads & validates .env settings
│   │   └── voice_ranks.py               # 7 voice rank milestones & progress calculator
│   ├── database/
│   │   ├── db.py                        # SQLite connection (WAL mode) & schema initialization
│   │   └── repositories/
│   │       ├── birthday_repo.py
│   │       ├── settings_repo.py
│   │       ├── ticket_repo.py
│   │       ├── voice_repo.py
│   │       └── warning_repo.py
│   ├── services/
│   │   ├── ai_service.py                # Async Cloudflare Workers AI client & code-block-aware message splitter
│   │   ├── birthday_service.py          # Daily timezone-aware birthday scheduler
│   │   ├── mention_chat.py              # Instant local greeting/banter responses
│   │   ├── ticket_service.py            # Persistent UI views, channel creation & transcript generator
│   │   └── voice_service.py             # Active voice session tracker, periodic flush & auto-role awards
│   └── utils/
│       ├── embed_builder.py             # Mimi-themed Discord embed helpers
│       ├── logger.py                    # Color-coded console logger
│       ├── mod_logger.py                # Moderation log channel embed dispatcher
│       ├── permissions.py               # Permission & role-hierarchy checks
│       └── time_utils.py                # Date/birthday validation & duration parsing/formatting
└── tests/
    └── test_bot.py                      # Unit tests for config, DB, utils, AI splitter, and cog loading
```

---

## 🔧 Configuration (`.env`)

Create a `.env` file in the project root with the following variables (never commit `.env` to GitHub):

```env
# Discord Bot Settings
DISCORD_TOKEN=your_discord_bot_token_here
PREFIX=?

# Channel Configuration
WELCOME_CHANNEL_ID=123456789012345678
BIRTHDAY_CHANNEL_ID=123456789012345678
BIRTHDAY_TIMEZONE=Asia/Colombo
MOD_LOG_CHANNEL_ID=123456789012345678

# Ticket System Configuration
TICKET_CATEGORY_ID=123456789012345678
TICKET_STAFF_ROLE_ID=123456789012345678

# Cloudflare Workers AI Configuration
CLOUDFLARE_ACCOUNT_ID=your_cloudflare_account_id
CLOUDFLARE_AUTH_TOKEN=your_cloudflare_api_token
AI_MODEL=@cf/zai-org/glm-4.7-flash
```

### Required Discord Developer Portal Intents
Under **Discord Developer Portal → Your App → Bot → Privileged Gateway Intents**, enable:
- **Server Members Intent** (`members`) — required for welcome greetings and member lookup.
- **Message Content Intent** (`message_content`) — required for prefix commands and mention-based AI chat.

---

## 🚀 Local Setup & Running

**Prerequisites:** Python 3.10+

```bash
# 1. Clone the repository
git clone <your-repo-url>
cd <repo-folder>

# 2. Create and activate a virtual environment
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Linux / macOS
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your .env file (see Configuration above)

# 5. Start the bot
python main.py
```

---

## ☁️ Deploying on FPS.ms

1. Create a **Python** Discord bot server on [panel.fps.ms](https://panel.fps.ms).
2. Upload `main.py`, `requirements.txt`, `src/`, and `data/` (optional if migrating existing data). Do **not** upload `.venv/` or `__pycache__/`.
3. Configure your environment variables either by uploading `.env` or setting them in the panel's **Startup / Environment** tab (`DISCORD_TOKEN`, `PREFIX`, channel/ticket IDs, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_AUTH_TOKEN`, `AI_MODEL`).
4. Set the startup script to `main.py` and start the server from the **Console** tab.

---

## 🗄️ SQLite Database Schema

The bot automatically manages 7 tables in `data/mimi.sqlite`:
- `guild_settings` — Per-guild channel, timezone, and ticket settings (falls back to `.env`).
- `birthdays` — Registered member birthdays (`day`, `month`).
- `birthday_logs` — Yearly wish delivery log to prevent duplicate birthday announcements.
- `voice_users` — Accumulated `total_seconds` and `xp` per member per guild.
- `voice_role_config` — Role IDs created or linked by `?setupvoice`.
- `tickets` — Open/closed support tickets linked by channel ID.
- `warnings` — Moderation warning history per member.

---

## 🧪 Running Tests

```bash
python -m unittest discover -s tests -v
```
