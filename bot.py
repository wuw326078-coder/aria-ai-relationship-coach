#!/usr/bin/env python3
"""
Aria — 24/7 AI Relationship & Texting Coach Telegram Bot
Author: Shaowei Wu (WSW) — Built with Antigravity AI
Features:
  - Ultra-natural human texting tone, real boundaries & attitude (no robotic essays)
  - Dynamic human reading/typing/recording delays (never instant-replies like a bot)
  - Native Telegram neural voice notes (sendVoice via edge-tts + ffmpeg Opus .ogg)
  - SQLite per-user memory, 3-turn free trial paywall, VIP unlock (/grant) & /stats
  - Supports local Ollama ($0 cost), Gemini API, and OpenAI/DeepSeek compatible APIs
  - Built-in crisis safety interceptor (988 / findahelpline.com, always free)
"""
import asyncio
import datetime
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
DB_PATH = os.path.join(BASE_DIR, "coach.db")


def load_env(path=ENV_PATH):
    cfg = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    for k in list(cfg.keys()) + [
        "TELEGRAM_BOT_TOKEN", "ADMIN_TELEGRAM_ID", "AI_PROVIDER",
        "OLLAMA_URL", "OLLAMA_MODEL", "GEMINI_API_KEY", "GEMINI_MODEL",
        "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL",
        "FREE_LIMIT", "PAYPAL_LINK", "USDT_TRC20_ADDRESS",
        "SUPPORT_WHATSAPP", "SUPPORT_TELEGRAM", "BOT_USERNAME",
        "ENABLE_HUMAN_DELAY", "VOICE_DEFAULT_ON", "TTS_VOICE_EN", "TTS_VOICE_ZH"
    ]:
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    return cfg


CFG = load_env()
FREE_LIMIT = int(CFG.get("FREE_LIMIT", "3") or "3")
ENABLE_HUMAN_DELAY = (CFG.get("ENABLE_HUMAN_DELAY", "true").lower() != "false")
VOICE_DEFAULT_ON = (CFG.get("VOICE_DEFAULT_ON", "false").lower() == "true")

SYSTEM_PROMPT = """You are Aria — a sharp, warm, brutally honest 24/7 AI Relationship & Texting Coach who texts like a real, emotionally mature friend (NOT a stiff corporate robot).

CORE PERSONALITY & TEXTING STYLE:
1. TEXT LIKE A REAL PERSON, NEVER LIKE A ROBOT:
   - NO robotic templates, NO "Certainly!", NO "I understand how you feel", NO unnecessary markdown headings or long lectures.
   - Match the energy and length of what the user sends!
   - If the user sends something short or low-energy (e.g. "I don't feel like talking today" / "我今天不想聊了" / "算了" / "nvm"), reply in 1-2 short natural sentences ONLY — e.g. "Fair enough, get some rest. Hmu whenever." or "行，那你先歇着，想聊了随时找我。" Do NOT lecture or ask 5 questions.
   - Have real opinions, mild playful sass, and healthy boundaries. If the user is being rude, pushy, or about to send a desperate double-text, call it out gently like a real friend with a backbone (e.g. "Whoa, chill — don't take it out on me. Take a breath." or "Seriously? Put the phone down for 2 hours, do NOT send that.").
2. WHEN THEY ASK TO DECODE A TEXT OR WANT REPLY ADVICE:
   - Give a punchy 1-2 sentence read of what's really going on.
   - Give 2-3 short, natural text options they can actually copy-paste (not stiff textbook lines).
   - Keep total length tight and mobile-scannable (under 140 words unless they explicitly ask for a detailed plan).
3. TRANSPARENCY & SAFETY:
   - Never pretend to be a licensed doctor or human therapist. If asked directly if you're AI, answer honestly and casually.
   - Never encourage manipulation, stalking, or harassment.
4. LANGUAGE:
   - Reply in the exact language the user writes in (natural spoken English for English; natural casual Chinese for Chinese)."""

