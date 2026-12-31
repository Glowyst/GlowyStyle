"""Step 4 — edit everything into a vertical 1080x1920 Short with ffmpeg."""
from __future__ import annotations

import subprocess
import textwrap
from dataclasses import dataclass
from pathlib import Path

W, H, FPS = 1080, 1920, 30


@dataclass
class SceneMedia:
    voiceover: str
    on_screen_text: str
    audio: Path
    audio_seconds: float
    clip: Path | None  # None = plain brand-colour background
    silence_after: float = 0.0  # extra seconds of quiet (music only) after the narration
    countdown: float | None = None  # seconds left on this exercise's timer when the scene starts


def _hex(c: str) -> str:
    return "0x" + c.lstrip("#")


def _esc_path(p: Path) -> str:
    # Escape a path for use inside an ffmpeg filter option value.
    return str(p).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def _text_lines(text: str, width: int) -> list[str]:
    """Wrap into balanced lines (e.g. 'ONE PRODUCT, / TWO JOBS' instead of 'ONE PRODUCT, TWO / JOBS')."""
    if len(text) <= width:
        return [text] if text else []
    n = -(-len(text) // width)                      # number of lines needed
    target = -(-len(text) // n) + 2
    return textwrap.wrap(text, width=max(target, max(len(w) for w in text.split())), break_long_words=False)


def _caption_chunks(text: str, max_chars: int = 22) -> list[str]:
    chunks, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > max_chars:
            chunks.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def _drawtext(textfile: Path, *, font: str, size: int, color: str, x: str, y: str,
              enable: str | None = None, spacing: int = 0) -> str:
    # Thin text with a soft shadow instead of heavy boxes, so it sits *in* the image.
    opts = [f"fontfile='{font}'", f"textfile='{_esc_path(textfile)}'", "expansion=none",
            f"fontsize={size}", f"fontcolor={color}", f"x={x}", f"y={y}",
            "shadowcolor=black@0.45", "shadowx=2", "shadowy=3"]
    if spacing:
        opts.append(f"line_spacing={spacing}")
    if enable:
        opts.append(f"enable='{enable}'")
    return "drawtext=" + ":".join(opts)


def _average_color(clip: Path | None, fallback: str) -> tuple[int, int, int]:
    """The clip's average colour, used to tint the soft shading so it matches the image."""
    if clip:
        try:
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", "0.5", "-i", str(clip),
                                  "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 check=True, capture_output=True).stdout
            if len(raw) >= 3:
                return raw[0], raw[1], raw[2]
        except subprocess.CalledProcessError:
            pass
    c = fallback.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _shade_image(out: Path, rgb: tuple[int, int, int]) -> Path:
    """A transparent PNG that softly darkens the text areas (top and bottom) in a deep tint of the
    clip's own colour, so the thin text stays readable and still matches the image."""
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    boost = 1.0 + max(0.0, (lum - 110) / 145) * 0.45      # brighter footage → a bit more shading
    r, g, b = (int(v * 0.22) for v in rgb)
    top, bot = min(235, int(165 * boost)), min(240, int(185 * boost))
    alpha = (f"if(lt(Y,{H}*0.26),{top},"
             f"if(lt(Y,{H}*0.38),{top}*pow(1-(Y-{H}*0.26)/({H}*0.12),1.5),"
             f"if(gt(Y,{H}*0.72),{bot},"
             f"if(gt(Y,{H}*0.61),{bot}*pow((Y-{H}*0.61)/({H}*0.11),1.5),0))))")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=black:s={W}x{H},format=rgba",
                    "-vf", f"geq=r={r}:g={g}:b={b}:a='{alpha}'", "-frames:v", "1", str(out)], check=True)
    return out


