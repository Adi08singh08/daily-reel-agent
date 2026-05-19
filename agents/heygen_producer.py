import json
import os
import subprocess
import sys
from pathlib import Path


import shutil

# Path to heygen executable — resolved from PATH by default.
# Override by setting HEYGEN_EXE_PATH in .env if needed (e.g. on Windows with a custom install location).
_heygen_exe_override = os.environ.get("HEYGEN_EXE_PATH", "")
HEYGEN_EXE = _heygen_exe_override if _heygen_exe_override else shutil.which("heygen") or "heygen"


def _heygen_env() -> dict:
    """Return env dict with HEYGEN_API_KEY set for the CLI."""
    env = os.environ.copy()
    env["HEYGEN_API_KEY"] = os.environ["HEYGEN_API_KEY"]
    return env


def _heygen_cmd(args: list) -> list:
    """Build full heygen command using absolute exe path."""
    return [HEYGEN_EXE] + args


def _run(args: list) -> subprocess.CompletedProcess:
    cmd = _heygen_cmd(args)
    result = subprocess.run(
        cmd, capture_output=True, encoding="utf-8", errors="replace", env=_heygen_env()
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command heygen {args[0]} failed (exit {result.returncode}).\n"
            f"stdout: {result.stdout[:500]}\n"
            f"stderr: {result.stderr[:500]}"
        )
    return result


def _build_voiceover(script: dict) -> str:
    return " ".join(s["voiceover"] for s in script["scenes"] if s.get("voiceover"))


def generate_avatar_video(script: dict, output_dir: str) -> str:
    """
    Generate avatar video via HeyGen CLI using video create command.
    All HeyGen calls route through the `heygen` CLI — never api.heygen.com directly.
    Returns path to downloaded avatar_raw.mp4.
    """
    # Photo avatar look ID is passed as avatar_id per HeyGen schema
    avatar_id = os.environ["HEYGEN_AVATAR_LOOK_ID"]
    voice_id = os.environ["ELEVENLABS_VOICE_ID"]
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "avatar_raw.mp4"

    full_script = _build_voiceover(script)
    title = script.get("title", "Daily Reel")

    payload = {
        "type": "avatar",
        "avatar_id": avatar_id,
        "script": full_script,
        "voice_id": voice_id,
        "aspect_ratio": "9:16",
    }

    print("Submitting video creation request to HeyGen...")
    result = _run([
        "video", "create",
        "-d", json.dumps(payload),
        "--wait",
    ])

    # Parse response to get video ID
    response = json.loads(result.stdout)
    video_id = (
        response.get("video_id")
        or response.get("id")
        or (response.get("data") or {}).get("video_id")
        or (response.get("data") or {}).get("id")
    )

    if not video_id:
        raise RuntimeError(f"Could not find video_id in HeyGen response: {result.stdout[:500]}")

    print(f"Video ready: {video_id}. Downloading...")
    _run([
        "video", "download",
        video_id,
        "--output-path", str(dest),
        "--force",
    ])

    if not dest.exists():
        raise FileNotFoundError(f"avatar_raw.mp4 not found at {dest} after download")

    print(f"Avatar video saved: {dest}")
    return str(dest)
