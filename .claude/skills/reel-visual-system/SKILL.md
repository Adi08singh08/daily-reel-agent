---
name: reel-visual-system
description: >-
  The visual design system and animation patterns for the daily reel agent's
  HyperFrames compositor (agents/hyperframes_composer.py). Use this skill
  WHENEVER you are editing, debugging, extending, or restyling the reel's
  on-screen graphics — stat cards, B-roll overlays, captions, transitions,
  dividers, the CTA card, emphasis text, colors, fonts, or any GSAP animation
  in the composited video. Trigger it even if the user only says "make the
  cards look better", "the editing feels basic", "change the accent color",
  "the number should count up", "fix the overlay", or names a scene/timestamp.
  This skill explains the design DNA, the three stat-card templates, the
  tonal color system, the count-up logic, and how to render + lint a test reel
  so you don't have to rediscover any of it.
---

# Reel Visual System

This documents how the daily reel's on-screen visuals are built inside
`agents/hyperframes_composer.py`. HyperFrames takes the HeyGen avatar video +
B-roll + a generated `index.html` (HTML/CSS/GSAP) and renders a 1080×1920 (9:16)
MP4. Everything below is about that `index.html` generation.

Read this before touching the composer so you keep the system coherent instead
of bolting on one-off styles.

## Canvas & track layout

- Canvas: `W, H = 1080, 1920`. Top content zone `TOP_H = 1152` (60%), avatar
  zone is the bottom 768px. Divider sits at `TOP_H - 3`.
- GSAP timeline registered on `window.__timelines["main"]`, created `paused`.
- Clips need `class="clip"`, a unique `id`, `data-start`, `data-duration`,
  `data-track-index`. Helper: `_clip_attrs(num, label, e, d, track)`.
- Track map: `0` audio, `1` bg/cards, `2` avatar, `3` divider, `4` karaoke
  captions, `5` name badge, `6` emphasis overlay, `7` floating stat badge,
  `8` CTA card, `9` flash transition. Vignette is an always-on static div.

## Design DNA (why the cards look the way they do)

Derived from modern editorial/product references (Stepout-style stat cards,
Swiss editorial layouts, campaign badge overlays). Every card follows these
rules — keep them when adding new card types:

1. **The number is the hero.** 250–340px, not 110px. This single thing does
   most of the "premium" work.
2. **Never a flat background.** Use a tonal gradient + a faint graph-grid
   texture. Flat reads as a slide; texture reads as designed.
3. **One hue, many shades (tonal).** All colors are derived from a single
   accent so cards never look like generic rainbow AI output.
4. **Off-center, bottom-left composition.** Number bottom-left, caption beneath,
   icon/source top row. Centered-everything is what made the old card look basic.
5. **Outline icon accent** top-left on hero cards.
6. **Uppercase micro-label** with wide letter-spacing for source/caption.

## Color system

Accent comes from env: `CREATOR_ACCENT_COLOR` (default `#FF6623`, the brand
orange). Read it at **call time** inside functions, never at module import —
`load_env()` runs after the module is imported, so module-level `os.environ`
reads would miss `.env` values. `_build_index_html` reads `accent` once and
passes it down.

Tonal helpers (pure Python hex math, no deps):
- `_mix(hex, target, t)` — blend toward target. `t=0`→hex, `t=1`→target.
- `_rgba(hex, a)` — rgba string for grid lines / rules.
- Conventions: card bg = `_mix(accent,"#000000",0.72→0.85)` gradient;
  hero number = `_mix(accent,"#ffffff",0.30)`; caption = `0.60`;
  grid lines = `_rgba(accent,0.06–0.10)`.

Brand note: default accent is orange so everything is on-brand out of the box.
Overriding the env var re-tones the whole card system; the divider stays
brand orange (`ORANGE` constant) by design.

## The three stat-card templates

Built by `build_stat_card(num, e, d, stat_text, accent, variant)` →
`(inner_html, gsap_lines)`. Auto-picked in the `STAT_CARD` branch of
`_build_index_html` by alternating a `stat_idx` counter so a reel with multiple
stats gets variety:

- **Hero** (variant `"hero"`, even occurrences) — Stepout-style. Tonal accent
  gradient, drifting graph-grid, outline icon top-left, giant bottom-left
  number, caption beneath, source top-right.
- **Editorial** (variant `"editorial"`, odd occurrences) — Swiss. Near-black
  bg, `NN` index marker, hairline rule, massive bottom-anchored number, caption.
- **Floating Badge** (`build_badge(...)`) — Campaign-style. A circular badge
  that floats **over a B-roll photo** (track 7). Added in the `BROLL` branch
  only when `spec["stat_text"]` contains a clean single number. This also fixes
  "static B-roll looks dead".

The lower-third keyword fallback (`_card_keyword_fallback`) uses the same
tonal/grid treatment so non-stat content scenes stay visually consistent.

