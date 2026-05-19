import json
import os
import requests
from bs4 import BeautifulSoup
from utils.helpers import claude_ask

# Default content sources — override by setting TOPIC_SOURCES in .env or editing this list
SOURCES = [
    ("https://pubmed.ncbi.nlm.nih.gov/?term=latest+health+research&sort=date", ".docsum-title"),
    ("https://www.who.int/news", ".sf-list-vertical__item h3, .card-title"),
    ("https://www.healthline.com/health-news", "h2, h3, .article-title"),
    ("https://medlineplus.gov/news/", "h3, .article-title"),
    ("https://www.medicalnewstoday.com/", "h2, h3"),
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DailyReelAgent/1.0)"}

TOPIC_PROMPT = """You are a content strategist for {creator_name}, a {creator_niche} creator. \
Generate 5 distinct short-form video topic suggestions for today.

Rules:
- Primary focus: {creator_niche} topics
- Each topic must be audience-facing and actionable — not overly technical
- Avoid repeating any topic from the Completed Reels list below
- Use the Observed Patterns to align with the creator's known preferences
- Topics should work well in {creator_language}

Scraped headlines from today's sources:
{headlines}

Memory context:
{memory_md_content}

Return JSON only (no markdown fences):
[
  {{
    "title": "short topic title",
    "angle": "one line on the hook/angle",
    "format": "myth-busting / awareness / tips / explainer",
    "why_now": "why this is relevant today"
  }}
]"""


def _scrape_headlines() -> str:
    lines = []
    for url, selector in SOURCES:
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            soup = BeautifulSoup(r.text, "html.parser")
            items = soup.select(selector)[:5]
            for el in items:
                text = el.get_text(strip=True)
                if text:
                    lines.append(f"- [{url}] {text}")
        except Exception:
            pass
    return "\n".join(lines) if lines else "No headlines scraped."


def generate_topics(memory_content: str) -> list:
    creator_name = os.getenv("CREATOR_NAME", "the creator")
    creator_niche = os.getenv("CREATOR_NICHE", "health and wellness")
    creator_language = os.getenv("CREATOR_LANGUAGE", "English")

    headlines = _scrape_headlines()
    prompt = TOPIC_PROMPT.format(
        creator_name=creator_name,
        creator_niche=creator_niche,
        creator_language=creator_language,
        headlines=headlines,
        memory_md_content=memory_content,
    )

    for attempt in range(2):
        try:
            raw = claude_ask(prompt)
            text = raw.strip()
            if text.startswith("```"):
                text = "\n".join(l for l in text.splitlines()[1:] if l.strip() != "```")
            topics = json.loads(text)
            if len(topics) < 3:
                print(f"Warning: only {len(topics)} topics generated.")
            return topics[:5]
        except Exception as e:
            if attempt == 0:
                print(f"Claude CLI error, retrying: {e}")
            else:
                raise RuntimeError(f"Topic generation failed after retry: {e}") from e
    return []
