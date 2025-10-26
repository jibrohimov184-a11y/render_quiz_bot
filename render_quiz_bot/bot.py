import os
import json
import logging
import sqlite3
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes

# Read token from environment
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is not set. Set it in Render env vars.")

DB_PATH = "quiz.db"
QUESTIONS_FILE = "questions.json"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def init_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        test_id TEXT,
        score INTEGER,
        total INTEGER,
        details TEXT,
        ts DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)
    con.commit()
    con.close()

def load_questions():
    p = Path(QUESTIONS_FILE)
    if not p.exists():
        return []
    with p.open('r', encoding='utf-8') as f:
        return json.load(f)

QUESTIONS = load_questions()
SESSIONS = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [
        [InlineKeyboardButton("Testlarni ko'rish", callback_data="list_tests")],
        [InlineKeyboardButton("Natijalarim", callback_data="my_results")]
    ]
    await update.message.reply_text("Assalomu alaykum! Test botga xush kelibsiz.", reply_markup=InlineKeyboardMarkup(kb))

async def list_tests_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not QUESTIONS:
        await q.edit_message_text("Hozircha testlar mavjud emas.")
        return
    buttons = [[InlineKeyboardButton(t["title"], callback_data=f"take::{t['test_id']}")] for t in QUESTIONS]
    await q.edit_message_text("Qaysi testni tanlaysiz?", reply_markup=InlineKeyboardMarkup(buttons))

async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data

    if data == "list_tests":
        return await list_tests_callback(update, context)

    if data == "my_results":
        uid = update.effective_user.id
        con = sqlite3.connect(DB_PATH)
        cur = con.cursor()
        cur.execute("SELECT test_id, score, total, ts FROM attempts WHERE user_id=? ORDER BY ts DESC LIMIT 20", (uid,))
        rows = cur.fetchall()
        con.close()
        if not rows:
            await q.edit_message_text("Siz hali test topshirmagansiz.")
            return
        text = "Sizning so'nggi natijalaringiz:\n\n" + "\n".join([f"{r[0]} — {r[1]}/{r[2]} ({r[3]})" for r in rows])
        await q.edit_message_text(text)
        return

    if data.startswith("take::"):
        test_id = data.split("::",1)[1]
        test = next((t for t in QUESTIONS if t["test_id"]==test_id), None)
        if not test:
            await q.edit_message_text("Test topilmadi.")
            return
        chat_id = q.message.chat_id
        SESSIONS[chat_id] = {"test": test, "pos": 0, "answers": []}
        await send_next_question(chat_id, context)
        return

    if data.startswith("ans::"):
        parts = data.split("::")
        chat = q.message.chat_id
        opt_index = int(parts[2])
        session = SESSIONS.get(chat)
        if not session:
            await q.answer("Session topilmadi.")
            return
        session["answers"].append(opt_index)
        session["pos"] += 1
        await q.edit_message_reply_markup(None)
        await send_next_question(chat, context)
        return

async def send_next_question(chat_id, context: ContextTypes.DEFAULT_TYPE):
    session = SESSIONS.get(chat_id)
    if not session:
        return
    test = session["test"]
    pos = session["pos"]
    if pos >= len(test["questions"]):
        await finish_test(chat_id, context)
        return
    q = test["questions"][pos]
    text = f"Savol {pos+1}/{len(test['questions'])}:\n\n{q['text']}"
    kb = [[InlineKeyboardButton(opt, callback_data=f"ans::{chat_id}::{i}")] for i,opt in enumerate(q["options"])]
    await context.bot.send_message(chat_id, text, reply_markup=InlineKeyboardMarkup(kb))

async def finish_test(chat_id, context: ContextTypes.DEFAULT_TYPE):
    session = SESSIONS.get(chat_id)
    if not session:
        return
    test = session["test"]
    answers = session["answers"]
    correct = 0
    details = []
    for i,q in enumerate(test["questions"]):
        got = answers[i] if i < len(answers) else None
        ok = (got == q.get("answer"))
        if ok:
            correct += 1
        details.append({"q": q["text"], "got": got, "correct": q.get("answer"), "ok": ok})
    total = len(test["questions"])
    # save to sqlite
    try:
        user = await context.bot.get_chat(chat_id)
        con = sqlite3.connect(DB_PATH)
        cur = con.cursor()
        cur.execute("INSERT INTO attempts (user_id, username, test_id, score, total, details) VALUES (?, ?, ?, ?, ?, ?)",
                    (user.id, user.username or user.first_name, session.get("test_id","unknown"), correct, total, json.dumps(details, ensure_ascii=False)))
        con.commit()
        con.close()
    except Exception:
        pass
    percent = round(correct/total*100,1) if total else 0
    await context.bot.send_message(chat_id, f"✅ Test tugadi!\nNatija: {correct}/{total} ({percent}%)")
    del SESSIONS[chat_id]

def main():
    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(callback_router))
    logger.info("Bot is starting...")
    app.run_polling()

if __name__ == "__main__":
    main()
