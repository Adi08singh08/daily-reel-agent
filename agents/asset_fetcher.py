import os
from pathlib import Path
import requests

PEXELS_SEARCH = "https://api.pexels.com/v1/search"
FALLBACK_QUERY = "health wellness professional"


def _search_pexels(query: str, api_key: str) -> dict | None:
    headers = {"Authorization": api_key}
    params = {"query": query, "per_page": 5, "orientation": "portrait"}
    r = requests.get(PEXELS_SEARCH, headers=headers, params=params, timeout=15)
    r.raise_for_status()
    photos = r.json().get("photos", [])
    if not photos:
        return None
    best = max(photos, key=lambda p: p["width"] * p["height"])
    return best


def _download(url: str, dest: Path):
    r = requests.get(url, timeout=30, stream=True)
    r.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            f.write(chunk)


def fetch_pexels_assets(broll_scenes: list, output_dir: str, personal_uploads: dict) -> dict:
    """
    Fetch Pexels images for broll_scenes not already covered by personal_uploads.
    Returns merged {scene_number: local_file_path} dict.
    """
    api_key = os.environ["PEXELS_API_KEY"]
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    result = dict(personal_uploads)

    for scene in broll_scenes:
        num = scene["scene_number"]
        if num in result:
            continue

        query = scene.get("pexels_search_query", scene.get("description", FALLBACK_QUERY))
        photo = _search_pexels(query, api_key)

        if photo is None:
            print(f"Scene {num}: Pexels returned nothing for '{query}', trying fallback.")
            photo = _search_pexels(FALLBACK_QUERY, api_key)

        if photo is None:
            print(f"Scene {num}: No image found even with fallback. Skipping.")
            continue

        img_url = photo["src"]["large2x"] or photo["src"]["original"]
        dest = out / f"scene_{num}.jpg"
        _download(img_url, dest)
        result[num] = str(dest)
        print(f"Scene {num}: Downloaded '{query}' -> {dest.name}")

    return result
