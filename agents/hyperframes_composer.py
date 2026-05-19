import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import shutil as _shutil

def _find_npx() -> list:
    if sys.platform == "win32":
        # Try common Windows npm locations
        candidates = [
            os.path.expandvars(r"%APPDATA%\npm\npx.cmd"),
            os.path.expandvars(r"%APPDATA%\Roaming\npm\npx.cmd"),
        ]
        for c in candidates:
            if os.path.exists(c):
                return [c]
        # Fall back to PATH lookup
        found = _shutil.which("npx")
        return [found] if found else ["npx"]
    return ["npx"]

NPX_CMD = _find_npx()
FFMPEG = "ffmpeg"

W, H   = 1080, 1920
TOP_H  = int(H * 0.60)   # 1152px content zone
BOT_H  = H - TOP_H       # 768px  avatar zone
DIV_H  = 3

ORANGE  = "#FF6623"
BG_DARK = "#0a0a0a"
BG_GRAD = "linear-gradient(160deg,#0d1117 0%,#1a1a2e 100%)"
WHITE   = "#FFFFFF"
GREY    = "#9CA3AF"

F       = "'Inter','SF Pro Display','Helvetica Neue','Satoshi','Manrope',Arial,sans-serif"
F_SERIF = "'Playfair Display','Georgia',serif"

T_NUM   = (f"font-family:{F};font-size:110px;font-weight:800;"
           f"color:{ORANGE};text-align:center;line-height:1.0;margin:0;")
T_MAIN  = (f"font-family:{F};font-size:50px;font-weight:700;"
           f"color:{WHITE};text-align:center;line-height:1.3;margin:0;")
T_SRC   = (f"font-family:{F};font-size:26px;font-weight:500;"
           f"color:{GREY};text-align:center;margin:0;")
T_CAP   = (f"font-family:{F};font-size:36px;font-weight:700;"
           f"color:{WHITE};text-align:center;line-height:1.35;margin:0;")
T_LABEL = (f"font-family:{F};font-size:24px;font-weight:600;"
           f"color:{WHITE};white-space:nowrap;margin:0;")
T_SUB   = (f"font-family:{F};font-size:34px;font-weight:400;"
           f"color:{GREY};text-align:center;margin:0;")
T_BOX_H = (f"font-family:{F};font-size:40px;font-weight:700;color:{WHITE};margin:0;")
T_BOX_S = (f"font-family:{F};font-size:26px;font-weight:400;color:{GREY};margin:6px 0 0 0;")
T_CTA   = (f"font-family:{F};font-size:46px;font-weight:800;color:{WHITE};margin:0;")
T_BAR_N = (f"font-family:{F};font-size:28px;font-weight:400;color:{GREY};width:250px;text-align:right;margin:0;")
T_BAR_H = (f"font-family:{F};font-size:28px;font-weight:700;color:{ORANGE};width:250px;text-align:right;margin:0;")

FONTS_HTML = (
    '  <link rel="preconnect" href="https://fonts.googleapis.com">\n'
    '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
    '  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800'
    '&family=Playfair+Display:ital,wght@0,800;1,800&display=swap" rel="stylesheet">'
)

# ── Cinematic overlays — appended AFTER all clips so they render on top ────────
VIGNETTE_HTML = (
    '\n    <!-- Vignette: cinematic edge darkening -->'
    '\n    <div id="hf-vignette" style="position:absolute;top:0;left:0;'
    'width:100%;height:100%;pointer-events:none;'
    'background:radial-gradient(ellipse at center,transparent 42%,rgba(0,0,0,0.60) 100%);'
    'z-index:90;"></div>'
)
GRAIN_HTML = (
    '\n    <!-- Grain: film texture overlay -->'
    '\n    <div id="grain-overlay" style="position:absolute;top:0;left:0;'
    'width:100%;height:100%;pointer-events:none;z-index:91;">'
    '<div class="grain-texture"></div></div>'
)
GRAIN_CSS = """
    @keyframes hf-grain-noise {
      0%,100%{transform:translate(0,0)} 10%{transform:translate(-5%,-5%)}
      20%{transform:translate(-10%,5%)} 30%{transform:translate(5%,-10%)}
      40%{transform:translate(-5%,15%)} 50%{transform:translate(-10%,5%)}
      60%{transform:translate(15%,0)} 70%{transform:translate(0,10%)}
      80%{transform:translate(-15%,0)} 90%{transform:translate(10%,5%)}
    }
    #grain-overlay .grain-texture {
      position:absolute;top:-50%;left:-50%;width:200%;height:200%;
      background:url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.65' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noise)'/%3E%3C/svg%3E");
      opacity:0.09;animation:hf-grain-noise 0.5s steps(1) infinite;
    }"""

