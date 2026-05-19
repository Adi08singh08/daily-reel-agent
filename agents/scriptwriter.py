import json
import os
from utils.helpers import claude_ask

SCRIPT_PROMPT = """You are writing an Instagram Reel script for {creator_name}, \
a {creator_niche} creator.

Style: Visual essay format — fast-paced, evidence-led, \
screen layout changes every 1.5-3 seconds.
Language: {creator_language} (natural conversational tone)
Duration: 60-90 seconds (130-195 spoken words)

Scene flow to follow:
Hook Visual -> Speaker -> Evidence/Stat -> Speaker Cutout -> B-roll -> \
Article/Stat -> Speaker Lowerthird -> B-roll Reset -> Speaker CTA

Rules:
- Scene 1: Strong 3-second hook that stops the scroll (AVATAR_FULLSCREEN)
- Use STAT_CARD scenes for facts and statistics (with source citation)
- Use BROLL scenes to reset viewer attention every 6-8 seconds
- Use AVATAR_CUTOUT for the single most dramatic/important point
- End with a CTA encouraging viewers to follow for more content
- Tone: Like a trusted expert friend, not a lecture
- Keep language natural and conversational

Topic: {confirmed_topic}

Return the full script as JSON only (no markdown fences) following this exact schema:
{{
  "title": "string",
  "total_duration_seconds": 75,
  "language": "{creator_language}",
  "scenes": [
    {{
      "scene_number": 1,
      "type": "AVATAR_FULLSCREEN",
      "duration_seconds": 3,
      "voiceover": "exact words spoken",
      "avatar_direction": "tone and delivery instruction",
      "layout_note": "layout instruction"
    }},
    {{
      "scene_number": 2,
      "type": "STAT_CARD",
      "duration_seconds": 4,
      "voiceover": "exact words spoken during this scene",
      "asset_spec": {{
        "description": "what the stat card shows",
        "stat_text": "Key statistic — Source Year",
        "animation": "fade in stat, punch-in zoom on number",
        "avatar_position": "lower-third left"
      }}
    }},
    {{
      "scene_number": 3,
      "type": "BROLL",
      "duration_seconds": 3,
      "voiceover": "exact words spoken",
      "asset_spec": {{
        "description": "what image or clip is needed",
        "subject": "relevant visual subject",
        "mood": "warm, positive, everyday setting",
        "pexels_search_query": "relevant search terms for pexels"
      }}
    }}
  ],
  "broll_scenes": [
    {{
      "scene_number": 3,
      "pexels_search_query": "relevant search terms for pexels",
      "description": "description of the visual needed"
    }}
  ],
  "stat_card_scenes": [
    {{
      "scene_number": 2,
      "stat_text": "Key statistic — Source Year",
      "animation": "fade in stat, punch-in zoom on number"
    }}
  ]
}}"""

REVISE_PROMPT = """You are revising an Instagram Reel script based on creator feedback.

Original script (JSON):
{original_script}

Edit instruction from creator:
{edit_instruction}

Apply the requested changes only. Return the complete revised script as JSON only (no markdown fences), \
using the exact same schema as the original."""


def _parse_json(raw: str) -> dict:
    """Strip markdown fences then parse JSON."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        inner = [l for l in lines[1:] if l.strip() != "```"]
        text = "\n".join(inner).strip()
    return json.loads(text)


def write_script(topic: dict) -> dict:
    creator_name = os.getenv("CREATOR_NAME", "the creator")
    creator_niche = os.getenv("CREATOR_NICHE", "health and wellness")
    creator_language = os.getenv("CREATOR_LANGUAGE", "English")

    topic_str = json.dumps(topic, ensure_ascii=False)
    prompt = SCRIPT_PROMPT.format(
        creator_name=creator_name,
        creator_niche=creator_niche,
        creator_language=creator_language,
        confirmed_topic=topic_str,
    )
    raw = claude_ask(prompt)
    print(f"[scriptwriter] raw response length: {len(raw)}, first 100: {raw[:100].encode('ascii','replace').decode()}")
    return _parse_json(raw)


def revise_script(script: dict, edit_instruction: str) -> dict:
    prompt = REVISE_PROMPT.format(
        original_script=json.dumps(script, ensure_ascii=False, indent=2),
        edit_instruction=edit_instruction,
    )
    raw = claude_ask(prompt)
    return _parse_json(raw)
