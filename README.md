# 🌸 Mimi — TechyHub™ Discord Bot

A lightweight, modular Python Discord bot built with **`discord.py`**, **SQLite (WAL mode)**, and **Cloudflare Workers AI (`@cf/zai-org/glm-4.7-flash`)**.

Mimi serves as an all-in-one community assistant for **TechyHub™** with **`>`** as its exclusive command prefix, native **Discord `/` Slash Commands**, mention-triggered AI conversations, a multi-line **Announcement Composer (`/say` & `>say`)** with searchable role/user selectors, voice activity leveling with automatic role rewards, a persistent button-based ticket system with transcripts, automated birthday wishes, lavender-themed embeds, and full moderation tools.

---

## ✨ Features

- **🤖 Mention-Based AI Chatbot (Cloudflare Workers AI)**
  - Mention `@Mimi <your message>` anywhere in the server to chat with **`@cf/zai-org/glm-4.7-flash`** — all valid mentions go straight to AI with zero prerecorded interception.
  - Cute, bubbly, expressive, mood-adaptive Mimi personality defined in a single configurable file ([`src/config/personality.py`](src/config/personality.py)) — playful in casual chat, genuinely supportive in serious moments, and technically accurate for programming/study questions.
  - Non-blocking async HTTP requests via a pooled `aiohttp.ClientSession` for fast responses on free hosting.
  - Natural Markdown replies (not wrapped in clunky embeds) with automatic 2,000-character splitting that preserves fenced code blocks (` ```lang ... ``` `).
  - Deduplicates message IDs, ignores bots and empty mentions, and handles timeouts/API errors safely without leaking credentials.
- **📢 Multi-Line Announcement System (`/say` & `>say` — Admin Only)**
  - **`/say` (Slash Composer):** Native Discord channel selector, mention-type choices (`None`, `Everyone`, `Role`, `User`), native searchable **Role** selector, native searchable **Member** selector, and either inline multi-line paste or an interactive **Multi-Line Paragraph Modal** when `message` is left blank.
  - **`>say` (Prefix Composer):** Supports `>say <channel_id> [--everyone | --role <id> | --user <id>]` followed by multi-paragraph text preserving every line break, blank line, emoji, link, and Markdown style.
  - Strict Administrator-only permissions, same-server channel/role/member enforcement, strict `discord.AllowedMentions` scoping (only the chosen mention can ping), and 2,000-character validation without silent truncation.
- **💜 Unified Lavender & Purple Visual Identity**
  - Centralized embed design system (`src/utils/embed_builder.py`) with a cohesive soft lavender, royal purple, pastel periwinkle, mint, buttercream, and coral-rose palette across Server Info, User Info, Help, Welcome cards, confirmations, warnings, and errors.
- **🎙️ Voice Time Leveling & Auto-Roles**
  - Tracks active voice and stage sessions (excluding bots and AFK channels), flushes every 60 seconds and on shutdown, awards **1 XP per 6 seconds**, and automatically grants 7 cumulative milestone rank roles.
- **🎫 Interactive Support Ticket System**
  - Persistent Discord UI buttons (**Create Ticket**, **Close Ticket**, **Reopen**, **Delete**) surviving restarts, scoped private channels, and `.txt` transcript exports archived to the mod log channel.
- **🎂 Automated Birthday System & Role Automation**
  - Daily midnight check in the configured IANA timezone (default: `Asia/Colombo`) plus a 5-second startup catch-up check, leap-day (`29-02`) support, and per-year deduplication.
  - Sends an individual lavender birthday announcement (with real member-only Discord mention) for every member celebrating on the same day.
  - Automatically assigns the configured **Birthday** role (`BIRTHDAY_ROLE_ID`) to all birthday members for the duration of their birthday, tracks bot-managed assignments in SQLite for restart recovery, and removes each expired role independently once the birthday ends.
- **🛡️ Moderation & Logging**
  - Hybrid prefix + slash moderation suite (`warn`, `warnings`, `clearwarnings`, `timeout`, `untimeout`, `kick`, `ban`, `unban`, `purge`) with role hierarchy checks and automatic mod-log embeds.

---

## ⚙️ How the Bot Works

1. **Startup (`main.py`)**
   - Loads `.env` via `python-dotenv`, validates `DISCORD_TOKEN`, and enforces **`>`** as the prefix (`?` is completely disabled).
   - Initializes `data/mimi.sqlite` in WAL mode with foreign keys enabled.
   - Registers persistent ticket UI views, loads all 7 Cog extensions, registers the global slash error handler, and synchronizes Discord slash commands (guild-scoped if `SYNC_GUILD_ID` is set for development, or global in production).
