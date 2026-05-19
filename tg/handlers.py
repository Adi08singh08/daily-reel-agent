import os
from pathlib import Path


def format_topics(topics: list) -> str:
    creator_name = os.getenv("CREATOR_NAME", "there")
    lines = [f"Good morning {creator_name}! Here are today's reel topic suggestions:\n"]
    for i, t in enumerate(topics, 1):
        lines.append(f"{i}. {t['title']}")
    lines.append("\nReply with the number to select a topic.")
    lines.append("Or type your own topic idea directly.")
    return "\n".join(lines)


def format_script(script: dict) -> str:
    sep = "-" * 38
    lines = [
        f"SCRIPT READY -- {script['title']}",
        f"Total Duration: ~{script['total_duration_seconds']}s | Language: {script.get('language', 'English')}",
        sep,
        "",
    ]
    for scene in script["scenes"]:
        stype = scene["type"]
        dur = scene["duration_seconds"]
        vo = scene.get("voiceover", "")
        lines.append(f"Scene {scene['scene_number']} | {stype} | {dur}s")
        lines.append(f"VO: {vo}")

        if "avatar_direction" in scene:
            lines.append(f"Direction: {scene['avatar_direction']}")
        if "asset_spec" in scene:
            spec = scene["asset_spec"]
            if "stat_text" in spec:
                lines.append(f"Card: \"{spec['stat_text']}\"")
            if "animation" in spec:
                lines.append(f"Animation: {spec['animation']}")
            if "subject" in spec:
                lines.append(f"Visual: {spec['subject']}")
        if "layout_note" in scene:
            lines.append(f"Layout: {scene['layout_note']}")
        lines.append("")

    lines += [sep, "Reply APPROVED to continue.", "Or reply with edit instructions (e.g. \"Scene 3 -- simplify the language\")."]
    return "\n".join(lines)


def format_asset_request(broll_scenes: list) -> str:
    lines = [
        "Script locked! Before we fetch images, do you have any personal",
        "photos or video clips you'd like to use?\n",
        "Your script needs visuals for:",
    ]
    for s in broll_scenes:
        lines.append(f"  Scene {s['scene_number']} -- {s['description']}")
    lines += [
        "",
        "Send your files now (photos or short video clips).",
        "Or type SKIP and we'll source everything automatically.",
    ]
    return "\n".join(lines)


def save_upload(file_bytes: bytes, scene_index: int, ext: str, uploads_dir: Path) -> Path:
    uploads_dir.mkdir(parents=True, exist_ok=True)
    dest = uploads_dir / f"scene_{scene_index}{ext}"
    dest.write_bytes(file_bytes)
    return dest
