"""
One-shot runner: skip Gates 1-3, load an already-approved script,
re-fetch missing Pexels assets, run HeyGen + HyperFrames + email delivery.

Usage:
    python run_from_heygen.py <script_json> [assets_dir] [out_dir]

Arguments:
    script_json  Path to the approved *_script.json file (required)
    assets_dir   Directory containing already-downloaded assets (optional,
                 defaults to <script_json stem>_assets next to the script)
    out_dir      Output directory for avatar + final reel (optional,
                 defaults to <script_json stem> next to the script)

Examples:
    python run_from_heygen.py outputs/20260511_135732_script.json
    python run_from_heygen.py outputs/20260511_135732_script.json \\
        outputs/20260511_135732_assets outputs/20260511_135732
"""
import asyncio
import json
import sys
from pathlib import Path

# Force UTF-8 stdout/stderr on Windows so special characters in subprocess
# output do not crash the pipeline with UnicodeEncodeError.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from utils.helpers import load_env
from agents.asset_fetcher import fetch_pexels_assets
from agents.heygen_producer import generate_avatar_video
from agents.hyperframes_composer import composite_reel
from tg.bot import notify
from utils.email_delivery import send_reel_email


def _resolve_paths(argv: list[str]) -> tuple[str, str, str]:
    if len(argv) < 2:
        print(__doc__)
        sys.exit(1)

    script_path = Path(argv[1])
    if not script_path.exists():
        print(f"Script not found: {script_path}", file=sys.stderr)
        sys.exit(1)

    # Derive default assets_dir and out_dir from the script filename
    stem = script_path.stem  # e.g. "20260511_135732_script"
    base = stem.replace("_script", "")  # e.g. "20260511_135732"
    parent = script_path.parent

    assets_dir = argv[2] if len(argv) > 2 else str(parent / f"{base}_assets")
    out_dir    = argv[3] if len(argv) > 3 else str(parent / base)

    return str(script_path), assets_dir, out_dir


async def main():
    load_env()

    script_path_str, assets_dir, out_dir = _resolve_paths(sys.argv)
    script_path = Path(script_path_str)

    with open(script_path, encoding="utf-8") as f:
        script = json.load(f)

    print(f"Loaded script: {script['title']}")
    broll_scenes = script.get("broll_scenes", [])

    # Build personal_uploads from whatever was already downloaded
    assets_path = Path(assets_dir)
    personal_uploads: dict = {}
    if assets_path.exists():
        for p in assets_path.iterdir():
            if p.stem.startswith("scene_"):
                try:
                    scene_num = int(p.stem.split("_")[1])
                    personal_uploads[scene_num] = str(p)
                    print(f"  Using existing asset: {p.name} for scene {scene_num}")
                except ValueError:
                    pass

    # Re-fetch any missing Pexels B-roll
    print(f"Fetching Pexels assets for {len(broll_scenes)} B-roll scenes...")
    try:
        assets = fetch_pexels_assets(broll_scenes, assets_dir, personal_uploads)
    except Exception as e:
        await notify(f"Pexels fetch failed: {e}\nUsing only existing assets.")
        assets = personal_uploads

    # Step 6: HeyGen avatar video
    # If avatar_raw.mp4 already exists, skip re-generation to save credits
    avatar_dest = Path(out_dir) / "avatar_raw.mp4"
    if avatar_dest.exists():
        print(f"Using existing avatar video: {avatar_dest}")
        avatar_mp4 = str(avatar_dest)
    else:
        print("Generating avatar video via HeyGen...")
        try:
            avatar_mp4 = generate_avatar_video(script, out_dir)
        except Exception as e:
            await notify(
                f"HeyGen failed: {e}\n"
                f"Script: {script_path_str}"
            )
            print(f"HeyGen error: {e}", file=sys.stderr)
            return

    # Step 7: HyperFrames compositing
    print("Compositing final reel via HyperFrames...")
    try:
        final_reel = composite_reel(script, avatar_mp4, assets, out_dir)
    except Exception as e:
        await notify(f"HyperFrames failed: {e}\nRaw avatar: {avatar_mp4}")
        print(f"HyperFrames error: {e}", file=sys.stderr)
        return

    size_mb = Path(final_reel).stat().st_size / 1024 / 1024
    print(f"Reel ready ({size_mb:.1f} MB): {Path(final_reel).resolve()}")

    try:
        send_reel_email(final_reel, script["title"], script.get("total_duration_seconds", 0))
    except Exception as e:
        print(f"Email delivery failed (reel still saved): {e}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
