import asyncio
import os
import time
from pathlib import Path

from telegram import Bot, Message
from telegram.error import TelegramError
from telegram.request import HTTPXRequest

from .handlers import format_topics, format_script, format_asset_request, save_upload

UPLOADS_DIR = Path(__file__).parent.parent / "uploads"
POLL_TIMEOUT = 30   # long-poll seconds per request
GATE_TIMEOUT = 7200  # 2 hours max wait per gate


def _bot() -> Bot:
    # get_updates_request needs read_timeout > POLL_TIMEOUT (PTB v21+ uses a separate pool)
    get_updates_req = HTTPXRequest(read_timeout=POLL_TIMEOUT + 10, connect_timeout=10)
    # Default request used by send_message/send_video. PTB's 5s connect timeout is too
    # tight on networks where httpx stalls on an IPv6 address before falling back to IPv4
    # (curl connects in <0.3s but the bot times out). Give the connect phase room.
    default_req = HTTPXRequest(connect_timeout=20, read_timeout=30)
    return Bot(
        token=os.environ["TELEGRAM_BOT_TOKEN"],
        request=default_req,
        get_updates_request=get_updates_req,
    )


def _chat_id() -> int:
    return int(os.environ["TELEGRAM_CHAT_ID"])


async def drain_old_updates() -> int | None:
    """
    Consume all pending Telegram updates and return the next offset.
    Call once at startup so stale messages from previous runs are ignored.
    """
    bot = _bot()
    updates = await bot.get_updates(timeout=0, allowed_updates=["message"])
    if updates:
        next_offset = updates[-1].update_id + 1
        # Confirm consumption by calling with the offset
        await bot.get_updates(offset=next_offset, timeout=0, allowed_updates=["message"])
        print(f"Drained {len(updates)} stale Telegram update(s). Starting fresh from offset {next_offset}.")
        return next_offset
    return None


TG_MAX = 4096

async def _send(text: str):
    bot = _bot()
    cid = _chat_id()
    for i in range(0, len(text), TG_MAX):
        chunk = text[i:i + TG_MAX]
        # Mirror _poll_once: a single transient ConnectTimeout must not crash the
        # whole pipeline. Retry the send with backoff before giving up.
        max_attempts = 10
        for attempt in range(max_attempts):
            try:
                await bot.send_message(chat_id=cid, text=chunk)
                break
            except (TelegramError, Exception) as e:
                if attempt < max_attempts - 1:
                    backoff = min(60, 2 ** min(attempt, 6))
                    print(f"[send] Transient error (attempt {attempt+1}/{max_attempts}): {e} — retrying in {backoff}s...")
                    await asyncio.sleep(backoff)
                else:
                    raise


async def _poll_once(offset: int | None) -> tuple[list, int | None]:
    """Fetch one batch of updates. Returns (updates, next_offset). Retries with backoff on transient errors."""
    max_attempts = 20
    for attempt in range(max_attempts):
        try:
            bot = _bot()
            updates = await bot.get_updates(
                offset=offset,
                timeout=POLL_TIMEOUT,
                allowed_updates=["message"],
            )
            next_offset = offset
            if updates:
                next_offset = updates[-1].update_id + 1
            return updates, next_offset
        except (TelegramError, Exception) as e:
            if attempt < max_attempts - 1:
                backoff = min(60, 2 ** min(attempt, 6))
                print(f"[poll] Transient error (attempt {attempt+1}/{max_attempts}): {e} — retrying in {backoff}s...")
                await asyncio.sleep(backoff)
            else:
                raise


async def _wait_for_reply(prompt_fn=None, check_fn=None, offset: int | None = None):
    """
    Send an optional prompt, then long-poll until check_fn(message) returns
    a non-None value. Returns (result, next_offset).
    check_fn receives a telegram.Message and returns a value or None.
    """
    cid = _chat_id()
    if prompt_fn:
        await prompt_fn()

    deadline = time.time() + GATE_TIMEOUT
    while time.time() < deadline:
        updates, offset = await _poll_once(offset)
        for update in updates:
            msg: Message = update.message
            if not msg or msg.chat.id != cid:
                continue
            result = check_fn(msg)
            if result is not None:
                return result, offset
    raise TimeoutError("No reply received within 2 hours")