# ── Emphasis overlay scenes {scene_number: "text to display"} ─────────────────
# Populate this dict to add large-text emphasis overlays on specific scenes.
# Keys are scene numbers, values are the HTML text to display.
# Example: {3: "Key Stat", 7: "Act Now!"}
EMPHASIS_SCENES: dict[int, str] = {}

# ── Scene-type transitions that warrant a white flash ─────────────────────────
FLASH_TRANSITIONS = {
    ("BROLL",              "AVATAR_CUTOUT"),
    ("AVATAR_CUTOUT",      "BROLL"),
    ("AVATAR_FULLSCREEN",  "STAT_CARD"),
    ("STAT_CARD",          "AVATAR_FULLSCREEN"),
    ("BROLL",              "STAT_CARD"),
    ("STAT_CARD",          "BROLL"),
    ("AVATAR_LOWERTHIRD",  "AVATAR_FULLSCREEN"),
    ("ARTICLE_SCREENSHOT", "AVATAR_FULLSCREEN"),
}


# ── Timing helpers ────────────────────────────────────────────────────────────

def _get_video_duration(mp4_path: str) -> float | None:
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", mp4_path]
    result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
        for s in data.get("streams", []):
            if s.get("codec_type") == "video":
                return float(s["duration"])
    except Exception:
        pass
    return None


def _count_words(text: str) -> int:
    clean = re.sub(r"[^\w\s]", " ", text or "")
    return max(1, len(clean.split()))


def _compute_scene_timings(scenes: list, actual_duration: float) -> list[tuple[float, float]]:
    wcs   = [_count_words(s.get("voiceover", "")) for s in scenes]
    total = sum(wcs)
    if total == 0:
        elapsed = 0.0
        result: list[tuple[float, float]] = []
        for s in scenes:
            d = float(s["duration_seconds"])
            result.append((elapsed, d))
            elapsed += d
        return result
    timings: list[tuple[float, float]] = []
    elapsed = 0.0
    for wc in wcs:
        dur = round((wc / total) * actual_duration, 3)
        timings.append((round(elapsed, 3), dur))
        elapsed += dur
    return timings


# ── Avatar splitter ───────────────────────────────────────────────────────────

def _split_avatar(avatar_mp4: str, scenes: list,
                  timings: list[tuple[float, float]],
                  assets_dir: Path) -> dict[int, str]:
    clips: dict[int, str] = {}
    for scene, (elapsed, dur) in zip(scenes, timings):
        num   = scene["scene_number"]
        stype = scene["type"]
        if stype == "BROLL":
            continue
        out_path = assets_dir / f"avatar_s{num}.mp4"
        cmd = [
            FFMPEG, "-y",
            "-ss", f"{elapsed:.3f}", "-i", avatar_mp4,
            "-t",  f"{dur:.3f}",
            "-c:v", "libx264", "-crf", "18", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k",
            "-avoid_negative_ts", "make_zero",
            str(out_path)
        ]
        r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            clips[num] = f"assets/avatar_s{num}.mp4"
            print(f"  Avatar clip scene {num}: {elapsed:.1f}s - {elapsed+dur:.1f}s")
        else:
            print(f"  WARNING ffmpeg scene {num}: {r.stderr[-200:]}")
    return clips


# ── Karaoke caption system ────────────────────────────────────────────────────

def _synthetic_transcript(voiceover: str, scene_start: float,
                           scene_dur: float) -> list[dict]:
    """Distribute word timestamps proportionally across scene duration."""
    words = voiceover.strip().split()
    if not words:
        return []
    n = len(words)
    result = []
    for i, word in enumerate(words):
        w_start = round(scene_start + (i / n) * scene_dur, 3)
        w_end   = round(scene_start + ((i + 1) / n) * scene_dur, 3)
        result.append({"text": word, "start": w_start, "end": w_end})
    return result


