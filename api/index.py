import os
import json
import time
import logging
from datetime import datetime

from flask import Flask, request, jsonify, Response
from dotenv import load_dotenv

load_dotenv()

# ─── LOGGING ───────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# ─── CONFIG ────────────────────────────────────────────────────────────────
# Change topic anytime here or via TOPIC env var
TOPIC                 = os.getenv("TOPIC", "AI engineer interview preparation for freshers")
QUESTIONS_PER_SESSION = int(os.getenv("QUESTIONS_PER_SESSION", "5"))
YOUR_WHATSAPP         = os.getenv("YOUR_WHATSAPP_NUMBER")   # e.g. whatsapp:+91XXXXXXXXXX
CRON_SECRET           = os.getenv("CRON_SECRET", "")        # Set in Vercel dashboard

# ─── DATABASE ──────────────────────────────────────────────────────────────
# Set DATABASE_URL in Vercel for persistent PostgreSQL (Neon / Supabase / etc.)
# Without it, falls back to SQLite (local dev only — resets on each Vercel invocation)
DATABASE_URL = os.getenv("DATABASE_URL")


def _get_conn():
    """Return (connection, db_type) — supports PostgreSQL and SQLite."""
    if DATABASE_URL:
        import psycopg2
        return psycopg2.connect(DATABASE_URL), "postgres"
    import sqlite3
    # /tmp is writable on Vercel but ephemeral; use local file for dev
    path = "/tmp/questions.db" if os.getenv("VERCEL") else "questions.db"
    return sqlite3.connect(path), "sqlite"


def _ph(db_type: str) -> str:
    """Correct query placeholder per DB driver."""
    return "%s" if db_type == "postgres" else "?"


