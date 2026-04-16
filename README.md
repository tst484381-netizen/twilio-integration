# 📚 WhatsApp Daily Study Agent

Sends 5-6 AI-generated Q&As every morning at 6 AM IST.
Reply to any message to instantly get more questions. Never repeats a question.

---

## ✅ What You Need (all free or low-cost)

| Service | Purpose | Cost |
|---|---|---|
| [Twilio](https://twilio.com) | Send WhatsApp messages | Free sandbox / ~$0.005/msg |
| [Anthropic](https://console.anthropic.com) | Generate questions | ~$0.002 per session |
| [Railway](https://railway.app) | Host the server 24/7 | Free tier available |

---

## 🚀 Step-by-Step Setup

### Step 1 — Get your API keys

**Twilio:**
1. Sign up at twilio.com → go to Console
2. Copy `Account SID` and `Auth Token`
3. Go to **Messaging → Try it out → Send a WhatsApp message**
4. Note the sandbox number (usually `+14155238886`)
5. Follow the on-screen steps to connect YOUR WhatsApp to the sandbox
   (you'll send a join code like "join autumn-butterfly" to +14155238886)

**Anthropic:**
1. Sign up at console.anthropic.com
2. Go to API Keys → Create Key
3. Copy it

---

### Step 2 — Set up the project

```bash
# Clone or copy these files into a folder
mkdir whatsapp-study-agent && cd whatsapp-study-agent

# Copy the files: index.js, package.json, .env.example

# Install dependencies
npm install

# Create your .env file
cp .env.example .env
# Fill in your keys in .env
```

---

### Step 3 — Choose your topic

Open `index.js` and find line 11:

```js
const TOPIC = "JavaScript advanced concepts";
```

Change it to anything:
- `"System Design Interview questions"`
- `"UPSC History"`
- `"Machine Learning fundamentals"`
- `"English vocabulary for IELTS"`

---

### Step 4 — Deploy to Railway (free hosting)

1. Push your code to a GitHub repo
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub
3. Add environment variables (paste from your `.env` file)
4. Railway gives you a public URL like `https://your-app.railway.app`

---

### Step 5 — Connect Twilio Webhook

1. In Twilio Console → Messaging → Settings → WhatsApp Sandbox Settings
2. Set **"When a message comes in"** to:
   ```
   https://your-app.railway.app/webhook
   ```
3. Set method to `HTTP POST`
4. Save

---

### Step 6 — Test it!

Visit `https://your-app.railway.app/test-send` in your browser.
You should receive a WhatsApp message within ~10 seconds!

---

## 💬 Usage

| Action | What happens |
|---|---|
| Wait for 6 AM | Automatically get 5-6 fresh Q&As |
| Send ANY message to the bot number | Instantly get more questions |
| Visit `/` in browser | See status & question count |

---

## 🔧 Customization

**Change number of questions per session** (line 14 in index.js):
```js
const QUESTIONS_PER_SESSION = 6; // or 8, 10...
```

**Change schedule time** (line 93 in index.js):
```js
// Format: 'minute hour * * *'
cron.schedule('30 0 * * *', ...)  // 6:00 AM IST (00:30 UTC)
cron.schedule('0 2 * * *', ...)   // 7:30 AM IST
cron.schedule('30 3 * * *', ...)  // 9:00 AM IST
```

**Reset questions** (to start fresh):
```bash
# Delete the database file and restart
rm questions.db && npm start
```

---

## 🏗️ How it works

```
6 AM cron → generateQnA() → Claude API → formatMessage() → Twilio → Your WhatsApp
Your reply → /webhook → generateQnA() → Twilio → Your WhatsApp
SQLite DB tracks all asked questions → Claude avoids repeating them
```

---

## ⚠️ Troubleshooting

**Not receiving messages?**
- Make sure your WhatsApp is connected to Twilio sandbox (send the join code again)
- Check Railway logs for errors
- Visit `/` to confirm server is running

**Questions repeating?**
- The DB stores all past questions. If it starts repeating, the topic is exhausted — change `TOPIC` or delete `questions.db`

**Webhook not working?**
- Twilio needs a public HTTPS URL. Railway provides this automatically.
- Make sure webhook URL ends in `/webhook`