def _karaoke_captions(num: int, scene_elapsed: float, scene_dur: float,
                      voiceover: str, bottom: int = 160) -> tuple[list[str], list[str]]:
    """
    Instagram-style karaoke pills: 4-word groups on a light rounded pill.
    Inactive words are gray, active word animates to near-black on cue.
    Returns (html_clip_list, gsap_line_list).
    """
    words = _synthetic_transcript(voiceover, scene_elapsed, scene_dur)
    if not words:
        return [], []

    pills_words = [words[i:i+4] for i in range(0, len(words), 4)]

    html_clips: list[str] = []
    gsap_lines: list[str] = []

    pill_style = (
        f"position:absolute;bottom:{bottom}px;left:50%;transform:translateX(-50%);"
        "background:#e8e6e8;border-radius:20px;padding:14px 36px;"
        "max-width:960px;display:flex;gap:12px;align-items:center;"
        "justify-content:center;box-shadow:0 4px 20px rgba(0,0,0,0.35);"
        "flex-wrap:wrap;"
    )
    word_base = (
        f"font-family:{F};font-size:42px;font-weight:700;"
        "white-space:nowrap;"
    )

    for pi, group in enumerate(pills_words):
        p_start = round(group[0]["start"], 3)
        p_end   = round(group[-1]["end"], 3)
        # last pill in scene: fill to scene end
        if pi == len(pills_words) - 1:
            p_end = round(scene_elapsed + scene_dur, 3)
        p_dur = round(p_end - p_start - 0.001, 3)
        p_dur = max(p_dur, 0.25)

        spans = ""
        for wi, w in enumerate(group):
            wid = f"scene-{num}-pill{pi}-w{wi}"
            spans += (f'<span id="{wid}" style="{word_base}color:#b0aeb0;">'
                      f'{w["text"]}</span> ')

        html_clips.append(
            f'<div {_clip_attrs(num, f"pill{pi}", p_start, p_dur, 4)} '
            f'style="{pill_style}">{spans}</div>'
        )

        # GSAP: first word active immediately, rest animate in
        gsap_lines.append(
            f'  tl.set("#scene-{num}-pill{pi}-w0",'
            f'{{color:"#1C1E1D"}},{p_start:.3f});'
        )
        for wi, w in enumerate(group):
            if wi == 0:
                continue
            wid = f"scene-{num}-pill{pi}-w{wi}"
            gsap_lines.append(
                f'  tl.to("#{wid}",'
                f'{{color:"#1C1E1D",duration:0.07,ease:"none"}},'
                f'{round(w["start"], 3):.3f});'
            )

    return html_clips, gsap_lines


# ── Scene transitions (white flash) ──────────────────────────────────────────

def _flash_transition(from_scene_num: int, t_at: float,
                      track: int = 9) -> tuple[str, list[str]]:
    """White flash overlay centered at t_at. Returns (html, gsap_lines)."""
    half = 0.14
    e = round(max(0.0, t_at - half), 3)
    d = round(half * 2, 3)
    s = (f"position:absolute;top:0;left:0;width:{W}px;height:{H}px;"
         "background:white;pointer-events:none;")
    clip = (f'<div {_clip_attrs(from_scene_num, "flash", e, d, track)} '
            f'style="{s}"></div>')
    # Single fromTo with keyframes avoids GSAP overlapping_tweens warning
    gsap = [
        f'  tl.fromTo("#scene-{from_scene_num}-flash",'
        f'{{opacity:0}},'
        f'{{opacity:0,duration:{d:.3f},ease:"none",'
        f'keyframes:[{{opacity:0.75,duration:{half:.3f},ease:"power2.in"}},'
        f'{{opacity:0,duration:{half:.3f},ease:"power2.out"}}]}},'
        f'{e:.3f});',
    ]
    return clip, gsap


# ── Emphasis overlay (Playfair italic big text) ───────────────────────────────

def _emphasis_overlay(num: int, elapsed: float, dur: float,
                      text_html: str, track: int = 6) -> tuple[str, list[str]]:
    """Large Playfair Display italic text that pops in briefly."""
    e  = round(elapsed, 3)
    d  = round(min(dur, 1.8), 3)
    # Anchor near the bottom of the content zone (just above the orange divider)
    # so it never overlaps stat cards or chart bars in the upper portion
    top_pos = TOP_H - 260
    s = (f"position:absolute;top:{top_pos}px;left:50%;"
         "transform:translateX(-50%);text-align:center;pointer-events:none;"
         "width:900px;")
    clip = (
        f'<div {_clip_attrs(num, "emph", e, d, track)} style="{s}">'
        f'<p style="font-family:{F_SERIF};font-size:130px;font-weight:800;'
        f'font-style:italic;color:{ORANGE};line-height:1.05;margin:0;'
        f'text-shadow:0 3px 24px rgba(0,0,0,0.7);">{text_html}</p></div>'
    )
    exit_t = round(e + d - 0.25, 3)
    gsap = [
        f'  tl.fromTo("#scene-{num}-emph",'
        f'{{opacity:0,scale:0.82}},{{opacity:1,scale:1,'
        f'duration:0.18,ease:"back.out(2.2)"}},'
        f'{e:.3f});',
        f'  tl.to("#scene-{num}-emph",'
        f'{{opacity:0,duration:0.22,ease:"power2.in"}},'
        f'{exit_t:.3f});',
    ]
    return clip, gsap


