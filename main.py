import asyncio
import sys

from utils.helpers import (
    load_env,
    ensure_dirs,
    timestamp_prefix,
    today,
    read_memory,
    update_memory_topic,
    update_memory_completed,
    count_approved_topics,
    rewrite_observed_patterns,
    save_json,
)
from agents.topic_discovery import generate_topics
from agents.scriptwriter import write_script, revise_script
from agents.asset_fetcher import fetch_pexels_assets
from agents.heygen_producer import generate_avatar_video
from agents.hyperframes_composer import composite_reel
from tg.bot import (
    drain_old_updates,
    gate1_topic_approval,
    gate2_script_approval,
    gate3_asset_collection,
    notify,
)
from utils.email_delivery import send_reel_email
async def main():
    load_env()
    ensure_dirs()

    ts = timestamp_prefix()
    out_prefix = f"outputs/{ts}"

    # Step 1: Topic Discovery
    print("Step 1: Discovering topics...")
    memory = read_memory()
    try:
        topics = generate_topics(memory)
    except Exception as e:
        await notify(f"Topic discovery failed: {e}\nAgent stopped.")
        print(f"Topic discovery error: {e}", file=sys.stderr)
        return

    save_json(f"{out_prefix}_topics.json", topics)
    print(f"Generated {len(topics)} topics.")

    # Drain stale Telegram messages from previous runs
    print("Draining stale Telegram messages...")
    tg_offset = await drain_old_updates()

    # Step 2: Gate 1 — Topic Approval
    print("Step 2: Sending topics for approval...")
    confirmed, tg_offset = await gate1_topic_approval(topics, offset=tg_offset)
    update_memory_topic(today(), confirmed["title"], "Agent", "Approved")
    save_json(f"{out_prefix}_selected_topic.json", confirmed)
    print(f"Confirmed topic: {confirmed['title']}")

    # Auto-rewrite observed patterns every 7 approvals
    if count_approved_topics() % 7 == 0:
        print("Rewriting observed patterns in memory...")
        rewrite_observed_patterns()

    # Step 3: Script Writing
    print("Step 3: Writing script...")
    try:
        script = write_script(confirmed)
    except Exception as e:
        await notify(f"Script writing failed: {e}\nAgent stopped.")
        print(f"Script error: {e}", file=sys.stderr)
        return

    # Step 4: Gate 2 — Script Approval (loops on edits)
    print("Step 4: Sending script for approval...")
    approved_script, tg_offset = await gate2_script_approval(script, revise_script, offset=tg_offset)
    save_json(f"{out_prefix}_script.json", approved_script)
    print("Script approved.")

    # Step 5a: Gate 3 — Personal Asset Collection
    broll_scenes = approved_script.get("broll_scenes", [])
    print(f"Step 5a: Collecting personal assets for {len(broll_scenes)} B-roll scenes...")
    personal_uploads, tg_offset = await gate3_asset_collection(broll_scenes, offset=tg_offset)
    print(f"Received {len(personal_uploads)} personal uploads.")

    # Step 5b: Pexels Fetch for remaining scenes
    print("Step 5b: Fetching remaining B-roll from Pexels...")
    assets_dir = f"{out_prefix}_assets"
    try:
        assets = fetch_pexels_assets(broll_scenes, assets_dir, personal_uploads)
    except Exception as e:
        await notify(f"Pexels fetch failed: {e}\nUsing only personal uploads.")
        assets = personal_uploads

    # Step 6: HeyGen Avatar Video
    print("Step 6: Generating avatar video via HeyGen...")
    try:
        avatar_mp4 = generate_avatar_video(approved_script, out_prefix)
    except Exception as e:
        save_json(f"{out_prefix}_script.json", approved_script)
        await notify(
            f"HeyGen video generation failed: {e}\n"
            f"Script saved to outputs/{ts}_script.json\n"
            "Please generate manually and re-run from Step 7."
        )
        print(f"HeyGen error: {e}", file=sys.stderr)
        return

    # Step 7: HyperFrames Compositing
    print("Step 7: Compositing final reel via HyperFrames...")
    try:
        final_reel = composite_reel(approved_script, avatar_mp4, assets, out_prefix)
    except Exception as e:
        await notify(
            f"HyperFrames compositing failed: {e}\n"
            f"Raw avatar video saved to: {avatar_mp4}"
        )
        print(f"HyperFrames error: {e}", file=sys.stderr)
        return

    # Step 8: Email the final reel
    print("Step 8: Emailing final reel...")
    try:
        send_reel_email(
            final_reel,
            confirmed["title"],
            approved_script["total_duration_seconds"],
        )
    except Exception as e:
        await notify(f"Email delivery failed: {e}\nReel saved at: {final_reel}")
        print(f"Email error (reel still saved): {e}")

    # Step 9: Update memory
    update_memory_completed(confirmed["title"])
    print(f"Done! Reel saved to: {final_reel}")


if __name__ == "__main__":
    asyncio.run(main())