2. **Event Lifecycle (`src/cogs/events.py` & `main.py`)**
   - **`on_ready`**: Sets presence (`Watching TechyHub™ | >help & /help ✨`), ensures slash commands are synced, and starts `BirthdayService` and `VoiceService`.
   - **`on_message`**: Ignores bots/DMs and deduplicates message IDs. Valid mentions go directly to `ai_service.ask()`; empty mentions stay silent; non-mention messages are processed only if they start with `>`.
   - **`on_member_join`**: Sends a lavender welcome embed in `WELCOME_CHANNEL_ID`.
   - **`on_voice_state_update`**: Tracks joins, leaves, channel switches, and AFK transitions.
3. **Graceful Shutdown**
   - Stops schedulers, flushes active voice sessions to SQLite, closes the pooled `aiohttp` session, disconnects cleanly from Discord, and closes SQLite.

---

## 📋 Commands (`>` Prefix & `/` Slash)

> **Prefix:** `>` is Mimi's **only** prefix (`?` is completely disabled so it never conflicts with Carl-bot or other bots). Most commands also work natively as Discord `/` slash commands.

### 🤖 AI Chat
| Trigger | Description |
| :--- | :--- |
| `@Mimi <message>` | Mention Mimi with any greeting, question, or conversation to get an AI response powered by Cloudflare Workers AI (`@cf/zai-org/glm-4.7-flash`). |

### 📢 Announcements (Administrator Only)
| Interface | Usage | Description |
| :--- | :--- | :--- |
| **Slash** | `/say channel mention_type [message] [role] [user]` | Native channel selector, mention choices (`None`, `Everyone`, `Role`, `User`), searchable role/member selectors, and multi-line paste or Paragraph Modal composer. |
| **Prefix** | `>say <channel_id> [--everyone \| --role <id> \| --user <id>]`<br>`<multi-line announcement>` | Multi-line prefix announcement composer preserving blank lines, paragraphs, emojis, links, and Markdown. |

### ⚙️ General Commands
| Prefix | Slash | Aliases | Description |
| :--- | :--- | :--- | :--- |
| `>help [command]` | `/help [query]` | `commands`, `cmds` | Show all commands or inspect a specific command. |
| `>ping` | `/ping` | — | Display roundtrip latency and WebSocket heartbeat ping. |
| `>avatar [@user]` | `/avatar [member]` | `av`, `pfp` | Show a member's high-resolution avatar. |
| `>serverinfo` | `/serverinfo` | `guildinfo`, `server` | Redesigned server overview (Overview, Community, Channels, Details). |
| `>userinfo [@user]` | `/userinfo [member]` | `whois`, `uinfo` | Clean member profile card (Identity, Dates, Roles). |

### 🎂 Birthday Commands
| Prefix | Slash | Permission | Description |
| :--- | :--- | :--- | :--- |
| `>birthday` | `/birthday view` | Everyone | View your registered birthday. |
| `>birthday set DD-MM` | `/birthday set date` | Everyone | Register or update your birthday (supports `29-02`). |
| `>birthday remove` | `/birthday remove` | Everyone | Remove your registered birthday. |
| `>birthday help` | `/birthday help` | Everyone | Show birthday system help. |
| `>birthday set @user DD-MM` | `/birthday set date member` | Manage Server | Register/update another member's birthday. |
| `>birthday remove @user` | `/birthday remove member` | Manage Server | Remove another member's birthday. |
| `>birthday list` | `/birthday list` | Manage Server | View all registered server birthdays. |

### 🎙️ Voice Leveling Commands
| Prefix | Slash | Aliases | Permission | Description |
| :--- | :--- | :--- | :--- | :--- |
| `>voicetime [@user]` | `/voicetime [member]` | `vt`, `voice` | Everyone | View total voice time, XP, rank, and next milestone. |
| `>voicerank [@user]` | `/voicerank [member]` | `vrank` | Everyone | View progress bar and all 7 voice milestone tiers. |
| `>voicetop` | `/voicetop` | `vtop`, `voiceleaderboard`, `vlb` | Everyone | Show the Top 10 server voice leaderboard. |
| `>setupvoice` | `/setupvoice` | `setupvoiceranks` | Manage Roles | Create/link and configure all 7 voice rank roles. |