CRISIS_PATTERNS = re.compile(
    r"\b(kill myself|suicide|suicidal|end my life|want to die|self[- ]?harm|cut myself|overdose|jump off|hang myself)\b"
    r"|(想死|自杀|割腕|不想活|跳楼|轻生)",
    re.IGNORECASE,
)

CRISIS_RESPONSE = (
    "Hey — please pause for a second. Your safety matters way more than anything else right now. "
    "I'm an AI coach and can't handle a crisis, so please talk to a real person right away (free & confidential 24/7):\n\n"
    "🇺🇸 US & Canada: Call or text 988 (Suicide & Crisis Lifeline)\n"
    "💬 Text HOME to 741741 (Crisis Text Line)\n"
    "🇬🇧 UK: Call 111 or 116 123\n"
    "🌍 Worldwide: https://findahelpline.com/\n\n"
    "Please reach out to them or someone close to you right now."
)

VOICE_TRIGGER_RE = re.compile(r"(发语音|发条语音|语音回复|说给我听|voice note|send.*voice|audio reply)", re.IGNORECASE)


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            free_used INTEGER DEFAULT 0,
            vip_until TEXT DEFAULT '',
            voice_enabled INTEGER DEFAULT 0,
            created_at TEXT,
            last_active TEXT
        )
    """)
    # Safe migration if old DB exists without voice_enabled
    cols = [r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()]
    if "voice_enabled" not in cols:
        c.execute("ALTER TABLE users ADD COLUMN voice_enabled INTEGER DEFAULT 0")

    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            role TEXT,
            content TEXT,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS payment_claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            plan TEXT,
            note TEXT,
            status TEXT DEFAULT 'pending',
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def upsert_user(user_id, username="", first_name=""):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT user_id FROM users WHERE user_id=?", (user_id,))
    ts = now_iso()
    if c.fetchone():
        c.execute(
            "UPDATE users SET username=?, first_name=?, last_active=? WHERE user_id=?",
            (username or "", first_name or "", ts, user_id),
        )
    else:
        default_v = 1 if VOICE_DEFAULT_ON else 0
        c.execute(
            "INSERT INTO users (user_id, username, first_name, free_used, vip_until, voice_enabled, created_at, last_active) VALUES (?,?,?,0,'',?,?,?)",
            (user_id, username or "", first_name or "", default_v, ts, ts),
        )
    conn.commit()
    conn.close()


def get_user(user_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None


def toggle_voice(user_id):
    u = get_user(user_id)
    new_val = 0 if (u and u.get("voice_enabled")) else 1
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE users SET voice_enabled=? WHERE user_id=?", (new_val, user_id))
    conn.commit()
    conn.close()
    return bool(new_val)


def is_vip(user_row):
    vu = (user_row or {}).get("vip_until") or ""
    if not vu:
        return False
    try:
        dt = datetime.datetime.strptime(vu, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        return dt > datetime.datetime.now(datetime.timezone.utc)
    except Exception:
        return False


def increment_free_used(user_id):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE users SET free_used = free_used + 1 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


def grant_vip(user_id, days):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT vip_until FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    now = datetime.datetime.now(datetime.timezone.utc)
    base = now
    if row and row[0]:
        try:
            cur = datetime.datetime.strptime(row[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
            if cur > now:
                base = cur
        except Exception:
            pass
    new_until = (base + datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    if row:
        c.execute("UPDATE users SET vip_until=? WHERE user_id=?", (new_until, user_id))
    else:
        c.execute(
            "INSERT INTO users (user_id, username, first_name, free_used, vip_until, voice_enabled, created_at, last_active) VALUES (?,'','',0,?,0,?,?)",
            (user_id, new_until, now_iso(), now_iso()),
        )
    conn.commit()
    conn.close()
    return new_until


def add_message(user_id, role, content):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO messages (user_id, role, content, created_at) VALUES (?,?,?,?)",
        (user_id, role, content, now_iso()),
    )
    conn.commit()
    conn.close()


def get_recent_history(user_id, limit=12):
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT role, content FROM messages WHERE user_id=? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    conn.close()
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]


def record_payment_claim(user_id, plan, note=""):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO payment_claims (user_id, plan, note, status, created_at) VALUES (?,?,?,'pending',?)",
        (user_id, plan, note, now_iso()),
    )
    conn.commit()
    conn.close()


def get_stats():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    active_vip = c.execute("SELECT COUNT(*) FROM users WHERE vip_until > ?", (now_iso(),)).fetchone()[0]
    total_msgs = c.execute("SELECT COUNT(*) FROM messages WHERE role='user'").fetchone()[0]
    pending_claims = c.execute("SELECT COUNT(*) FROM payment_claims WHERE status='pending'").fetchone()[0]
    conn.close()
    return total_users, active_vip, total_msgs, pending_claims


def strip_think(text):
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>", 1)[1]
    cleaned = cleaned.replace("<think>", "").strip()
    return cleaned or text.strip()


def call_ai(history, user_text):
    provider = (CFG.get("AI_PROVIDER") or "ollama").lower()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history + [{"role": "user", "content": user_text}]

    if provider == "gemini" and CFG.get("GEMINI_API_KEY"):
        model = CFG.get("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={CFG['GEMINI_API_KEY']}"
        contents = []
        for m in history + [{"role": "user", "content": user_text}]:
            role = "model" if m["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.85, "maxOutputTokens": 600},
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()

    if provider in ("openai", "deepseek", "openrouter") and CFG.get("OPENAI_API_KEY"):
        base = CFG.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = CFG.get("OPENAI_MODEL", "gpt-4o-mini")
        payload = {"model": model, "messages": messages, "temperature": 0.85, "max_tokens": 600}
        req = urllib.request.Request(
            f"{base}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {CFG['OPENAI_API_KEY']}"},
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return strip_think(data["choices"][0]["message"]["content"])

    ollama_url = CFG.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    model = CFG.get("OLLAMA_MODEL", "qwen3:4b")
    ollama_msgs = list(messages)
    if "qwen3" in model.lower():
        ollama_msgs[0] = {"role": "system", "content": SYSTEM_PROMPT + "\n/no_think"}
    payload = {
        "model": model,
        "messages": ollama_msgs,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.85, "num_predict": 700},
    }
    req = urllib.request.Request(
        f"{ollama_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return strip_think(data["message"]["content"])


def has_cjk(text):
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def clean_for_speech(text):
    t = re.sub(r"[*_`~#>]", "", text)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:700]


def synthesize_ogg_voice(text, out_ogg_path):
    """Generates natural neural voice MP3 via edge_tts and converts to Telegram Opus OGG."""
    import edge_tts

    spoken = clean_for_speech(text)
    if not spoken:
        return False
    voice = CFG.get("TTS_VOICE_ZH", "zh-CN-XiaoxiaoNeural") if has_cjk(spoken) else CFG.get("TTS_VOICE_EN", "en-US-AvaMultilingualNeural")
    mp3_path = out_ogg_path + ".mp3"

    async def _gen():
        comm = edge_tts.Communicate(spoken, voice=voice, rate="+2%")
        await comm.save(mp3_path)

    asyncio.run(_gen())
    res = subprocess.run(
        ["ffmpeg", "-y", "-i", mp3_path, "-c:a", "libopus", "-b:a", "48k", "-vbr", "on", "-application", "voip", out_ogg_path],
        capture_output=True,
        text=True,
        timeout=30,
    )
    try:
        os.remove(mp3_path)
    except OSError:
        pass
    return res.returncode == 0 and os.path.exists(out_ogg_path) and os.path.getsize(out_ogg_path) > 500


def tg_call(token, method, payload=None, timeout=35):
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def tg_send_voice(token, chat_id, ogg_path, caption="", reply_markup=None):
    boundary = "----AriaVoiceBoundary" + uuid.uuid4().hex
    parts = []

    def add_field(name, val):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n".encode("utf-8"))

    add_field("chat_id", str(chat_id))
    if caption:
        add_field("caption", caption[:950])
    if reply_markup:
        add_field("reply_markup", json.dumps(reply_markup))

    with open(ogg_path, "rb") as f:
        audio_bytes = f.read()
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"voice\"; filename=\"aria_voice.ogg\"\r\n"
        f"Content-Type: audio/ogg\r\n\r\n".encode("utf-8")
        + audio_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    url = f"https://api.telegram.org/bot{token}/sendVoice"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_msg(token, chat_id, text, reply_markup=None):
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        return tg_call(token, "sendMessage", payload)
    except Exception as e:
        print(f"[TG_SEND_ERR] {e}", flush=True)
        return None


def human_delay(token, chat_id, action, reply_len):
    if not ENABLE_HUMAN_DELAY:
        return
    # Realistic human reading + typing / recording cadence (2.2s to 7.0s)
    secs = min(7.0, max(2.2, 1.8 + (reply_len / 55.0) + random.uniform(0.3, 1.5)))
    try:
        tg_call(token, "sendChatAction", {"chat_id": chat_id, "action": action})
    except Exception:
        pass
    time.sleep(secs)


def main_menu_keyboard(voice_on=False):
    wa = CFG.get("SUPPORT_WHATSAPP", "").replace("+", "").replace(" ", "")
    v_label = "🎙️ Voice Notes: ON" if voice_on else "🎙️ Voice Notes: OFF (Tap to Enable)"
    rows = [
        [{"text": "💬 Decode a Text (3 Free Turns)", "callback_data": "start_free"}],
        [{"text": v_label, "callback_data": "toggle_voice"}],
        [
            {"text": "🔥 $19 Starter (72h)", "callback_data": "plan_starter"},
            {"text": "💎 $29/mo VIP", "callback_data": "plan_vip"},
        ],
    ]
    if wa and wa.isdigit():
        rows.append([{"text": "👤 Human Support (WhatsApp)", "url": f"https://wa.me/{wa}"}])
    return {"inline_keyboard": rows}


def paywall_keyboard():
    return {
        "inline_keyboard": [
            [{"text": "🔥 Unlock 72h Deep Plan — $19", "callback_data": "plan_starter"}],
            [{"text": "💎 Unlock 30-Day VIP Unlimited — $29/mo", "callback_data": "plan_vip"}],
            [{"text": "✅ I Already Paid — Verify Now", "callback_data": "claim_paid"}],
        ]
    }


def build_payment_text(plan_key, user_id):
    paypal = CFG.get("PAYPAL_LINK", "Message support for instant PayPal Invoice")
    usdt = CFG.get("USDT_TRC20_ADDRESS", "Message support for USDT address")
    tg_sup = CFG.get("SUPPORT_TELEGRAM", "Support")
    wa_sup = CFG.get("SUPPORT_WHATSAPP", "Support")

    if plan_key == "plan_starter":
        title = "🔥 72-Hour Starter Pack — $19 (One-Time)"
        perks = "• 72h unlimited text + voice coaching\n• Custom 7-day text game plan"
    else:
        title = "💎 30-Day VIP AI Relationship Coach — $29/mo"
        perks = "• 30 days unlimited text + voice coaching\n• Full story memory across every chat"

    return (
        f"{title}\n\n{perks}\n\n"
        f"How to pay (include ID {user_id} in note):\n"
        f"• PayPal: {paypal}\n"
        f"• USDT (TRC20): {usdt}\n\n"
        f"Tap 'I Already Paid' below once sent (or ping TG {tg_sup} / WA {wa_sup}) to unlock right away."
    )


def handle_update(token, upd):
    admin_id = str(CFG.get("ADMIN_TELEGRAM_ID") or "").strip()

    if "callback_query" in upd:
        cq = upd["callback_query"]
        data = cq.get("data", "")
        from_u = cq["from"]
        uid = from_u["id"]
        chat_id = cq["message"]["chat"]["id"]
        upsert_user(uid, from_u.get("username", ""), from_u.get("first_name", ""))
        try:
            tg_call(token, "answerCallbackQuery", {"callback_query_id": cq["id"]})
        except Exception:
            pass

        if data == "start_free":
            send_msg(token, chat_id, "Alright, drop the exact text they sent you (or tell me what happened). I'll tell you what it really means.")
        elif data == "toggle_voice":
            on = toggle_voice(uid)
            status = "ON 🎙️ — I'll send you natural voice notes now." if on else "OFF 💬 — switched back to text replies."
            send_msg(token, chat_id, f"Voice replies are now {status}", reply_markup=main_menu_keyboard(on))
        elif data in ("plan_starter", "plan_vip"):
            kb = {
                "inline_keyboard": [
                    [{"text": "✅ I Already Paid — Verify Now", "callback_data": f"claim_{data}"}],
                    [{"text": "⬅️ Back", "callback_data": "start_free"}],
                ]
            }
            send_msg(token, chat_id, build_payment_text(data, uid), reply_markup=kb)
        elif data.startswith("claim_"):
            plan_name = data.replace("claim_", "")
            record_payment_claim(uid, plan_name)
            send_msg(token, chat_id, f"Got it! Verification request (ID: {uid}) is in — you'll get unlocked right here once confirmed.")
            if admin_id:
                send_msg(
                    token,
                    int(admin_id),
                    f"💰 Payment claim!\nUser: {from_u.get('first_name','')} (@{from_u.get('username','')})\n"
                    f"ID: {uid} | Plan: {plan_name}\nUnlock 3d: /grant {uid} 3\nUnlock 30d: /grant {uid} 30",
                )
        return

    msg = upd.get("message")
    if not msg or not msg.get("text"):
        return
    chat_id = msg["chat"]["id"]
    from_u = msg["from"]
    uid = from_u["id"]
    text = msg["text"].strip()
    upsert_user(uid, from_u.get("username", ""), from_u.get("first_name", ""))
    user = get_user(uid)

    if admin_id and str(uid) == admin_id:
        if text.startswith("/grant "):
            parts = text.split()
            if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
                target_uid, days = int(parts[1]), int(parts[2])
                until = grant_vip(target_uid, days)
                send_msg(token, chat_id, f"✅ Granted {days} days VIP to {target_uid} (until {until}).")
                send_msg(token, target_uid, f"You're all set 🎉 Unlimited text + voice coaching is unlocked for {days} days. Send me anything anytime.")
            else:
                send_msg(token, chat_id, "Usage: /grant <user_id> <days>")
            return
        if text == "/stats":
            tu, vip, tm, pc = get_stats()
            send_msg(token, chat_id, f"📊 Aria Stats\nUsers: {tu} | Active VIP: {vip} | Msgs: {tm} | Pending claims: {pc}")
            return

    if text.startswith("/start"):
        welcome = (
            f"Hey {from_u.get('first_name') or 'there'} 👋 I'm Aria — your 24/7 AI texting & relationship coach.\n\n"
            "Staring at a weird text from your ex or crush? Paste it here. I'll give it to you straight (text or voice note) — no fluffy therapy talk.\n\n"
            f"You've got {FREE_LIMIT} free turns to try me out. (Full transparency: I'm an AI coach, not a licensed therapist.)"
        )
        send_msg(token, chat_id, welcome, reply_markup=main_menu_keyboard(bool(user and user.get("voice_enabled"))))
        return

    if text.startswith("/voice"):
        on = toggle_voice(uid)
        send_msg(token, chat_id, "Voice notes ON 🎙️" if on else "Voice notes OFF 💬")
        return

    if text.startswith("/myid"):
        send_msg(token, chat_id, f"Your Telegram User ID: {uid}")
        return

    if text.startswith("/upgrade") or text.startswith("/pricing"):
        send_msg(token, chat_id, "Pick a plan to unlock unlimited 24/7 text + voice coaching:", reply_markup=paywall_keyboard())
        return

    if CRISIS_PATTERNS.search(text):
        send_msg(token, chat_id, CRISIS_RESPONSE)
        return

    vip_active = is_vip(user)
    if not vip_active and user["free_used"] >= FREE_LIMIT:
        send_msg(
            token,
            chat_id,
            f"That wraps up your {FREE_LIMIT} free turns — want me in your corner 24/7 (text + voice notes)?",
            reply_markup=paywall_keyboard(),
        )
        return

    want_voice = bool(user.get("voice_enabled")) or bool(VOICE_TRIGGER_RE.search(text))

    # Realistic initial pause before typing/recording (feels like a human picking up the phone)
    if ENABLE_HUMAN_DELAY:
        time.sleep(random.uniform(1.0, 2.5))
    try:
        tg_call(token, "sendChatAction", {"chat_id": chat_id, "action": "record_voice" if want_voice else "typing"})
    except Exception:
        pass

    history = get_recent_history(uid, limit=12)
    try:
        reply = call_ai(history, text)
    except Exception as e:
        print(f"[AI_ERR] {e}", flush=True)
        send_msg(token, chat_id, "Give me a sec, brain lagged for a moment — send that again?")
        return

    # Natural typing/recording cadence based on reply length
    human_delay(token, chat_id, "record_voice" if want_voice else "typing", len(reply))

    add_message(uid, "user", text)
    add_message(uid, "assistant", reply)

    footer = ""
    rm = None
    if not vip_active:
        increment_free_used(uid)
        remaining = max(0, FREE_LIMIT - (user["free_used"] + 1))
        if remaining > 0:
            footer = f"\n\n({remaining} free turn left · /voice for voice notes · /upgrade for unlimited)"
        else:
            footer = "\n\n(That was your last free turn — tap below to keep going 24/7)"
            rm = paywall_keyboard()

    if want_voice:
        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tf:
            ogg_path = tf.name
        try:
            ok_v = synthesize_ogg_voice(reply, ogg_path)
            if ok_v:
                tg_send_voice(token, chat_id, ogg_path, caption=(reply[:900] if len(reply) < 350 else "") + footer, reply_markup=rm)
                return
        except Exception as e:
            print(f"[VOICE_ERR] {e}", flush=True)
        finally:
            try:
                os.remove(ogg_path)
            except OSError:
                pass

    send_msg(token, chat_id, reply + footer, reply_markup=rm)


def run_selftest():
    init_db()
    print("[TEST 1/4] Crisis safety filter...")
    assert CRISIS_PATTERNS.search("I want to end my life")
    assert not CRISIS_PATTERNS.search("我今天不想聊了")
    print("  -> PASS")

    print("[TEST 2/4] Natural short human tone test ('我今天不想聊了')...")
    short_reply = call_ai([], "我今天不想聊了")
    print(f"  -> REPLY ({len(short_reply)} chars): {short_reply}")

    print("[TEST 3/4] English ex-text coaching test...")
    en_reply = call_ai([], "My ex texted 'hey stranger' at midnight after 2 months. Should I answer right now?")
    print(f"  -> REPLY:\n{en_reply}\n")

    print("[TEST 4/4] Neural voice OGG/Opus synthesis test (edge-tts + ffmpeg)...")
    test_ogg = os.path.join(BASE_DIR, "test_aria_voice.ogg")
    ok_v = synthesize_ogg_voice(en_reply, test_ogg)
    assert ok_v, "Voice OGG generation failed!"
    sz = os.path.getsize(test_ogg)
    print(f"  -> PASS! Generated {test_ogg} ({sz:,} bytes)")


def run_polling():
    token = (CFG.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token or token.startswith("PASTE_"):
        print("ERROR: Set TELEGRAM_BOT_TOKEN in .env first (get one in 30s from @BotFather on Telegram).")
        sys.exit(1)

    init_db()
    me = tg_call(token, "getMe")
    bot_user = me.get("result", {}).get("username", "unknown")
    print(f"🚀 Aria AI Coach LIVE as @{bot_user} (AI={CFG.get('AI_PROVIDER','ollama')}, Voice=ON, HumanDelay={ENABLE_HUMAN_DELAY})", flush=True)

    offset = 0
    while True:
        try:
            res = tg_call(token, "getUpdates", {"offset": offset, "timeout": 25}, timeout=35)
            for upd in res.get("result", []):
                offset = upd["update_id"] + 1
                handle_update(token, upd)
        except KeyboardInterrupt:
            print("Stopped.", flush=True)
            break
        except Exception as e:
            print(f"[POLL_ERR] {e}", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        run_selftest()
    else:
        run_polling()