# ── Instagram-style CTA follow card ──────────────────────────────────────────

def _cta_follow_card(cta_id: int, elapsed: float, dur: float,
                     name: str = "",
                     handle: str = "",
                     followers: str = "",
                     track: int = 8) -> tuple[str, list[str]]:
    # Load creator identity from env — set CREATOR_NAME, CREATOR_HANDLE, CREATOR_FOLLOWERS in .env
    if not name:
        name = os.environ.get("CREATOR_NAME", "Your Creator")
    if not handle:
        handle = os.environ.get("CREATOR_HANDLE", "@yourcreator")
    if not followers:
        followers = os.environ.get("CREATOR_FOLLOWERS", "")
    """Lower-third Instagram follow card. Slides in, button changes, slides out."""
    e = round(elapsed, 3)
    d = round(dur, 3)
    # No CSS transform — GSAP controls xPercent + y to avoid transform conflict warning
    card_style = (
        f"position:absolute;bottom:180px;left:50%;"
        "background:#1a1a1a;border-radius:70px;padding:22px 36px 22px 22px;"
        "display:flex;align-items:center;gap:24px;"
        "box-shadow:0 8px 48px rgba(0,0,0,0.55);white-space:nowrap;"
    )
    initials = "".join(w[0].upper() for w in name.split()[:2]) if name else "CR"
    avatar_html = (
        f'<div style="width:88px;height:88px;border-radius:50%;flex-shrink:0;'
        f'background:{ORANGE};display:flex;align-items:center;justify-content:center;">'
        f'<p style="font-family:{F};font-size:26px;font-weight:800;color:white;margin:0;">{initials}</p>'
        f'</div>'
    )
    info_html = (
        f'<div style="display:flex;flex-direction:column;gap:3px;margin-right:16px;">'
        f'<div style="display:flex;align-items:center;gap:8px;">'
        f'<p style="font-family:{F};font-size:32px;font-weight:700;color:white;margin:0;">{name}</p>'
        f'<svg width="28" height="28" viewBox="0 0 40 40" fill="none">'
        f'<circle cx="20" cy="20" r="20" fill="#0095F6"/>'
        f'<path d="M17.5 27.5L10 20l2.5-2.5 5 5 10-10L30 15 17.5 27.5z" fill="#fff"/>'
        f'</svg></div>'
        f'<p style="font-family:{F};font-size:22px;font-weight:400;color:#a0a0a0;margin:0;">'
        f'{handle}</p>'
        f'<p style="font-family:{F};font-size:20px;font-weight:400;color:#737373;margin:0;">'
        f'{followers}</p>'
        f'</div>'
    )
    btn_id   = f"cta-{cta_id}-btn"
    btn_html = (
        f'<div id="{btn_id}" style="width:190px;height:66px;border-radius:33px;'
        f'background:#0095f6;display:flex;align-items:center;justify-content:center;'
        f'flex-shrink:0;">'
        f'<p style="font-family:{F};font-size:25px;font-weight:700;color:white;margin:0;">Follow</p>'
        f'</div>'
    )
    clip = (
        f'<div {_clip_attrs(cta_id, "cta", e, d, track)} style="{card_style}">'
        f'{avatar_html}{info_html}{btn_html}</div>'
    )
    mid_t  = round(e + d * 0.35, 3)
    out_t  = round(e + d - 0.3, 3)
    gsap = [
        # fromTo keeps xPercent:-50 throughout so centering is never dropped
        f'  tl.fromTo("#scene-{cta_id}-cta",'
        f'{{xPercent:-50,y:320,opacity:0}},'
        f'{{xPercent:-50,y:0,opacity:1,duration:0.5,ease:"power3.out"}},'
        f'{e:.3f});',
        f'  tl.to("#{btn_id}",'
        f'{{backgroundColor:"#2f2f2f",duration:0.12,ease:"none"}},'
        f'{mid_t:.3f});',
        f'  tl.to("#scene-{cta_id}-cta",'
        f'{{xPercent:-50,y:320,opacity:0,duration:0.28,ease:"power3.in"}},'
        f'{out_t:.3f});',
    ]
    return clip, gsap