## Number handling & count-up

`_extract_number(text)` returns count-up params **only when the stat body has
exactly one numeric token** (so "1 in 5" and "3 out of 4" correctly return
`None` and fall back to a scale-pop on the full phrase). It captures prefix
(`₹$€£`), value, suffix (`% K M B x +`), decimals, and comma-grouping.

`_countup_gsap(num, e, info)` emits an IIFE that tweens a plain JS object and
writes `textContent` in `onUpdate`, formatting correctly:
- `37%` → `Math.round + "%"`
- `8.9K` → `toFixed(1) + "K"`
- `1,124` → `toLocaleString("en-US")`

Because the count-up tweens a JS object (not a DOM node), it never collides with
the transform tween on the same number element. The initial HTML shows the zero
state (`_zero_display`). `_split_hero` / `_hero_parts` separate the hero phrase
from the descriptive caption.

`stat_text` format the scriptwriter must produce: `"<number phrase> <words> — <source>"`
(em-dash separates the source citation; e.g. `"37% less stress — WHO 2024"`).

## Animation layer (what makes it not "basic")

Applied per card: outline **icon pops** in (`back.out`, slight rotate); the
**grid texture drifts** slowly across the scene (`fromTo x/y` over full
duration) so the bg is never frozen; the **number** counts up or scale-pops;
the **caption slides up** after the number lands.

Other animated elements already in the file: karaoke 4-word caption pills
(`_karaoke_captions`), white **flash transitions** at type-change boundaries
(`_flash_transition`, single `fromTo` with `keyframes` to avoid overlap
warnings), Playfair-italic **emphasis overlays** (`_emphasis_overlay`,
`EMPHASIS_SCENES` dict, anchored at `TOP_H - 260` so it never overlaps cards),
Instagram **CTA follow card** (`_cta_follow_card`, uses GSAP `xPercent:-50`
instead of CSS transform to avoid conflict), and a cinematic **vignette**
(`VIGNETTE_HTML`). Film grain was tried and removed — looked bad and bloated
file size; do not re-add it.

## Two GSAP rules that cause lint failures if broken

1. **No two tweens on the same element+property.** If you need a multi-step
   fade/flash, use one `fromTo` with a `keyframes` array (see `_flash_transition`).
   Violation → `overlapping_gsap_tweens`.
2. **Don't set a CSS `transform` and animate `x`/`y`/`xPercent` on the same
   element.** Drive position entirely from GSAP (see `_cta_follow_card`).
   Violation → `gsap_css_transform_conflict`.

## Rendering a test reel + linting

Reuse an existing run's avatar so you don't burn HeyGen credits. Pattern:

```python
from utils.helpers import load_env
from agents.hyperframes_composer import composite_reel
load_env()
script = json.load(open("outputs/<ts>_script.json", encoding="utf-8"))
assets = { int(p.stem.split("_")[1]): str(p)
           for p in Path("outputs/<ts>_assets").iterdir()
           if p.stem.startswith("scene_") }
composite_reel(script, "outputs/<ts>/avatar_raw.mp4", assets, "outputs/_test")
```

Render to a NEW output dir so the existing `final_reel.mp4` is untouched. Run
with the full Python path on Windows: `/c/Python314/python.exe`. Renders take
several minutes (~4000 frames) — run in the background.

`composite_reel` lints before rendering and only hard-fails on actual
`error`-level issues. Expected harmless warnings: `composition_file_too_large`,
`timeline_track_too_dense`, `google_fonts_import`, `font_family_without_font_face`.
A green run is **0 errors**. `audio_src_not_found` only appears if you lint a
project without the avatar asset copied in (e.g. an isolated dry-test).

## Fonts

`Inter` (weights 400–800) for everything, `Playfair Display` italic for
emphasis overlays, loaded via Google Fonts `<link>`. Heavy grotesque look =
weight 800 + tight negative `letter-spacing`. (This is video creative, so Inter
is correct here; the Arial brand rule is for documents/decks, not the reel.)

## Quick file map

- `agents/hyperframes_composer.py` — all of the above.
  - Color/number helpers: `_hex_to_rgb`, `_mix`, `_rgba`, `_extract_number`,
    `_split_hero`, `_hero_parts`, `_num_fontsize`, `_zero_display`,
    `_countup_gsap`, `_icon_svg`.
  - Card builders: `build_stat_card`, `build_badge`, `_card_keyword_fallback`,
    `_wrap_top`.
  - Orchestration: `_build_index_html` (scene loop, template auto-pick),
    `composite_reel` (scaffold → split avatar → lint → render).
- `.env` — `CREATOR_ACCENT_COLOR`, `CREATOR_NAME`, `CREATOR_NICHE`,
  `CREATOR_HANDLE`, `CREATOR_FOLLOWERS` drive identity/branding in the cards.
