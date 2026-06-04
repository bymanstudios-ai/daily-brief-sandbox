# Daily Trading Brief Bot

Generates a professional EUR/USD + XAU/USD daily brief every weekday morning,
publishes it to a Google Doc, and delivers a summary + link via Telegram and Slack.

## Architecture

```
main.py
  ├── daily_brief/market_data.py     → yfinance prices + pandas-ta indicators
  ├── daily_brief/calendar.py        → Forex Factory economic calendar (XML)
  ├── daily_brief/brief_generator.py → Claude claude-opus-4-8 9-section analysis
  ├── daily_brief/google_doc.py      → Creates + shares a Google Doc
  ├── daily_brief/telegram_sender.py → Posts summary + link to Telegram
  └── daily_brief/slack_sender.py    → Posts full brief to Slack channel

schedule_runner.py  → Weekday cron wrapper (default 06:00 UTC / 07:00 CET)
```

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# edit .env and fill in all values
```

#### Required variables

| Variable | Description |
|----------|-------------|
| `ANTHROPIC_API_KEY` | From console.anthropic.com |
| `TELEGRAM_BOT_TOKEN` | Create a bot via @BotFather on Telegram |
| `TELEGRAM_CHAT_ID` | Chat/group/channel ID where the brief is sent |
| `GOOGLE_CREDENTIALS_FILE` | Path to your Google service account JSON |

#### Optional variables

| Variable | Default | Description |
|----------|---------|-------------|
| `GOOGLE_DRIVE_FOLDER_ID` | — | Organise docs in a specific Drive folder |
| `BRIEF_TIME_UTC` | `06:00` | When to run (HH:MM UTC) |
| `SLACK_BOT_TOKEN` | — | `xoxb-...` token with `chat:write` + `files:write` scopes |
| `SLACK_CHANNEL_ID` | `#forex` | Slack channel ID or name (e.g. `C0B7C0Q5L01`) |

### 3. Google Service Account

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project → Enable **Google Docs API** and **Google Drive API**
3. Create a **Service Account** → download the JSON key
4. Save the key as `google_credentials.json` (or update `GOOGLE_CREDENTIALS_FILE`)
5. If using a shared Drive folder, share that folder with the service account's email

### 4. Telegram Bot

1. Message @BotFather → `/newbot` → save the token
2. Add the bot to your channel/group and make it an admin
3. Get the chat ID:
   - Private chat: message the bot, then visit
     `https://api.telegram.org/bot<TOKEN>/getUpdates` and note `"chat":{"id":…}`
   - Channel: use `@channelname` or the negative numeric ID

### 5. Run manually (test)

```bash
python main.py
```

### 6. Run on a schedule

```bash
python schedule_runner.py
```

#### systemd unit (Linux server)

```ini
[Unit]
Description=Daily Trading Brief Bot
After=network.target

[Service]
Type=simple
WorkingDirectory=/path/to/daily-brief-sandbox
EnvironmentFile=/path/to/daily-brief-sandbox/.env
ExecStart=/usr/bin/python3 schedule_runner.py
Restart=always
RestartSec=60

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now daily-brief.service
```

#### cron alternative (runs once per day, skips weekends internally)

```cron
0 6 * * 1-5 cd /path/to/daily-brief-sandbox && /usr/bin/python3 main.py
```

## Brief Structure

| # | Section |
|---|---------|
| 1 | Summary — sentiment, USD outlook, confidence, key catalyst |
| 2 | Macro — Fed/ECB, inflation, rates, GDP, yields, geopolitics |
| 3 | Sentiment — COT, institutional/retail, EUR/USD + XAU/USD scores |
| 4 | Next 48h events — time (CET), forecast vs prev, expected impact |
| 5 | EUR/USD Technicals — structure, S/R, OBs, FVGs, EMAs, RSI, MACD |
| 6 | XAU/USD Technicals — same framework |
| 7 | Correlations — DXY, 10Y yield, S&P, VIX, crude, silver |
| 8 | Best Trade Setups — entry, stop, TP1/TP2, R:R, confidence |
| 9 | Conclusion — bias, key levels, opportunity, risk |

### 6. Slack Bot (optional)

1. Go to [api.slack.com/apps](https://api.slack.com/apps) → **Create New App** → From scratch
2. Under **OAuth & Permissions** add bot token scopes: `chat:write`, `files:write`
3. Install the app to your workspace → copy the **Bot User OAuth Token** (`xoxb-...`)
4. Invite the bot to your channel: `/invite @YourBotName` in `#forex`
5. Set `SLACK_BOT_TOKEN=xoxb-...` and `SLACK_CHANNEL_ID=C0B7C0Q5L01` in `.env`

## Troubleshooting

| Error | Fix |
|-------|-----|
| `ANTHROPIC_API_KEY` missing | Add it to `.env` |
| `No module named pandas_ta` | `pip install pandas_ta` |
| Google auth error | Verify service account JSON path and API enablement |
| Telegram `401 Unauthorized` | Double-check `TELEGRAM_BOT_TOKEN` |
| Telegram `400 Bad Request` | Verify `TELEGRAM_CHAT_ID` format |
| Slack `not_authed` | `SLACK_BOT_TOKEN` is missing or invalid |
| Slack `channel_not_found` | Bot not in channel — run `/invite @YourBotName` in `#forex` |