# ── Typography components ─────────────────────────────────────────────────────

def _parse_stat(stat_text: str) -> tuple:
    parts  = stat_text.split("—", 1)
    body   = parts[0].strip()
    source = parts[1].strip() if len(parts) > 1 else ""
    tokens = body.split()
    number = tokens[0] if tokens else ""
    rest   = " ".join(tokens[1:]) if len(tokens) > 1 else ""
    return number, rest, source


def _card_stat(stat_text: str, num: int) -> str:
    number, body, source = _parse_stat(stat_text)
    return f"""
<div style="width:100%;height:100%;display:flex;flex-direction:column;
  align-items:center;justify-content:center;
  background:{BG_DARK};padding:80px 60px 60px;">
  <p id="scene-{num}-stat-num" style="{T_NUM}">{number}</p>
  <p id="scene-{num}-stat-body" style="{T_MAIN};margin-top:28px;">{body}</p>
  <p id="scene-{num}-stat-src" style="{T_SRC};margin-top:22px;">{source}</p>
</div>"""


def _headline_from_vo(voiceover: str, max_words: int = 5) -> tuple[str, str]:
    parts = voiceover.split("—", 1)
    if len(parts) == 2:
        head = " ".join(parts[0].strip().split()[:max_words])
        sub  = " ".join(parts[1].strip().split()[:12])
    else:
        words = voiceover.strip().split()
        head  = " ".join(words[:max_words])
        sub   = " ".join(words[max_words:max_words + 12])
    return head.rstrip(".,—"), sub.rstrip(".,—")


def _card_keyword_fallback(scene: dict) -> str:
    vo = scene.get("voiceover", "")
    head, sub = _headline_from_vo(vo, max_words=5)
    return f"""
<div style="width:100%;height:100%;display:flex;flex-direction:column;
  align-items:center;justify-content:center;
  background:{BG_GRAD};padding:60px 56px;">
  <p style="{T_NUM};margin:0 0 20px;">{head}</p>
  <p style="{T_MAIN};max-width:900px;">{sub}</p>
</div>"""


# Add custom per-scene card renderers here: {scene_number: callable(scene) -> str}
# By default all scenes use the keyword fallback card.
_SCENE_CARDS: dict = {}


def _top_content_card(scene: dict) -> str:
    num = scene["scene_number"]
    return _SCENE_CARDS[num](scene) if num in _SCENE_CARDS else _card_keyword_fallback(scene)


# ── Clip attribute helpers ────────────────────────────────────────────────────

def _clip_attrs(num: int, label: str, elapsed: float, dur: float, track: int) -> str:
    return (f'class="clip" id="scene-{num}-{label}" '
            f'data-start="{elapsed:.3f}" data-duration="{dur:.3f}" '
            f'data-track-index="{track}"')


def _fs(extra=""):  return f"position:absolute;top:0;left:0;width:{W}px;height:{H}px;{extra}"
def _top(extra=""): return f"position:absolute;top:0;left:0;width:{W}px;height:{TOP_H}px;{extra}"
def _bot(extra=""): return f"position:absolute;top:{TOP_H}px;left:0;width:{W}px;height:{BOT_H}px;{extra}"


def _av_fullscreen(num, e, d, src):
    return (f'<video {_clip_attrs(num,"av",e,d,2)} src="{src}" muted '
            f'data-media-start="0" data-has-audio="false" '
            f'style="{_fs("object-fit:cover;")}"></video>')

def _av_cutout(num, e, d, src):
    return (f'<video {_clip_attrs(num,"av",e,d,2)} src="{src}" muted '
            f'data-media-start="0" data-has-audio="false" '
            f'style="{_fs("object-fit:contain;background:#000;")}"></video>')

def _av_bottom(num, e, d, src):
    return (f'<video {_clip_attrs(num,"av",e,d,2)} src="{src}" muted '
            f'data-media-start="0" data-has-audio="false" '
            f'style="{_bot("object-fit:cover;object-position:center 20%;")}"></video>')

