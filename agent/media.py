"""Steps 2 and 3 — voiceover (ElevenLabs) and faceless stock footage (Pixabay or Pexels)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import requests

TIMEOUT = 120


def audio_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        check=True, capture_output=True, text=True).stdout.strip()
    return float(out)


# ── Voice ─────────────────────────────────────────────────────

def make_voiceover(text: str, out: Path, *, api_key: str, voice_id: str, cfg: dict) -> Path:
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        json={
            "text": text,
            "model_id": cfg.get("model_id", "eleven_multilingual_v2"),
            "voice_settings": {"stability": cfg.get("stability", 0.32),
                               "similarity_boost": cfg.get("similarity_boost", 0.8),
                               "style": cfg.get("style", 0.45),
                               "speed": cfg.get("speed", 1.05),
                               "use_speaker_boost": True},
        },
        timeout=TIMEOUT,
    )
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
    out.write_bytes(r.content)
    return out


def make_silence(text: str, out: Path) -> Path:
    """Test mode: silent audio as long as the text would take to say (~2.6 words/sec)."""
    seconds = max(2.0, len(text.split()) / 2.6)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                    "-t", f"{seconds:.2f}", "-c:a", "libmp3lame", str(out)], check=True)
    return out


# ── Footage ───────────────────────────────────────────────────

def _download(url: str, out: Path) -> Path:
    with requests.get(url, stream=True, timeout=TIMEOUT) as dl:
        dl.raise_for_status()
        with out.open("wb") as fh:
            for chunk in dl.iter_content(1 << 20):
                fh.write(chunk)
    return out


def find_footage(query: str, min_seconds: float, out: Path, *, provider: str, api_key: str,
                 used_ids: set) -> Path | None:
    """Download a stock clip for `query` from Pixabay or Pexels. Returns None if nothing suitable is found."""
    if provider == "pixabay":
        return find_footage_pixabay(query, min_seconds, out, api_key=api_key, used_ids=used_ids)
    return find_footage_pexels(query, min_seconds, out, api_key=api_key, used_ids=used_ids)


# Clips tagged with any of these are skipped: the channel shows home tasks, not scenery.
NATURE_TAGS = {
    "nature", "landscape", "forest", "tree", "trees", "mountain", "mountains", "sea", "ocean", "beach",
    "sky", "clouds", "cloud", "sunset", "sunrise", "waterfall", "river", "lake", "flower", "flowers",
    "field", "meadow", "grass", "plant", "plants", "garden", "park", "animal", "animals", "bird", "birds",
    "dog", "cat", "insect", "butterfly", "snow", "rain", "drone", "aerial", "scenery", "outdoor",
    "outdoors", "wildlife", "leaves", "autumn", "spring", "summer", "winter", "waves", "desert",
}


def _is_nature(hit: dict) -> bool:
    words = {w.strip().lower() for tag in hit.get("tags", "").split(",") for w in tag.split()}
    return bool(words & NATURE_TAGS)


def find_footage_pixabay(query: str, min_seconds: float, out: Path, *, api_key: str, used_ids: set) -> Path | None:
    """Pixabay video search. Clips are mostly landscape; the editor crops them to 9:16."""
    for q in (query, " ".join(query.split()[:3]), " ".join(query.split()[:2])):
        r = requests.get("https://pixabay.com/api/videos/",
                         params={"key": api_key, "q": q[:100], "video_type": "film",
                                 "safesearch": "true", "per_page": 30},
                         timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"Pixabay error {r.status_code}: {r.text[:300]}")
        hits = [h for h in r.json().get("hits", [])
                if ("pixabay", h.get("id")) not in used_ids and not _is_nature(h)]
        hits.sort(key=lambda h: (h.get("duration", 0) < min_seconds, -h.get("duration", 0)))
        for h in hits:
            variants = [v for v in (h.get("videos") or {}).values()
                        if v.get("url") and min(v.get("width") or 0, v.get("height") or 0) >= 720]
            if not variants:
                continue
            # Smallest file that is still at least 1080 high/wide on its short side, else the biggest.
            good = [v for v in variants if min(v["width"], v["height"]) >= 1080]
            best = min(good, key=lambda v: v.get("size") or 0) if good else \
                max(variants, key=lambda v: min(v["width"], v["height"]))
            _download(best["url"], out)
            used_ids.add(("pixabay", h.get("id")))
            return out
    return None


def find_footage_pexels(query: str, min_seconds: float, out: Path, *, api_key: str, used_ids: set) -> Path | None:
    """Download a portrait stock clip for `query`. Returns None if nothing suitable is found."""
    for q in (query, " ".join(query.split()[:2])):
        r = requests.get("https://api.pexels.com/videos/search",
                         params={"query": q, "orientation": "portrait", "size": "medium", "per_page": 15},
                         headers={"Authorization": api_key}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"Pexels error {r.status_code}: {r.text[:300]}")
        videos = [v for v in r.json().get("videos", []) if ("pexels", v["id"]) not in used_ids]
        # Prefer clips long enough for the scene; shorter clips are looped by the editor.
        videos.sort(key=lambda v: (v.get("duration", 0) < min_seconds, -v.get("duration", 0)))
        for v in videos:
            files = [f for f in v.get("video_files", [])
                     if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= 1280]
            if not files:
                continue
            best = min(files, key=lambda f: abs((f.get("height") or 0) - 1920))
            _download(best["link"], out)
            used_ids.add(("pexels", v["id"]))
            return out
    return None
