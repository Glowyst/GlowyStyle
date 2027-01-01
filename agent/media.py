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


def make_calm_music(seconds: float, out: Path) -> Path:
    """A soft, slowly breathing ambient pad (no copyright issues) for relaxation Shorts without a music file."""
    tones = [(110.0, 0.30), (164.81, 0.22), (220.0, 0.16), (277.18, 0.10), (329.63, 0.07)]
    inputs, labels = [], []
    for n, (freq, vol) in enumerate(tones):
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100:duration={seconds + 2:.2f}"]
        # each tone swells slowly at its own pace, so the pad "breathes"
        rate, phase = 0.04 + n * 0.017, n * 1.3
        labels.append(f"[{n}:a]volume='{vol}*(0.65+0.35*sin(2*PI*{rate:.3f}*t+{phase:.1f}))':eval=frame[t{n}]")
    graph = (";".join(labels) + ";" + "".join(f"[t{n}]" for n in range(len(tones)))
             + f"amix=inputs={len(tones)}:normalize=0,lowpass=f=900,"
               "aecho=0.8:0.85:1200|1900:0.35|0.25,volume=11dB,alimiter=limit=0.5,"
             + f"afade=t=in:d=3,afade=t=out:st={max(0.0, seconds - 4):.2f}:d=4,"
               "aformat=channel_layouts=stereo[out]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", graph, "-map", "[out]",
                    "-t", f"{seconds:.2f}", "-c:a", "libmp3lame", "-q:a", "3", str(out)], check=True)
    return out


def prepare_music(src: Path, seconds: float, out: Path, *, loudness: float = -30.0, start: float | None = None) -> Path:
    """Cut a piece of `seconds` from a music/nature track (random start in long files) and even out its volume,
    so quiet and loud recordings sit at the same calm level under the voice."""
    import random
    length = audio_duration(src)
    if start is None:
        start = random.uniform(0, max(0.0, length - seconds - 5)) if length > seconds + 10 else 0.0
    loop = ["-stream_loop", "-1"] if length < seconds + start else []
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *loop, "-ss", f"{start:.2f}", "-i", str(src),
                    "-t", f"{seconds:.2f}",
                    "-af", f"loudnorm=I={loudness}:TP=-3:LRA=11,aresample=44100,aformat=channel_layouts=stereo,"
                           f"afade=t=in:d=2,afade=t=out:st={max(0.0, seconds - 3):.2f}:d=3",
                    "-c:a", "libmp3lame", "-q:a", "3", str(out)], check=True)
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


# Clips tagged with any of these are skipped. Nature is allowed only for refreshing-exercises Shorts.
NATURE_TAGS = {
    "nature", "landscape", "forest", "tree", "trees", "mountain", "mountains", "sea", "ocean", "beach",
    "sky", "clouds", "cloud", "sunset", "sunrise", "waterfall", "river", "lake", "flower", "flowers",
    "field", "meadow", "grass", "garden", "park", "animal", "animals", "bird", "birds", "insect",
    "butterfly", "snow", "rain", "scenery", "outdoor", "outdoors", "wildlife", "leaves", "autumn",
    "waves", "desert",
}
ALWAYS_SKIP_TAGS = {
    # fast / restless footage
    "timelapse", "time-lapse", "hyperlapse", "lapse", "fast", "speed", "rush", "traffic", "busy",
    "drone", "aerial", "fpv",
    # clearly off-topic for this channel
    "meat", "butcher", "blood", "knife", "steak", "raw", "fish", "slaughter",
}


def _skip(tags: str, allow_nature: bool = False) -> bool:
    words = {w.strip().lower() for tag in (tags or "").split(",") for w in tag.split()}
    return bool(words & (ALWAYS_SKIP_TAGS if allow_nature else ALWAYS_SKIP_TAGS | NATURE_TAGS))


