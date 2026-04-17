# 📚 WhatsApp Study Agent (Python + Vercel)

An AI-powered bot that sends **daily study Q&A** to your WhatsApp using:
- **Claude** (Anthropic) to generate questions
- **Twilio** to deliver them via WhatsApp
- **Vercel** for serverless hosting & cron scheduling

---

## Project Structure

```
whatsapp automation/
├── api/
│   └── index.py        ← Flask app (Vercel serverless function)
├── requirements.txt    ← Python dependencies
├── vercel.json         ← Vercel config + cron schedule
├── .env                ← Local secrets (never commit)
├── .env.example        ← Template for environment variables
└── README.md
```

---

## How It Works

| Trigger | What Happens |
|---|---|
| **6 AM IST daily** | Vercel Cron hits `POST /send-questions` → Claude generates 5 Q&As → sent to your WhatsApp |
| **You reply** | Twilio hits `POST /webhook` → new batch of 5 Q&As sent instantly |
| **GET /** | Health check — shows topic, question count, DB type |
| **GET /test-send** | Manual trigger for testing |

Questions are stored in PostgreSQL to prevent repetition across days.

---

## Local Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your real keys
```

### 3. Run locally

```bash
python api/index.py
```

App runs at `http://localhost:3000`

### 4. Expose webhook (for Twilio)

```bash
# Install ngrok: https://ngrok.com
ngrok http 3000
# Copy the HTTPS URL → paste into Twilio WhatsApp sandbox settings
```

---

## Deploy to Vercel

### 1. Push to GitHub

```bash
git add .
git commit -m "Convert to Python + Vercel"
git push
```

> **Delete `index.js`** before pushing — it's no longer used.

### 2. Import into Vercel

1. Go to [vercel.com](https://vercel.com) → **New Project** → Import your repo
2. Vercel auto-detects Python via `vercel.json`

### 3. Set Environment Variables in Vercel Dashboard

Go to **Settings → Environment Variables** and add:

| Variable | Value |
|---|---|
| `ANTHROPIC_API_KEY` | Your Claude API key |
| `TWILIO_ACCOUNT_SID` | From Twilio console |
| `TWILIO_AUTH_TOKEN` | From Twilio console |
| `TWILIO_WHATSAPP_NUMBER` | e.g. `+12183062946` |
| `YOUR_WHATSAPP_NUMBER` | `whatsapp:+91XXXXXXXXXX` |
| `CRON_SECRET` | Random secret (see below) |
| `DATABASE_URL` | PostgreSQL connection string |

**Generate CRON_SECRET:**
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### 4. Set up PostgreSQL (free options)

| Provider | Free Tier |
|---|---|
| [Neon](https://neon.tech) | 512 MB, serverless-native ✅ |
| [Supabase](https://supabase.com) | 500 MB ✅ |
| [Aiven](https://aiven.io) | 5 GB trial ✅ |

Copy the **connection string** → paste as `DATABASE_URL`.

### 5. Configure Twilio Webhook

In Twilio Console → **WhatsApp Sandbox / Phone Number → When a message comes in**:

```
https://<your-app>.vercel.app/webhook
```

Method: **HTTP POST**

---

## Cron Schedule

The bot runs at **6:00 AM IST = 00:30 UTC** via:

```json
{ "path": "/send-questions", "schedule": "30 0 * * *" }
```

> Vercel Hobby (free) supports 2 cron jobs with daily frequency.

---

## Change the Study Topic

Edit `TOPIC` in `api/index.py` (line 21) or set a `TOPIC` env var:

```
TOPIC=System Design interview preparation
```

---

## ⚠️ Vercel Function Timeout

- **Hobby plan**: 10s max per function
- **Pro plan**: 60s max per function

Claude + Twilio combined usually takes 8–15 seconds. If webhook responses time out, upgrade to Vercel Pro or use a background queue (e.g. [Upstash QStash](https://upstash.com/qstash)).