# ── Gate 1 — Topic Approval ────────────────────────────────────────────────

async def gate1_topic_approval(topics: list, offset: int | None = None) -> tuple[dict, int | None]:
    """Send topic list, wait for number or free-text reply. Returns (confirmed_topic, next_offset)."""

    def check(msg: Message):
        text = (msg.text or "").strip()
        if not text or text.startswith("/"):  # ignore bot commands like /start
            return None
        if text.isdigit():
            idx = int(text) - 1
            if 0 <= idx < len(topics):
                return topics[idx]
        # Free-text custom topic
        return {"title": text, "angle": "Doctor-suggested", "format": "custom", "why_now": "Doctor's choice"}

    confirmed, offset = await _wait_for_reply(
        prompt_fn=lambda: _send(format_topics(topics)),
        check_fn=check,
        offset=offset,
    )
    await _send(f"Got it! Generating script for: {confirmed['title']}\nWill send it to you shortly.")
    return confirmed, offset


# ── Gate 2 — Script Approval ───────────────────────────────────────────────

async def gate2_script_approval(script: dict, revise_fn, offset: int | None = None) -> tuple[dict, int | None]:
    """Send script, loop on edits until APPROVED. Returns (approved_script, next_offset)."""
    current = script

    while True:
        def check(msg: Message):
            return msg.text.strip() if msg.text else None

        reply, offset = await _wait_for_reply(
            prompt_fn=lambda s=current: _send(format_script(s)),
            check_fn=check,
            offset=offset,
        )

        if reply.upper() == "APPROVED":
            return current, offset

        await _send("Revising script, please wait...")
        try:
            current = revise_fn(current, reply)
        except Exception as e:
            await _send(f"Sorry, revision failed: {e}\nPlease try again or reply APPROVED to keep the current script.")
            continue


# ── Gate 3 — Personal Asset Collection ────────────────────────────────────

async def gate3_asset_collection(broll_scenes: list, offset: int | None = None) -> tuple[dict, int | None]:
    """Collect personal uploads or SKIP. Returns (uploads, next_offset)."""
    uploads: dict = {}
    scene_counter = [0]
    cid = _chat_id()

    await _send(format_asset_request(broll_scenes))

    deadline = time.time() + GATE_TIMEOUT
    while time.time() < deadline:
        updates, offset = await _poll_once(offset)
        for update in updates:
            msg: Message = update.message
            if not msg or msg.chat.id != cid:
                continue

            if msg.text and msg.text.strip().upper() == "SKIP":
                return uploads, offset

            file_obj = (
                msg.photo[-1] if msg.photo
                else msg.document if msg.document
                else msg.video if msg.video
                else None
            )
            if file_obj:
                tg_file = await file_obj.get_file()
                file_bytes = await tg_file.download_as_bytearray()
                ext = Path(tg_file.file_path).suffix if tg_file.file_path else ".jpg"
                idx = scene_counter[0]
                if idx < len(broll_scenes):
                    scene_num = broll_scenes[idx]["scene_number"]
                    dest = save_upload(bytes(file_bytes), scene_num, ext, UPLOADS_DIR)
                    uploads[scene_num] = str(dest)
                    scene_counter[0] += 1
                    await _send(f"Got it! Saved for Scene {scene_num}. Send more or type SKIP to continue.")
                    if scene_counter[0] >= len(broll_scenes):
                        return uploads, offset

    return uploads, offset


# ── Final Delivery ─────────────────────────────────────────────────────────

async def deliver_final_reel(mp4_path: str, title: str, duration: int):
    creator_name = os.environ.get("CREATOR_NAME", "there")
    caption = (
        f"Your reel is ready, {creator_name}!\n"
        f"Topic: {title}\n"
        f"Duration: {duration}s\n"
        f"Saved to: {mp4_path}"
    )
    bot = _bot()
    with open(mp4_path, "rb") as f:
        await bot.send_video(
            chat_id=_chat_id(),
            video=f,
            caption=caption,
            write_timeout=300,   # 5 min for large file upload
            read_timeout=300,
            connect_timeout=30,
        )


# ── Utility ────────────────────────────────────────────────────────────────

async def notify(text: str):
    try:
        await _send(text)
    except TelegramError as e:
        print(f"[notify] Telegram error: {e} — message: {text}")
