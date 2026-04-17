# 📊 Daily Stock Market Update Bot

A fully automated bot that fetches stock market news, generates AI-powered summaries, and delivers a daily briefing to your Telegram channel.

**Runs free on GitHub Actions – zero infrastructure cost.**

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────┐
│                  GitHub Actions                     │
│              (Cron: 07:00 UTC daily)                │
│                                                     │
│  ┌──────────┐   ┌─────────────┐   ┌─────────────┐  │
│  │ Scraper  │──▶│ Summarizer  │──▶│  Formatter   │  │
│  │ (RSS)    │   │ (Groq LLM)  │   │ (MarkdownV2) │  │
│  └──────────┘   └─────────────┘   └──────┬──────┘  │
│                                          │         │
│                                   ┌──────▼──────┐  │
│                                   │  Notifier   │  │
│                                   │ (Telegram)  │  │
│                                   └─────────────┘  │
└─────────────────────────────────────────────────────┘
```

## 📂 Project Structure

```
stock-expert/
├── bot.py                        # Main orchestrator
├── scraper.py                    # Multi-source RSS news fetcher
├── summarizer.py                 # Groq LLM summarization
├── formatter.py                  # Telegram message formatting
├── notifier.py                   # Telegram Bot API sender
├── config.py                     # Configuration & env vars
├── requirements.txt              # Python dependencies
├── .github/workflows/daily.yml   # GitHub Actions workflow
├── .gitignore
└── README.md
```

## 📰 News Sources

| Source | Type | Coverage |
|--------|------|----------|
| Yahoo Finance | RSS | US & Global Markets |
| Google News – Business | RSS | Global Business News |
| MoneyControl | RSS | Indian Markets |
| Economic Times | RSS | Indian Markets |

## 🤖 AI Summary Output

Each daily report includes:
- **5 bullet points** – Key market events
- **Market sentiment** – Bullish / Bearish / Neutral with reasoning
- **Key drivers** – 2-4 factors influencing markets
- **Market outlook** – Next session prediction

## 🚀 Deployment Guide

### Step 1: Create a Telegram Bot

1. Open Telegram and search for `@BotFather`
2. Send `/newbot` and follow the prompts
3. Copy the **Bot Token** (looks like `123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11`)
4. Create a channel or group, add your bot as an admin
5. Get the **Chat ID**:
   - For channels: Send a message to the channel, then visit:
     `https://api.telegram.org/bot<TOKEN>/getUpdates`
   - The `chat.id` field in the response is your Chat ID
   - Channel IDs typically look like `-100XXXXXXXXXX`

### Step 2: Get a Groq API Key

1. Go to [console.groq.com](https://console.groq.com)
2. Sign up (free tier available)
3. Navigate to **API Keys** → **Create API Key**
4. Copy the key

### Step 3: Set Up GitHub Repository

```bash
# Initialize repo
git init
git add .
git commit -m "Initial commit: Daily Stock Market Update Bot"

# Push to GitHub
git remote add origin https://github.com/YOUR_USERNAME/stock-expert.git
git branch -M main
git push -u origin main
```

### Step 4: Add GitHub Secrets

Go to your repository on GitHub:

1. **Settings** → **Secrets and variables** → **Actions**
2. Click **New repository secret** and add:

| Secret Name | Value |
|-------------|-------|
| `GROQ_API_KEY` | Your Groq API key |
| `TELEGRAM_BOT_TOKEN` | Your Telegram bot token |
| `TELEGRAM_CHAT_ID` | Your Telegram channel/group chat ID |

### Step 5: Enable GitHub Actions

1. Go to the **Actions** tab in your repository
2. You should see the "Daily Stock Market Update" workflow
3. Click **Enable** if prompted

### Step 6: Test with Manual Run

1. Go to **Actions** → **Daily Stock Market Update**
2. Click **Run workflow** → **Run workflow**
3. Watch the logs for any errors
4. Check your Telegram for the report!

### Step 7: Verify Daily Schedule

The bot is configured to run at:
- **07:00 UTC** (12:30 PM IST) every **Monday–Saturday**
- Sundays are skipped (markets closed)

> ⚠️ GitHub Actions cron may have up to 15 minutes delay on the free tier.

## 🧪 Local Testing

```bash
# Create a virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export GROQ_API_KEY="your-groq-api-key"
export TELEGRAM_BOT_TOKEN="your-telegram-bot-token"
export TELEGRAM_CHAT_ID="your-chat-id"

# Run
python bot.py
```

## 🛡️ Reliability & Error Handling

| Feature | Implementation |
|---------|---------------|
| **Retry Logic** | All API calls retry up to 3 times with backoff |
| **Rate Limit Safety** | Groq 429 errors trigger exponential backoff |
| **Fallback Formatting** | If MarkdownV2 fails, sends plain text |
| **Error Notifications** | Bot sends error alerts to Telegram |
| **Message Chunking** | Messages > 4096 chars are auto-split |
| **Deduplication** | News headlines are deduplicated by title |
| **Logging** | Full structured logging with timestamps |
| **Timeout Protection** | GitHub Actions job has a 10-min timeout |

## ⚙️ Configuration

All settings are configurable via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `GROQ_API_KEY` | *(required)* | Groq API key |
| `TELEGRAM_BOT_TOKEN` | *(required)* | Telegram bot token |
| `TELEGRAM_CHAT_ID` | *(required)* | Target chat/channel ID |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model to use |
| `GROQ_MAX_TOKENS` | `2048` | Max response tokens |
| `GROQ_TEMPERATURE` | `0.4` | LLM temperature |
| `MAX_HEADLINES` | `20` | Max news items to process |
| `MAX_RETRIES` | `3` | Retry count for API calls |
| `RETRY_DELAY_SECONDS` | `5` | Delay between retries |
| `LOG_LEVEL` | `INFO` | Logging level |

## 💰 Cost

**$0** – Everything runs on free tiers:
- ✅ GitHub Actions: 2,000 min/month free
- ✅ Groq API: Free tier with generous limits
- ✅ Telegram Bot API: Free forever
- ✅ RSS feeds: Free and public

## 📝 License

MIT License – Use freely, modify as needed.