def _queries(query: str) -> list[str]:
    words = query.split()
    out = [query]
    for n in (4, 3, 2):
        if len(words) > n:
            out.append(" ".join(words[:n]))
    return list(dict.fromkeys(out))


def _pixabay_candidates(query: str, api_key: str, used_ids: set, allow_nature: bool = False) -> list[dict]:
    found = []
    for q in _queries(query):
        r = requests.get("https://pixabay.com/api/videos/",
                         params={"key": api_key, "q": q[:100], "video_type": "film",
                                 "safesearch": "true", "per_page": 30},
                         timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"Pixabay error {r.status_code}: {r.text[:300]}")
        for h in r.json().get("hits", []):
            key = ("pixabay", h.get("id"))
            if key in used_ids or key in {c["key"] for c in found} or _skip(h.get("tags", ""), allow_nature):
                continue
            variants = [v for v in (h.get("videos") or {}).values()
                        if v.get("url") and min(v.get("width") or 0, v.get("height") or 0) >= 720]
            if not variants:
                continue
            good = [v for v in variants if min(v["width"], v["height"]) >= 1080]
            best = min(good, key=lambda v: v.get("size") or 0) if good else \
                max(variants, key=lambda v: min(v["width"], v["height"]))
            thumb = next((v.get("thumbnail") for v in variants if v.get("thumbnail")), None)
            found.append({"key": key, "url": best["url"], "thumb": thumb,
                          "duration": h.get("duration", 0), "tags": h.get("tags", "")})
        if len(found) >= 10:
            break
    return found


def _pexels_candidates(query: str, api_key: str, used_ids: set, allow_nature: bool = False) -> list[dict]:
    found = []
    for q in _queries(query):
        r = requests.get("https://api.pexels.com/videos/search",
                         params={"query": q, "orientation": "portrait", "size": "medium", "per_page": 15},
                         headers={"Authorization": api_key}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"Pexels error {r.status_code}: {r.text[:300]}")
        for v in r.json().get("videos", []):
            key = ("pexels", v["id"])
            if key in used_ids or key in {c["key"] for c in found}:
                continue
            files = [f for f in v.get("video_files", [])
                     if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= 1280]
            if not files:
                continue
            best = min(files, key=lambda f: abs((f.get("height") or 0) - 1920))
            found.append({"key": key, "url": best["link"], "thumb": v.get("image"),
                          "duration": v.get("duration", 0), "tags": ""})
        if len(found) >= 10:
            break
    return found


def fetch_thumbnail(url: str | None) -> bytes | None:
    if not url:
        return None
    try:
        r = requests.get(url, timeout=30)
        return r.content if r.status_code == 200 and r.content else None
    except requests.RequestException:
        return None


def find_footage(query: str, min_seconds: float, out: Path, *, provider: str, api_key: str, used_ids: set,
                 choose=None, max_candidates: int = 8, allow_nature: bool = False) -> Path | None:
    """Find a stock clip that really shows `query`.

    Candidates come from Pixabay or Pexels; long-enough clips first. `choose(candidates)` looks at their
    thumbnails and returns the index of the clip that matches the scene, or None when none fits.
    Returns None when nothing suitable is found — the editor then shows a calm plain background
    instead of a wrong image.
    """
    cands = (_pixabay_candidates if provider == "pixabay" else _pexels_candidates)(query, api_key, used_ids, allow_nature)
    cands.sort(key=lambda c: (c["duration"] < min_seconds, -c["duration"]))
    cands = cands[:max_candidates]
    if not cands:
        return None
    if choose is None:
        pick = 0
    else:
        for c in cands:
            c["thumb_bytes"] = fetch_thumbnail(c["thumb"])
        cands = [c for c in cands if c.get("thumb_bytes")]
        pick = choose(cands) if cands else None
    if pick is None:
        return None
    chosen = cands[pick]
    _download(chosen["url"], out)
    used_ids.add(chosen["key"])
    return out
