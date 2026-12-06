"""Steps 2 and 3 — voiceover (ElevenLabs) and faceless stock footage (Pexels)."""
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
            "voice_settings": {"stability": cfg.get("stability", 0.45),
                               "similarity_boost": cfg.get("similarity_boost", 0.8)},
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

def find_footage(query: str, min_seconds: float, out: Path, *, api_key: str, used_ids: set[int]) -> Path | None:
    """Download a portrait stock clip for `query`. Returns None if nothing suitable is found."""
    for q in (query, " ".join(query.split()[:2])):
        r = requests.get("https://api.pexels.com/videos/search",
                         params={"query": q, "orientation": "portrait", "size": "medium", "per_page": 15},
                         headers={"Authorization": api_key}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"Pexels error {r.status_code}: {r.text[:300]}")
        videos = [v for v in r.json().get("videos", []) if v["id"] not in used_ids]
        # Prefer clips long enough for the scene; shorter clips are looped by the editor.
        videos.sort(key=lambda v: (v.get("duration", 0) < min_seconds, -v.get("duration", 0)))
        for v in videos:
            files = [f for f in v.get("video_files", [])
                     if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= 1280]
            if not files:
                continue
            best = min(files, key=lambda f: abs((f.get("height") or 0) - 1920))
            with requests.get(best["link"], stream=True, timeout=TIMEOUT) as dl:
                dl.raise_for_status()
                with out.open("wb") as fh:
                    for chunk in dl.iter_content(1 << 20):
                        fh.write(chunk)
            used_ids.add(v["id"])
            return out
    return None
