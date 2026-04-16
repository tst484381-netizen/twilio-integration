require('dotenv').config();
const express = require('express');
const cron = require('node-cron');
const twilio = require('twilio');
const Anthropic = require('@anthropic-ai/sdk');
const Database = require('better-sqlite3');

const app = express();
app.use(express.urlencoded({ extended: false }));
app.use(express.json());

// ─── CONFIG ────────────────────────────────────────────────────────────────
// Set your topic here — change anytime!
const TOPIC = "Ai engineer interview preparation for freshers";

// How many questions to send per session
const QUESTIONS_PER_SESSION = 5;

// Your WhatsApp number (with country code, e.g. "whatsapp:+919876543210")
const YOUR_WHATSAPP = process.env.YOUR_WHATSAPP_NUMBER;

// ─── CLIENTS ───────────────────────────────────────────────────────────────
const twilioClient = twilio(process.env.TWILIO_ACCOUNT_SID, process.env.TWILIO_AUTH_TOKEN);
const anthropic = new Anthropic({ apiKey: process.env.ANTHROPIC_API_KEY });
const db = new Database('questions.db');

// ─── DATABASE SETUP ────────────────────────────────────────────────────────
db.exec(`
  CREATE TABLE IF NOT EXISTS asked_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    question TEXT NOT NULL,
    asked_at DATETIME DEFAULT CURRENT_TIMESTAMP
  )
`);

function getAskedQuestions(topic) {
  const rows = db.prepare('SELECT question FROM asked_questions WHERE topic = ?').all(topic);
  return rows.map(r => r.question);
}

function saveQuestions(topic, questions) {
  const stmt = db.prepare('INSERT INTO asked_questions (topic, question) VALUES (?, ?)');
  for (const q of questions) {
    stmt.run(topic, q);
  }
}

// ─── GENERATE Q&A VIA CLAUDE ───────────────────────────────────────────────
async function generateQnA(topic, count = QUESTIONS_PER_SESSION) {
  const alreadyAsked = getAskedQuestions(topic);
  
  const avoidSection = alreadyAsked.length > 0
    ? `\n\nIMPORTANT: Do NOT repeat any of these already-asked questions:\n${alreadyAsked.slice(-50).map((q, i) => `${i + 1}. ${q}`).join('\n')}`
    : '';

  const prompt = `You are a study coach. Generate exactly ${count} unique, insightful questions about "${topic}" with detailed, clear answers.

Format your response as JSON ONLY (no extra text), like this:
{
  "questions": [
    {
      "question": "What is X?",
      "answer": "X is... [detailed 3-5 sentence explanation]"
    }
  ]
}${avoidSection}

Make questions progressively cover different aspects and difficulty levels. Answers should be comprehensive yet easy to understand.`;

  const response = await anthropic.messages.create({
    model: 'claude-opus-4-5',
    max_tokens: 4000,
    messages: [{ role: 'user', content: prompt }]
  });

  const text = response.content[0].text.trim();
  
  // Strip markdown code fences if present
  const clean = text.replace(/^```json\s*/i, '').replace(/```\s*$/, '').trim();
  const data = JSON.parse(clean);
  return data.questions;
}

// ─── FORMAT & SEND WHATSAPP MESSAGE ────────────────────────────────────────
function formatMessage(questions, topic) {
  const date = new Date().toLocaleDateString('en-IN', { 
    weekday: 'long', day: 'numeric', month: 'long' 
  });
  
  let msg = `📚 *Daily Study: ${topic}*\n_${date}_\n\n`;
  
  questions.forEach((item, i) => {
    msg += `*Q${i + 1}: ${item.question}*\n\n`;
    msg += `💡 ${item.answer}\n\n`;
    msg += `${'─'.repeat(30)}\n\n`;
  });
  
  msg += `_Reply with any message to get more questions!_`;
  return msg;
}

async function sendQuestions(triggerType = 'scheduled') {
  console.log(`[${new Date().toISOString()}] Generating questions (${triggerType})...`);
  
  try {
    const questions = await generateQnA(TOPIC);
    
    // Save to DB so they won't repeat
    saveQuestions(TOPIC, questions.map(q => q.question));
    
    const message = formatMessage(questions, TOPIC);
    
    // WhatsApp has a 1600 char limit per message — split if needed
    const chunks = splitMessage(message, 1500);
    
    for (const chunk of chunks) {
      await twilioClient.messages.create({
        from: `whatsapp:${process.env.TWILIO_WHATSAPP_NUMBER}`,
        to: YOUR_WHATSAPP,
        body: chunk
      });
      // Small delay between chunks
      if (chunks.length > 1) await new Promise(r => setTimeout(r, 500));
    }
    
    console.log(`✅ Sent ${questions.length} questions via WhatsApp`);
  } catch (err) {
    console.error('❌ Error sending questions:', err.message);
  }
}

function splitMessage(text, maxLen) {
  if (text.length <= maxLen) return [text];
  
  const parts = [];
  let current = '';
  const lines = text.split('\n');
  
  for (const line of lines) {
    if ((current + '\n' + line).length > maxLen && current) {
      parts.push(current.trim());
      current = line;
    } else {
      current += (current ? '\n' : '') + line;
    }
  }
  if (current) parts.push(current.trim());
  return parts;
}

// ─── DAILY SCHEDULER (6 AM IST = 0:30 UTC) ────────────────────────────────
// IST is UTC+5:30, so 6:00 AM IST = 00:30 UTC
cron.schedule('30 0 * * *', () => {
  sendQuestions('scheduled');
}, { timezone: 'Asia/Kolkata' });

console.log('⏰ Scheduler set for 6:00 AM IST daily');

// ─── WEBHOOK: receives your WhatsApp reply ─────────────────────────────────
app.post('/webhook', async (req, res) => {
  const from = req.body.From;
  const body = (req.body.Body || '').trim().toLowerCase();
  
  console.log(`📨 Received message from ${from}: "${body}"`);
  
  // Respond immediately with 200 (Twilio requires this)
  res.status(200).send('OK');
  
  // Only respond to YOUR number
  if (from !== YOUR_WHATSAPP) {
    console.log('⚠️  Message from unknown number, ignoring.');
    return;
  }
  
  // Any message triggers more questions!
  await sendQuestions('on-demand');
});

// ─── HEALTH CHECK ──────────────────────────────────────────────────────────
app.get('/', (req, res) => {
  const count = db.prepare('SELECT COUNT(*) as c FROM asked_questions WHERE topic = ?').get(TOPIC);
  res.json({ 
    status: 'running', 
    topic: TOPIC,
    questionsAsked: count.c,
    nextScheduled: '6:00 AM IST daily'
  });
});

// Manual trigger for testing
app.get('/test-send', async (req, res) => {
  res.json({ message: 'Sending test questions...' });
  await sendQuestions('manual-test');
});

// ─── START SERVER ──────────────────────────────────────────────────────────
const PORT = process.env.PORT || 3000;
app.listen(PORT, () => {
  console.log(`🚀 WhatsApp Study Agent running on port ${PORT}`);
  console.log(`📖 Topic: ${TOPIC}`);
  console.log(`🌐 Webhook URL: http://your-server.com/webhook`);
});