def init_db() -> None:
    """Create table if it doesn't exist."""
    conn, db_type = _get_conn()
    cur = conn.cursor()
    if db_type == "postgres":
        cur.execute("""
            CREATE TABLE IF NOT EXISTS asked_questions (
                id        SERIAL      PRIMARY KEY,
                topic     TEXT        NOT NULL,
                question  TEXT        NOT NULL,
                asked_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
    else:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS asked_questions (
                id        INTEGER  PRIMARY KEY AUTOINCREMENT,
                topic     TEXT     NOT NULL,
                question  TEXT     NOT NULL,
                asked_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
    conn.commit()
    conn.close()


def get_asked_questions(topic: str) -> list:
    conn, db_type = _get_conn()
    cur = conn.cursor()
    ph = _ph(db_type)
    cur.execute(
        f"SELECT question FROM asked_questions WHERE topic = {ph} "
        f"ORDER BY asked_at DESC LIMIT 50",
        (topic,)
    )
    rows = cur.fetchall()
    conn.close()
    return [r[0] for r in rows]


def save_questions(topic: str, questions: list) -> None:
    conn, db_type = _get_conn()
    cur = conn.cursor()
    ph = _ph(db_type)
    for q in questions:
        cur.execute(
            f"INSERT INTO asked_questions (topic, question) VALUES ({ph}, {ph})",
            (topic, q)
        )
    conn.commit()
    conn.close()


def count_questions(topic: str) -> int:
    try:
        conn, db_type = _get_conn()
        cur = conn.cursor()
        ph = _ph(db_type)
        cur.execute(f"SELECT COUNT(*) FROM asked_questions WHERE topic = {ph}", (topic,))
        n = cur.fetchone()[0]
        conn.close()
        return n
    except Exception:
        return -1


# ─── GENERATE Q&A VIA CLAUDE ───────────────────────────────────────────────

def generate_qna(topic: str, count: int = QUESTIONS_PER_SESSION) -> list:
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    already_asked = get_asked_questions(topic)

    avoid_section = ""
    if already_asked:
        numbered = "\n".join(f"{i+1}. {q}" for i, q in enumerate(already_asked))
        avoid_section = (
            "\n\nIMPORTANT: Do NOT repeat any of these already-asked questions:\n"
            + numbered
        )

    prompt = (
        f'You are a study coach. Generate exactly {count} unique, insightful questions '
        f'about "{topic}" with detailed, clear answers.\n\n'
        'Format your response as JSON ONLY (no extra text), like this:\n'
        '{\n'
        '  "questions": [\n'
        '    {\n'
        '      "question": "What is X?",\n'
        '      "answer": "X is... [detailed 3-5 sentence explanation]"\n'
        '    }\n'
        '  ]\n'
        '}'
        + avoid_section
        + "\n\nMake questions progressively cover different aspects and difficulty levels. "
        "Answers should be comprehensive yet easy to understand."
    )

    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=4000,
        messages=[{"role": "user", "content": prompt}]
    )

    text = response.content[0].text.strip()

    # Strip markdown code fences if present
    if text.startswith("```"):
        text = "\n".join(text.split("\n")[1:])
    if text.endswith("```"):
        text = "\n".join(text.split("\n")[:-1])
    text = text.strip()

    data = json.loads(text)
    return data["questions"]


# ─── MESSAGE FORMATTING ────────────────────────────────────────────────────

def format_message(questions: list, topic: str) -> str:
    now = datetime.now()
    day = str(int(now.strftime("%d")))          # strips leading zero cross-platform
    date_str = now.strftime(f"%A, {day} %B")   # e.g. "Thursday, 17 April"

    lines = [f"📚 *Daily Study: {topic}*", f"_{date_str}_", ""]
    for i, item in enumerate(questions, 1):
        lines.append(f"*Q{i}: {item['question']}*")
        lines.append("")
        lines.append(f"💡 {item['answer']}")
        lines.append("")
        lines.append("─" * 30)
        lines.append("")
    lines.append("_Reply with any message to get more questions!_")
    return "\n".join(lines)


def split_message(text: str, max_len: int = 1500) -> list:
    """Split long messages to stay within WhatsApp's ~1600 char limit."""
    if len(text) <= max_len:
        return [text]

    parts, current = [], ""
    for line in text.split("\n"):
        candidate = (current + "\n" + line) if current else line
        if len(candidate) > max_len and current:
            parts.append(current.strip())
            current = line
        else:
            current = candidate
    if current:
        parts.append(current.strip())
    return parts


# ─── CORE SEND FUNCTION ────────────────────────────────────────────────────

def send_questions(trigger: str = "scheduled") -> tuple:
    """Generate questions via Claude and send via Twilio WhatsApp."""
    from twilio.rest import Client as TwilioClient

    logger.info(f"Generating questions [{trigger}] — topic: {TOPIC!r}")
    try:
        questions = generate_qna(TOPIC)
        save_questions(TOPIC, [q["question"] for q in questions])

        full_msg = format_message(questions, TOPIC)
        chunks   = split_message(full_msg)

        tw = TwilioClient(
            os.getenv("TWILIO_ACCOUNT_SID"),
            os.getenv("TWILIO_AUTH_TOKEN")
        )

        for idx, chunk in enumerate(chunks):
            tw.messages.create(
                from_=f"whatsapp:{os.getenv('TWILIO_WHATSAPP_NUMBER')}",
                to=YOUR_WHATSAPP,
                body=chunk
            )
            if idx < len(chunks) - 1:
                time.sleep(0.5)

        msg = f"Sent {len(questions)} questions in {len(chunks)} chunk(s)"
        logger.info(f"✅ {msg}")
        return True, msg

    except Exception as exc:
        logger.exception("Failed to send questions")
        return False, str(exc)


# ─── INITIALIZE DB ON MODULE LOAD (cold start) ────────────────────────────
try:
    init_db()
except Exception as _e:
    logger.warning(f"DB init skipped at load time: {_e}")


# ─── ROUTES ────────────────────────────────────────────────────────────────

@app.get("/")
def health():
    """Health check — shows current status."""
    return jsonify({
        "status":          "running",
        "topic":           TOPIC,
        "questions_asked": count_questions(TOPIC),
        "scheduled":       "6:00 AM IST (00:30 UTC) daily via Vercel Cron",
        "database":        "postgres" if DATABASE_URL else "sqlite (local dev only)",
    })


@app.post("/send-questions")
def cron_endpoint():
    """
    Vercel Cron Job calls this endpoint daily at 6 AM IST.
    Protected by CRON_SECRET (set in Vercel dashboard).
    """
    auth = request.headers.get("Authorization", "")
    if CRON_SECRET and auth != f"Bearer {CRON_SECRET}":
        logger.warning("Cron request rejected — bad secret")
        return jsonify({"error": "Unauthorized"}), 401

    ok, msg = send_questions("scheduled")
    return jsonify({"success": ok, "message": msg}), (200 if ok else 500)


@app.post("/webhook")
def webhook():
    """
    Twilio sends incoming WhatsApp messages here.
    Configure this URL in Twilio: https://<your-vercel-app>.vercel.app/webhook
    """
    from_number = request.form.get("From", "")
    body        = request.form.get("Body", "").strip()
    logger.info(f"📨 Incoming from {from_number!r}: {body!r}")

    # Twilio requires a 200 response — reply immediately with empty TwiML
    if from_number != YOUR_WHATSAPP:
        logger.warning("⚠️ Unknown sender — ignoring")
        return Response("", status=200, mimetype="text/xml")

    # On Vercel Hobby (10s timeout), Claude + Twilio may be close to the limit.
    # Upgrade to Vercel Pro for a 60-second function timeout if needed.
    send_questions("on-demand")
    return Response("", status=200, mimetype="text/xml")


@app.get("/test-send")
def test_send():
    """Manual trigger — useful for testing before going live."""
    ok, msg = send_questions("manual-test")
    return jsonify({"success": ok, "message": msg}), (200 if ok else 500)


# ─── LOCAL DEV ENTRY POINT ────────────────────────────────────────────────
if __name__ == "__main__":
    logger.info("🚀 Starting WhatsApp Study Agent locally…")
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 3000)), debug=True)