def _divider(num, e, d):
    s = (f"position:absolute;top:{TOP_H - DIV_H}px;left:0;"
         f"width:{W}px;height:{DIV_H}px;background:rgba(255,102,35,0.45);")
    return f'<div {_clip_attrs(num,"div",e,d,3)} style="{s}"></div>'

def _bg_solid(num, e, d, color):
    return f'<div {_clip_attrs(num,"bg",e,d,1)} style="{_fs(f"background:{color};")}"></div>'

def _bg_img_fs(num, e, d, src):
    s = _fs(f"background-image:url('{src}');background-size:cover;background-position:center;")
    return f'<div {_clip_attrs(num,"bg",e,d,1)} style="{s}"></div>'

def _bg_stat_top(num, e, d, stat_text):
    inner = _card_stat(stat_text, num)
    return f'<div {_clip_attrs(num,"bg",e,d,1)} style="{_top("overflow:hidden;")}">{inner}</div>'

def _bg_img_top(num, e, d, src):
    s = _top(f"background-image:url('{src}');background-size:cover;background-position:center;")
    return f'<div {_clip_attrs(num,"bg",e,d,1)} style="{s}"></div>'

def _bg_card_top(num, e, d, scene):
    inner = _top_content_card(scene)
    return f'<div {_clip_attrs(num,"bg",e,d,1)} style="{_top("overflow:hidden;")}">{inner}</div>'

def _name_badge(num: int, elapsed: float, dur: float) -> str:
    creator_name = os.environ.get("CREATOR_NAME", "Your Name")
    creator_niche = os.environ.get("CREATOR_NICHE", "")
    style = (
        "position:absolute;top:48px;left:48px;"
        "background:rgba(0,0,0,0.72);border-radius:10px;padding:8px 20px;"
    )
    niche_span = (
        f' &nbsp;|&nbsp; <span style="font-weight:400;color:{GREY};">{creator_niche}</span>'
        if creator_niche else ""
    )
    return (f'<div {_clip_attrs(num, "lbl", elapsed, dur, 5)} style="{style}">'
            f'<p style="{T_LABEL}">{creator_name}{niche_span}'
            f'</p></div>')


# ── Main HTML composer ────────────────────────────────────────────────────────

