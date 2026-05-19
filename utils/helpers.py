import os
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

REQUIRED_ENV_KEYS = [
    "HEYGEN_API_KEY",
    "HEYGEN_AVATAR_ID",
    "HEYGEN_AVATAR_LOOK_ID",
    "ELEVENLABS_VOICE_ID",
    "PEXELS_API_KEY",
    "TELEGRAM_BOT_TOKEN",
    # CREATOR_NAME, CREATOR_NICHE, CREATOR_LANGUAGE are optional — defaults used if missing
]

BASE_DIR = Path(__file__).parent.parent
ENV_PATH = BASE_DIR / ".env"
MEMORY_PATH = BASE_DIR / "memory.md"
OUTPUTS_DIR = BASE_DIR / "outputs"
UPLOADS_DIR = BASE_DIR / "uploads"


def load_env():
    load_dotenv(ENV_PATH, override=True)
    missing = [k for k in REQUIRED_ENV_KEYS if not os.getenv(k)]
    if missing:
        raise EnvironmentError(f"Missing required env vars: {', '.join(missing)}")


def save_chat_id(chat_id: int):
    """Persist TELEGRAM_CHAT_ID into .env so future runs reuse it."""
    text = ENV_PATH.read_text(encoding="utf-8")
    if "TELEGRAM_CHAT_ID=" in text:
        lines = []
        for line in text.splitlines():
            if line.startswith("TELEGRAM_CHAT_ID="):
                lines.append(f"TELEGRAM_CHAT_ID={chat_id}")
            else:
                lines.append(line)
        ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        with open(ENV_PATH, "a", encoding="utf-8") as f:
            f.write(f"\nTELEGRAM_CHAT_ID={chat_id}\n")
    os.environ["TELEGRAM_CHAT_ID"] = str(chat_id)
    print(f"TELEGRAM_CHAT_ID saved: {chat_id}")


def ensure_dirs():
    OUTPUTS_DIR.mkdir(exist_ok=True)
    UPLOADS_DIR.mkdir(exist_ok=True)


def timestamp_prefix() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def today() -> str:
    return datetime.now().strftime("%d/%m/%Y")


def read_memory() -> str:
    if not MEMORY_PATH.exists():
        return ""
    return MEMORY_PATH.read_text(encoding="utf-8")


def _replace_section(content: str, section_header: str, new_body: str) -> str:
    pattern = rf"(## {re.escape(section_header)}\n)(.*?)(?=\n## |\Z)"
    replacement = rf"\g<1>{new_body}\n"
    return re.sub(pattern, replacement, content, flags=re.DOTALL)


def update_memory_topic(date: str, topic: str, suggested_by: str, outcome: str):
    content = read_memory()
    row = f"| {date} | {topic} | {suggested_by} | {outcome} |"
    header_marker = "| Date | Topic | Suggested By | Outcome |"
    separator = "|------|-------|--------------|---------|"
    if header_marker in content:
        insert_after = separator + "\n"
        content = content.replace(insert_after, insert_after + row + "\n", 1)
    MEMORY_PATH.write_text(content, encoding="utf-8")


def update_memory_completed(topic: str):
    content = read_memory()
    marker = "(none yet)"
    if marker in content:
        content = content.replace(marker, f"- {topic}", 1)
    else:
        section = "## Completed Reels (Do Not Repeat)\n"
        idx = content.find(section)
        if idx != -1:
            insert_at = idx + len(section)
            content = content[:insert_at] + f"- {topic}\n" + content[insert_at:]
    MEMORY_PATH.write_text(content, encoding="utf-8")


def claude_ask(prompt: str) -> str:
    """Call the claude CLI, piping the prompt via stdin as raw UTF-8 bytes."""
    import sys
    prompt_bytes = prompt.encode("utf-8")
    if sys.platform == "win32":
        # Use cmd /c so .cmd files execute without shell=True string quoting
        cmd = ["cmd", "/c", "claude", "--print"]
    else:
        cmd = ["claude", "--print"]
    result = subprocess.run(
        cmd,
        input=prompt_bytes,
        capture_output=True,
        check=True,
    )
    output = result.stdout.decode("utf-8").strip()
    if not output:
        stderr = result.stderr.decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"claude CLI returned empty output. stderr: {stderr}")
    return output


def rewrite_observed_patterns():
    memory = read_memory()
    prompt = (
        "Analyse this topic history and rewrite the Observed Patterns section. "
        "Return ONLY the bullet points (no heading), one per line starting with '- '.\n\n"
        f"{memory}"
    )
    patterns_text = claude_ask(prompt)
    updated = _replace_section(memory, "Observed Patterns", patterns_text)
    MEMORY_PATH.write_text(updated, encoding="utf-8")


def count_approved_topics() -> int:
    memory = read_memory()
    return memory.count("| Approved |")


def save_json(path: str, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)
