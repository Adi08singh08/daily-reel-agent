# Daily Reel Agent

Automate one short-form video per day using your HeyGen avatar, Claude AI scripting,
HyperFrames compositing, and a Telegram approval loop.

Built for creators, educators, and professionals who want a hands-off
daily content pipeline with human-in-the-loop approval at every key step.

---

## What It Does

The agent runs a fully automated 9-step pipeline once per day:

1. **Topic Discovery** — scrapes health/niche news sources and uses Claude AI to suggest 5 relevant topics tailored to your content history and audience
2. **Telegram Gate 1 — Topic Approval** — sends suggestions to your Telegram; you reply with a number or type your own idea
3. **Script Writing** — Claude writes a full visual essay-style reel script (60-90 seconds, scene-by-scene with voiceover, layout, and asset specs)
4. **Telegram Gate 2 — Script Approval** — sends the formatted script; you reply `APPROVED` or give edit instructions (loops until approved)
5. **Telegram Gate 3 — Personal Asset Collection** — asks if you have personal photos/clips to use; you send files or type `SKIP`
6. **B-roll Fetch** — automatically fetches remaining visuals from Pexels using per-scene search queries from the script
7. **HeyGen Avatar Video** — generates your talking-head avatar video via the HeyGen CLI
8. **HyperFrames Compositing** — composites avatar + B-roll + stat cards + captions into a final 9:16 portrait MP4 using HTML/CSS/GSAP
9. **Delivery** — sends the finished reel to you via Telegram and optionally by email

**Demo output:** 9:16 portrait MP4 ready for Instagram Reels and YouTube Shorts

---

## Tech Stack