#### Voice Rank Milestones (Cumulative)
`Quiet One 🗣️` (0h) → `Chatterbox 💬` (5h) → `Talkative 🎙️` (15h) → `Social Butterfly 🦋` (35h) → `Professional Yapper 📢` (70h) → `Yap God 👑` (120h) → `Yap Overlord 🔥` (200h).

### 🎫 Ticket Commands
| Prefix | Slash | Aliases | Permission | Description |
| :--- | :--- | :--- | :--- | :--- |
| `>ticketpanel` | `/ticketpanel` | `ticketsetup`, `ticketsend` | Manage Server | Deploy the interactive ticket creation panel. |
| `>ticket <close\|reopen\|delete>` | `/ticket <action>` | — | Ticket / Staff | Close (with `.txt` transcript), reopen, or delete a ticket channel. |

### 🛡️ Moderation Commands
| Prefix | Slash | Aliases | Permission | Description |
| :--- | :--- | :--- | :--- | :--- |
| `>warn @user [reason]` | `/warn target [reason]` | — | Moderate Members | Warn a member and record it in SQLite. |
| `>warnings @user` | `/warnings target` | `warns` | Moderate Members | View a member's recorded warnings. |
| `>clearwarnings @user` | `/clearwarnings target` | `clearwarns`, `resetwarns` | Moderate Members | Clear all warnings for a member. |
| `>timeout @user <dur> [reason]` | `/timeout target duration [reason]` | `mute` | Moderate Members | Timeout a member (`s`, `m`, `h`, `d`, `w` — max 28d). |
| `>untimeout @user [reason]` | `/untimeout target [reason]` | `unmute` | Moderate Members | Remove a timeout early. |
| `>kick @user [reason]` | `/kick target [reason]` | — | Kick Members | Kick a member from the server. |
| `>ban @user [reason]` | `/ban target [reason]` | — | Ban Members | Ban a member from the server. |
| `>unban <user_id> [reason]` | `/unban user_id [reason]` | — | Ban Members | Unban a user by Discord ID. |
| `>purge <1-100>` | `/purge amount` | `clear`, `prune` | Manage Messages | Bulk-delete 1–100 recent messages. |

---

## 🔧 Configuration (`.env`)

Create a `.env` file in the project root (never commit `.env` to GitHub):

```env
# Discord Bot Settings
DISCORD_TOKEN=your_discord_bot_token_here
PREFIX=>
SYNC_GUILD_ID=

# Channel & Birthday Configuration
WELCOME_CHANNEL_ID=123456789012345678
BIRTHDAY_CHANNEL_ID=123456789012345678
BIRTHDAY_ROLE_ID=1554823373299908618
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

### Required Discord Developer Portal Setup
1. **Privileged Gateway Intents** (**Bot** tab): Enable **Server Members Intent** and **Message Content Intent**.
2. **OAuth2 Invite Scopes** (**OAuth2 → URL Generator**): Select **both** `bot` and **`applications.commands`** (required for `/` slash commands to appear in Discord!).
3. **Birthday Automation Permissions & Role Hierarchy**:
   - Grant Mimi **Manage Roles**, **View Channels**, **Send Messages**, and **Embed Links** (in `BIRTHDAY_CHANNEL_ID`).
   - Place Mimi's highest role **above** the configured **Birthday** role (`BIRTHDAY_ROLE_ID`) in **Server Settings → Roles** so Mimi can assign and remove it automatically.
   - If `BIRTHDAY_ROLE_ID` is omitted or invalid, Mimi logs a warning and disables Birthday role automation while keeping birthday announcements active.

---

## ☁️ Deploying on FPS.ms (Free Tier Friendly)

- Uses only 4 lightweight packages (`discord.py`, `aiohttp`, `python-dotenv`, `tzdata`) — no local AI models, no GPUs, and a single reused `aiohttp.ClientSession`.
- Upload `main.py`, `requirements.txt`, `src/`, and `data/` (do not upload `.venv/` or `__pycache__/`).
- Set environment variables in the FPS.ms panel (update `PREFIX` to `>` and leave `SYNC_GUILD_ID` empty for global slash sync, or set your server ID for instant guild sync during testing).
- Ensure startup script is `main.py` and restart the server from the **Console** tab.

---

## 🧪 Running Tests

```bash
python -m unittest discover -s tests -v
```