def _build_index_html(script: dict, avatar_clips: dict[int, str],
                      audio_rel: str, assets: dict,
                      timings: list[tuple[float, float]]) -> str:
    scenes  = script["scenes"]
    total_s = round(timings[-1][0] + timings[-1][1], 3)

    clips: list[str] = []
    gsap:  list[str] = []

    for idx, (scene, (raw_e, raw_d)) in enumerate(zip(scenes, timings)):
        e = round(raw_e, 3)
        if idx < len(timings) - 1:
            d = round(round(timings[idx + 1][0], 3) - e - 0.001, 3)
        else:
            d = round(raw_d, 3)

        num   = scene["scene_number"]
        stype = scene["type"]
        spec  = scene.get("asset_spec", {})
        img   = assets.get(num, "")
        av    = avatar_clips.get(num, audio_rel)
        vo    = scene.get("voiceover", "")

        # ── Scene clips ──────────────────────────────────────────────────────
        if stype == "AVATAR_FULLSCREEN":
            clips.append(_bg_solid(num, e, d, "#111"))
            clips.append(_av_fullscreen(num, e, d, av))
            kc, kg = _karaoke_captions(num, e, d, vo, bottom=160)
            clips.extend(kc); gsap.extend(kg)
            if num == 1:
                clips.append(_name_badge(num, e, d))

        elif stype == "AVATAR_CUTOUT":
            clips.append(_bg_solid(num, e, d, "#000"))
            clips.append(_av_cutout(num, e, d, av))
            kc, kg = _karaoke_captions(num, e, d, vo, bottom=160)
            clips.extend(kc); gsap.extend(kg)

        elif stype == "BROLL":
            if img:
                clips.append(_bg_img_fs(num, e, d, img))
            else:
                clips.append(_bg_solid(num, e, d, "#111"))
            kc, kg = _karaoke_captions(num, e, d, vo, bottom=80)
            clips.extend(kc); gsap.extend(kg)

        elif stype == "STAT_CARD":
            clips.append(_bg_stat_top(num, e, d, spec.get("stat_text", "")))
            clips.append(_divider(num, e, d))
            clips.append(_av_bottom(num, e, d, av))
            kc, kg = _karaoke_captions(num, e, d, vo, bottom=60)
            clips.extend(kc); gsap.extend(kg)
            # Animated stat pop-in
            gsap.append(f'  tl.from("#scene-{num}-stat-num",'
                        f'{{opacity:0,scale:0.65,duration:0.45,ease:"back.out(2.5)"}},'
                        f'{round(e+0.15,3):.3f});')
            gsap.append(f'  tl.from("#scene-{num}-stat-body",'
                        f'{{opacity:0,y:24,duration:0.35,ease:"power2.out"}},'
                        f'{round(e+0.55,3):.3f});')
            gsap.append(f'  tl.from("#scene-{num}-stat-src",'
                        f'{{opacity:0,duration:0.3,ease:"power2.out"}},'
                        f'{round(e+0.80,3):.3f});')

        elif stype in ("AVATAR_LOWERTHIRD", "ARTICLE_SCREENSHOT"):
            if img:
                clips.append(_bg_img_top(num, e, d, img))
            else:
                clips.append(_bg_card_top(num, e, d, scene))
            clips.append(_divider(num, e, d))
            clips.append(_av_bottom(num, e, d, av))
            kc, kg = _karaoke_captions(num, e, d, vo, bottom=60)
            clips.extend(kc); gsap.extend(kg)

        else:
            clips.append(_bg_solid(num, e, d, "#111"))

        # ── Bg pop-in (skip BROLL no-image scenes — already dark) ────────────
        gsap.append(
            f'  tl.from("#scene-{num}-bg",'
            f'{{opacity:0,scale:1.02,duration:0.20,ease:"power2.out"}},{e:.3f});'
        )

        # ── Flash transition at scene boundary ───────────────────────────────
        if idx > 0:
            prev_type = scenes[idx - 1]["type"]
            if (prev_type, stype) in FLASH_TRANSITIONS:
                prev_num = scenes[idx - 1]["scene_number"]
                fc, fg = _flash_transition(prev_num, e)
                clips.append(fc)
                gsap.extend(fg)

        # ── Emphasis overlay ──────────────────────────────────────────────────
        if num in EMPHASIS_SCENES:
            emph_text = EMPHASIS_SCENES[num]
            emph_e = round(e + d * 0.28, 3)
            emph_d = min(1.8, d * 0.55)
            ec, eg = _emphasis_overlay(num, emph_e, emph_d, emph_text)
            clips.append(ec)
            gsap.extend(eg)

    # ── Instagram CTA follow card (last 5 seconds) ────────────────────────────
    cta_dur   = 5.0
    cta_start = round(total_s - cta_dur, 3)
    if cta_start > 1.0:
        cta_clip, cta_gsap = _cta_follow_card(99, cta_start, cta_dur)
        clips.append(cta_clip)
        gsap.extend(cta_gsap)

    clips_html = "\n    ".join(clips)
    gsap_html  = "\n".join(gsap)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width={W}, height={H}" />
{FONTS_HTML}
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
  <style>
    *, html, body {{ margin:0; padding:0; box-sizing:border-box; overflow:hidden; }}
    html, body {{
      width:{W}px; height:{H}px; background:#000;
      font-family:'Inter','SF Pro Display','Helvetica Neue',Arial,sans-serif;
    }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="main"
       data-start="0" data-duration="{total_s:.3f}"
       data-width="{W}" data-height="{H}"
       style="position:relative;width:{W}px;height:{H}px;">

    <audio id="voiceover" class="clip"
           src="{audio_rel}"
           data-start="0" data-duration="{total_s:.3f}" data-track-index="0"
           data-has-audio="true" data-volume="1"></audio>

    {clips_html}
    {VIGNETTE_HTML}
  </div>

  <script>
    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});
{gsap_html}
    window.__timelines["main"] = tl;
  </script>