| Component | Purpose |
|-----------|---------|
| [Claude API](https://anthropic.com) | Topic generation + script writing |
| [HeyGen](https://heygen.com) | Avatar video generation |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | HTML/CSS/GSAP compositing to final MP4 |
| [Telegram Bot](https://core.telegram.org/bots) | Approval gates + final delivery |
| [Pexels API](https://pexels.com/api) | B-roll image sourcing |
| Python 3.11+ | Runtime |

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/YOUR_USERNAME/daily-reel-agent
cd daily-reel-agent
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Open .env and fill in your API keys and creator identity
```

### 3. Set up your Telegram bot

1. Open Telegram and message [@BotFather](https://t.me/BotFather)
2. Send `/newbot` and follow the prompts to get your `TELEGRAM_BOT_TOKEN`
3. Start a chat with your new bot, then run:
   ```bash
   python -c "import asyncio; from utils.helpers import load_env; load_env(); \
   import os; from telegram import Bot; \
   updates = asyncio.run(Bot(os.environ['TELEGRAM_BOT_TOKEN']).get_updates()); \
   print(updates[-1].message.chat.id if updates else 'Send the bot a message first')"
   ```
4. Paste the printed chat ID into `TELEGRAM_CHAT_ID` in your `.env`

### 4. Set up HeyGen

Follow the HeyGen CLI setup guide:
```
https://raw.githubusercontent.com/heygen-com/skills/master/INSTALL_FOR_AGENTS.md
```

Verify authentication:
```bash
heygen auth status
```

### 5. Set up HyperFrames

```bash
npx skills add heygen-com/hyperframes
```

### 6. Run

```bash
python main.py
```

The agent will pause at each Telegram gate and wait for your reply before proceeding.

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `CREATOR_NAME` | Yes | Your name (shown in name badge + messages) |
| `CREATOR_NICHE` | Yes | Your content niche (e.g. "Nutrition Science") |
| `CREATOR_LANGUAGE` | Yes | Script language (e.g. "English") |
| `CREATOR_HANDLE` | No | Your social handle for the follow card |
| `CREATOR_FOLLOWERS` | No | Follower count shown on follow card |
| `ANTHROPIC_API_KEY` | Yes | Claude API key |
| `HEYGEN_API_KEY` | Yes | HeyGen API key |
| `HEYGEN_AVATAR_ID` | Yes | Your HeyGen avatar ID |
| `HEYGEN_AVATAR_LOOK_ID` | Yes | Your HeyGen avatar look ID |
| `ELEVENLABS_VOICE_ID` | Yes | ElevenLabs voice ID (used by HeyGen) |
| `PEXELS_API_KEY` | Yes | Pexels API key |
| `TELEGRAM_BOT_TOKEN` | Yes | Telegram bot token from BotFather |
| `TELEGRAM_CHAT_ID` | Yes | Your personal Telegram chat ID |
| `EMAIL_FROM` | No | Sender email for reel delivery |
| `EMAIL_PASSWORD` | No | SMTP password / app password |
| `EMAIL_TO` | No | Recipient email (defaults to EMAIL_FROM) |
| `SMTP_HOST` | No | SMTP host (default: smtp.office365.com) |
| `SMTP_PORT` | No | SMTP port (default: 587) |
| `HEYGEN_EXE_PATH` | No | Absolute path to heygen.exe (Windows only if not on PATH) |

---

## Pipeline Steps

1. Read `memory.md` for topic history and preferences
2. Scrape news sources for fresh headlines
3. Claude generates 5 topic suggestions
4. Telegram Gate 1: you select a topic
5. Claude writes a full scene-by-scene reel script
6. Telegram Gate 2: you approve or request edits
7. Telegram Gate 3: you upload personal assets or skip
8. Pexels fetches remaining B-roll images
9. HeyGen generates your avatar talking-head video
10. HyperFrames composites the final 9:16 MP4
11. Telegram delivers the finished reel
12. `memory.md` is updated with the completed topic

---

## Output Files

Every run saves timestamped files to `outputs/`:

```
outputs/
├── {timestamp}_topics.json           # 5 suggested topics
├── {timestamp}_selected_topic.json   # confirmed topic + metadata
├── {timestamp}_script.json           # full approved scene script
├── {timestamp}_assets/               # fetched + uploaded images
│   ├── scene_2.jpg
│   ├── scene_4.jpg
│   └── scene_6.mp4
├── {timestamp}/
│   ├── avatar_raw.mp4                # raw HeyGen avatar video
│   ├── hf_project/                   # HyperFrames project files
│   └── final_reel.mp4                # final composited reel
```

---

## Re-running from a Saved Script

If HeyGen or HyperFrames fails mid-run, use `run_from_heygen.py` to resume from an approved script without re-running the Telegram gates:

```bash
python run_from_heygen.py outputs/20260511_135732_script.json
```

This skips Gates 1-3, re-fetches any missing Pexels assets, and re-runs HeyGen + HyperFrames. If `avatar_raw.mp4` already exists in the output directory, HeyGen is also skipped to save credits.

---

## Memory System

`memory.md` is the agent's persistent state. It tracks:

- **Content Preferences** — what formats and topics perform well
- **Observed Patterns** — auto-updated by Claude every 7 approved topics
- **Topic History** — every topic suggested and its outcome
- **Completed Reels** — topics already made into reels (never repeated)

The file is human-readable and editable. You can manually add topics to "Completed Reels" or adjust preferences at any time.

---

## Scheduling (Daily at 9 AM)

**Linux/macOS — cron:**
```bash
crontab -e
# Add:
0 9 * * * cd /path/to/daily-reel-agent && python main.py
```

**Windows — Task Scheduler:**
```
Action: python C:\path\to\daily-reel-agent\main.py
Trigger: Daily at 09:00
```

**Claude scheduled tasks** — you can also use the Claude Code scheduling feature to run this agent on a schedule from within Claude Code.

---

## Customising the Agent

- **Creator identity** — set `CREATOR_NAME`, `CREATOR_NICHE`, `CREATOR_LANGUAGE` in `.env`
- **Topic sources** — edit the `SOURCES` list in `agents/topic_discovery.py` to point at relevant news/research sites for your niche
- **Scene emphasis overlays** — populate the `EMPHASIS_SCENES` dict in `agents/hyperframes_composer.py` with `{scene_number: "text"}` to add large animated text on specific scenes
- **Custom scene cards** — add entries to `_SCENE_CARDS` in `agents/hyperframes_composer.py` to render custom infographic layouts for specific scene numbers
- **Topic memory** — edit `memory.md` directly to seed preferences or pre-populate completed topics

---

## HeyGen Setup Reference

```
https://raw.githubusercontent.com/heygen-com/skills/master/INSTALL_FOR_AGENTS.md
```

Key points:
- The CLI must be installed and authenticated (`heygen auth status` to verify)
- Never call `api.heygen.com` directly — always route through the `heygen` CLI
- Your avatar ID and look ID are found in the HeyGen dashboard under Avatars

---

## HyperFrames Setup Reference

**Repo:** https://github.com/heygen-com/hyperframes

```bash
npx skills add heygen-com/hyperframes
```

HyperFrames takes the raw HeyGen avatar video, all B-roll images, and a generated HTML/CSS/GSAP composition plan, and renders the final 9:16 portrait MP4.

---

## License

MIT