def render_scene(scene: SceneMedia, out: Path, workdir: Path, idx: int, *, style: dict,
                 pause: float, timer_seconds: int, offset: float, total: float, topic: str = "") -> Path:
    font_title = style.get("font_title") or style.get("font")
    font_cap = style.get("font_caption") or style.get("font")
    coral = _hex(style["coral"])
    duration = scene.audio_seconds + pause + scene.silence_after
    speed = float(style.get("footage_speed", 1.0)) if scene.clip else 1.0
    base = ([f"setpts=PTS/{speed}"] if speed != 1.0 else []) + [
        f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}", f"fps={FPS}", "setsar=1"]
    shade = _shade_image(workdir / f"s{idx:02d}_shade.png", _average_color(scene.clip, style["espresso"]))
    filters = []

    def tf(name: str, text: str) -> Path:
        p = workdir / f"s{idx:02d}_{name}.txt"
        p.write_text(text, encoding="utf-8")
        return p

    # Brand tag (top left), thin and spaced out
    label = "5-MINUTE" + (f"   |   {topic.upper()}" if topic else "")
    filters.append(_drawtext(tf("brand", label), font=font_title, size=34,
                             color=_hex(style["cream"]), x="64", y="96"))

    # On-screen title (upper third): small step label ("STEP 1"), then the action in thin large
    # letters, with a fine coral line underneath
    text = scene.on_screen_text.upper().strip()
    kicker, main_text = "", text
    for sep in ("·", "•", ":", " - "):
        if sep in text:
            kicker, main_text = (part.strip() for part in text.split(sep, 1))
            break
    size = 88 if len(main_text) <= 16 else 76
    lines = _text_lines(main_text, 16 if size == 88 else 19)
    top = int(H * 0.19)
    if kicker:
        filters.append(_drawtext(tf("kicker", " ".join(kicker)), font=font_cap, size=36,
                                 color=_hex(style["cream"]), x="(w-tw)/2", y=f"{top - 62}"))
    step = int(size * 1.27)
    for n, line in enumerate(lines):
        filters.append(_drawtext(tf(f"title{n}", line), font=font_title, size=size, color="white",
                                 x="(w-tw)/2", y=f"{top + n * step}"))
    if lines:
        filters.append(f"drawbox=x={W // 2 - 70}:y={top + len(lines) * step + 22}:w=140:h=4:color={coral}@0.95:t=fill")

    # Captions (lower third), timed over the voiceover
    chunks = _caption_chunks(scene.voiceover, 24)
    total_chars = sum(len(c) for c in chunks) or 1
    t = 0.0
    for n, chunk in enumerate(chunks):
        d = scene.audio_seconds * len(chunk) / total_chars
        filters.append(_drawtext(tf(f"cap{n}", chunk), font=font_cap, size=62, color="white",
                                 x="(w-tw)/2", y=f"{int(H * 0.70)}",
                                 enable=f"between(t,{t:.3f},{t + d:.3f})"))
        t += d

    # Countdown timer (top right): thin digits with a fine coral line, maps the Short onto the routine
    if scene.countdown is not None:
        rem = rf"max(0\,{scene.countdown:.3f}-t)"
        text = rf"0\:%{{eif\:ceil({rem})\:d\:2}}"
        filters.append(f"drawtext=fontfile='{font_title}':text='{text}':fontsize=52:fontcolor=white:"
                       f"shadowcolor=black@0.45:shadowx=2:shadowy=3:x=w-tw-66:y=84")
        filters.append(f"drawbox=x={W - 66 - 110}:y=150:w=110:h=3:color={coral}@0.95:t=fill")
    elif style.get("show_timer", True) and timer_seconds > 0:
        rem = rf"max(0\,{timer_seconds}*(1-({offset:.3f}+t)/{total:.3f}))"
        text = rf"%{{eif\:trunc({rem}/60)\:d}}\:%{{eif\:mod(trunc({rem})\,60)\:d\:2}}"
        filters.append(f"drawtext=fontfile='{font_title}':text='{text}':fontsize=52:fontcolor=white:"
                       f"shadowcolor=black@0.45:shadowx=2:shadowy=3:x=w-tw-66:y=84")
        filters.append(f"drawbox=x={W - 66 - 110}:y=150:w=110:h=3:color={coral}@0.95:t=fill")

    script = workdir / f"s{idx:02d}_filter.txt"
    if style.get("crossfade"):
        base += [f"fade=t=in:st=0:d=0.8", f"fade=t=out:st={max(0.0, duration - 0.8):.3f}:d=0.8"]
    script.write_text(f"[0:v]{','.join(base)}[bg];[2:v]format=rgba[sh];[bg][sh]overlay=0:0,"
                      f"{','.join(filters)},format=yuv420p[v];[1:a]apad,aresample=44100[a]", encoding="utf-8")

    if scene.clip:
        video_in = ["-stream_loop", "-1", "-i", str(scene.clip)]
    else:
        video_in = ["-f", "lavfi", "-i", f"color=c={_hex(style['espresso'])}:s={W}x{H}:r={FPS}"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *video_in, "-i", str(scene.audio),
                    "-loop", "1", "-i", str(shade),
                    "-filter_complex_script", str(script), "-map", "[v]", "-map", "[a]",
                    "-t", f"{duration:.3f}", "-r", str(FPS),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-ac", "2", str(out)], check=True)
    return out


def render_short(scenes: list[SceneMedia], out: Path, workdir: Path, *, style: dict, pause: float,
                 timer_seconds: int, music: Path | None = None, music_volume: float = 0.08,
                 topic: str = "") -> Path:
    total = sum(s.audio_seconds + pause + s.silence_after for s in scenes)
    parts, offset = [], 0.0
    for i, scene in enumerate(scenes):
        parts.append(render_scene(scene, workdir / f"scene{i:02d}.mp4", workdir, i, style=style, pause=pause,
                                  timer_seconds=timer_seconds, offset=offset, total=total, topic=topic))
        offset += scene.audio_seconds + pause + scene.silence_after

    listing = workdir / "concat.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    joined = workdir / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-c", "copy", str(joined)], check=True)

    if music and music.exists():
        # Music under the voice: it dips a little while she speaks and comes back up in the silences.
        graph = (f"[1:a]volume={music_volume},aformat=channel_layouts=stereo[m0];"
                 "[0:a]asplit[v1][v2];"
                 "[m0][v2]sidechaincompress=threshold=0.05:ratio=3:attack=150:release=1200[m];"
                 "[v1][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                 "afade=t=out:st={:.2f}:d=2[a]".format(max(0.0, total - 2)))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-stream_loop", "-1",
                        "-i", str(music), "-filter_complex", graph,
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                        str(out)], check=True)
    else:
        joined.replace(out)
    return out
