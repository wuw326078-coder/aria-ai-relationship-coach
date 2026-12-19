# Aria — 24/7 AI Relationship & Texting Coach (Telegram Bot + Landing Page)

> **Created by:** Shaowei Wu (WSW) — HAZELHOLLOW REUTERSKIOLD LLC  
> **Built with:** Antigravity AI  
> **Project Type:** Commercial AI Private-Domain Telegram Bot + High-Converting Standalone Landing Page  

---

## What This Project Does / 项目简介

**Aria** is a turnkey, zero-bloat **24/7 AI Relationship & Texting Coach** built for private-domain monetization via TikTok, YouTube Shorts, IG Reels, and Google Search/Ads.

- **Natural Human Texting Style (拟人化短句 + 真实情绪边界):** No stiff robotic templates or 300-word lectures. Matches the user's energy (e.g., if a user says *"I don't feel like talking today"*, Aria gives a brief, grounded 1-sentence human response).
- **Dynamic Human Reply Delays (模拟真人阅读与打字时长):** Uses Telegram `typing` / `record_voice` indicators + length-scaled natural pacing (2.2s–7.0s) instead of instant robotic replies.
- **Native Neural Voice Notes (真实语音条发送):** Automatically synthesizes natural English (`en-US-AvaMultilingualNeural`) or Chinese (`zh-CN-XiaoxiaoNeural`) voice notes via `edge-tts` + `ffmpeg` (Opus `.ogg`) and sends native Telegram voice bubbles (`/voice` toggle or triggered on request).
- **Zero-Cost Local AI or Cloud Scaling (零成本本地模型 / 云端无缝切换):** Works out of the box with local **Ollama (`qwen3:4b`)** at `$0` API cost, or switches cleanly in `.env` to **Gemini API**, **OpenAI**, or **DeepSeek**.
- **Built-in SQLite Memory & Monetization Paywall (长期记忆 + 3 次免费体验 + 付费墙):** Remembers each user's story, gives 3 free turns, then presents Starter (`$19` / 72h) & VIP (`$29/mo`) tiers with PayPal/USDT instructions and 1-command admin unlock (`/grant <user_id> <days>`, `/stats`).
- **Transparent Safety Guardrail (合规安全兜底):** Clearly identifies as an AI communication coach (not a licensed therapist) and automatically provides free 24/7 crisis hotlines (`988` / `findahelpline.com`) without paywalls if crisis keywords appear.
- **Standalone Mobile-First Landing Page (`landing/index.html`):** Ready for 1-click free deployment on Cloudflare Pages / Vercel for Google Search & Ads funneling directly into Telegram & WhatsApp.

---

## Project Structure

```text
aria-ai-relationship-coach/
├── bot.py                # Main Telegram AI Coach Bot (text + neural voice + paywall + SQLite)
├── start_bot.sh          # One-command launcher
├── .env.example          # Clean configuration template (copy to .env)
├── landing/
│   └── index.html        # Standalone high-converting landing page for Google Ads / Bio link
└── README.md             # Project documentation & attribution
```

---

## Quick Start (3 Steps)

1. **Install prerequisites (macOS / Linux):**
   - Python 3.9+
   - `ffmpeg` (for Telegram `.ogg` Opus voice notes)
   - `pip install edge-tts` (optional, for neural voice replies)
   - Local [Ollama](https://ollama.com) (`ollama pull qwen3:4b`) OR a Gemini/OpenAI/DeepSeek API key.

2. **Configure `.env`:**
   ```bash
   cp .env.example .env
   # Paste your @BotFather TELEGRAM_BOT_TOKEN and payment/support links into .env
   ```

3. **Run self-test & launch:**
   ```bash
   python3 bot.py --selftest
   ./start_bot.sh
   ```

---

## Admin Commands (Inside Telegram)
- `/myid` — Print your numeric Telegram User ID (set as `ADMIN_TELEGRAM_ID` in `.env`)
- `/stats` — View total users, active VIP subscribers, message count, and pending payment claims
- `/grant <user_id> <days>` — Unlock VIP access for a paid user and automatically notify them
- `/voice` — Toggle neural voice note replies on/off

---

## License
MIT License — free to use, fork, and customize with attribution to **Shaowei Wu (WSW)**.