</body>
</html>"""


# ── Public entry point ────────────────────────────────────────────────────────

def composite_reel(script: dict, avatar_mp4: str, assets: dict, output_dir: str) -> str:
    out  = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    proj = out / "hf_project"
    if proj.exists():
        shutil.rmtree(proj)
    proj.mkdir()

    scenes          = script["scenes"]
    actual_duration = _get_video_duration(avatar_mp4)
    declared        = sum(s["duration_seconds"] for s in scenes)

    if actual_duration is None:
        print("WARNING: ffprobe failed — using declared durations")
        elapsed = 0.0
        timings: list[tuple[float, float]] = []
        for s in scenes:
            d = float(s["duration_seconds"])
            timings.append((elapsed, d))
            elapsed += d
    else:
        drift = abs(actual_duration - declared) / max(declared, 1)
        print(f"Declared: {declared}s | Actual: {actual_duration:.1f}s | Drift: {drift*100:.0f}%")
        if drift > 0.05:
            print("Using word-count proportional timing.")
            timings = _compute_scene_timings(scenes, actual_duration)
        else:
            elapsed = 0.0
            timings = []
            for s in scenes:
                d = float(s["duration_seconds"])
                timings.append((elapsed, d))
                elapsed += d

    print("Scene timing plan:")
    for scene, (start, dur) in zip(scenes, timings):
        print(f"  Scene {scene['scene_number']:2d} ({scene['type']:20s}) "
              f"{start:6.1f}s - {start+dur:6.1f}s  "
              f"\"{scene.get('voiceover','')[:45]}...\"")

    print("Scaffolding HyperFrames project...")
    r = subprocess.run(
        NPX_CMD + ["hyperframes", "init", str(proj), "--non-interactive"],
        capture_output=True, encoding="utf-8", errors="replace"
    )
    if r.returncode != 0 and not (proj / "hyperframes.json").exists():
        (proj / "hyperframes.json").write_text(
            '{"$schema":"https://hyperframes.heygen.com/schema/hyperframes.json",'
            '"registry":"https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry",'
            '"paths":{"blocks":"compositions","components":"compositions/components",'
            '"assets":"assets"}}',
            encoding="utf-8"
        )
        (proj / "meta.json").write_text(
            '{"id":"daily-reel","name":"Daily Reel"}', encoding="utf-8")
        (proj / "package.json").write_text(
            '{"name":"daily-reel","private":true}', encoding="utf-8")

    assets_dir = proj / "assets"
    assets_dir.mkdir(exist_ok=True)

    shutil.copy2(avatar_mp4, assets_dir / "avatar_raw.mp4")
    audio_rel = "assets/avatar_raw.mp4"

    print("Splitting avatar into per-scene clips...")
    avatar_clips = _split_avatar(avatar_mp4, scenes, timings, assets_dir)

    rel_assets: dict = {}
    for sn, src_path in assets.items():
        src = Path(src_path)
        if src.exists():
            dst = assets_dir / f"scene_{sn}{src.suffix}"
            shutil.copy2(src, dst)
            rel_assets[sn] = f"assets/scene_{sn}{src.suffix}"

    html = _build_index_html(script, avatar_clips, audio_rel, rel_assets, timings)
    (proj / "index.html").write_text(html, encoding="utf-8")

    lint = subprocess.run(
        NPX_CMD + ["hyperframes", "lint"],
        cwd=str(proj), capture_output=True, encoding="utf-8", errors="replace"
    )
    lint_out = ((lint.stdout or "") + (lint.stderr or "")).strip()
    try:
        print(f"Lint: {lint_out}")
    except UnicodeEncodeError:
        print(f"Lint: {lint_out.encode('ascii','replace').decode('ascii')}")
    if lint.returncode != 0 and "error" in lint_out.lower():
        raise RuntimeError(f"HyperFrames lint failed:\n{lint_out[:800]}")

    print(f"Project ready: {proj}")
    print("Rendering (this takes a few minutes)...")
    render = subprocess.run(
        NPX_CMD + ["hyperframes", "render"],
        cwd=str(proj), capture_output=True, encoding="utf-8", errors="replace",
        timeout=1200
    )
    snip = (render.stdout or "")[-1000:]
    try:
        print(snip)
    except UnicodeEncodeError:
        print(snip.encode("ascii", "replace").decode("ascii"))
    if render.returncode != 0:
        raise RuntimeError(
            f"HyperFrames render failed (exit {render.returncode}).\n"
            f"stderr: {(render.stderr or '')[-500:]}"
        )

    rendered = None
    for d in [proj / "renders", proj / "dist", proj]:
        if d.exists():
            mp4s = [p for p in d.glob("*.mp4") if "avatar" not in p.name]
            if mp4s:
                rendered = sorted(mp4s, key=lambda p: p.stat().st_mtime)[-1]
                break
    if not rendered:
        mp4s = [p for p in proj.rglob("*.mp4") if "avatar" not in p.name]
        if mp4s:
            rendered = sorted(mp4s, key=lambda p: p.stat().st_mtime)[-1]
    if not rendered:
        raise FileNotFoundError(f"No output MP4 found in {proj}")

    final = out / "final_reel.mp4"
    shutil.copy2(rendered, final)
    print(f"Final reel: {final}")
    return str(final)
