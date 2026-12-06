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


def _hex(c: str) -> str:
    return "0x" + c.lstrip("#")


def _esc_path(p: Path) -> str:
    # Escape a path for use inside an ffmpeg filter option value.
    return str(p).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def _text_lines(text: str, width: int) -> list[str]:
    return textwrap.wrap(text, width=width, break_long_words=False) or []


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
              box: str | None = None, enable: str | None = None) -> str:
    opts = [f"fontfile='{font}'", f"textfile='{_esc_path(textfile)}'", "expansion=none",
            f"fontsize={size}", f"fontcolor={color}", f"x={x}", f"y={y}"]
    if box:
        opts += ["box=1", f"boxcolor={box}", "boxborderw=22"]
    else:
        opts += ["borderw=4", "bordercolor=black@0.55"]
    if enable:
        opts.append(f"enable='{enable}'")
    return "drawtext=" + ":".join(opts)


def render_scene(scene: SceneMedia, out: Path, workdir: Path, idx: int, *, style: dict,
                 pause: float, timer_seconds: int, offset: float, total: float) -> Path:
    font = style["font"]
    duration = scene.audio_seconds + pause
    filters = [f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}",
               f"fps={FPS}", "setsar=1", "format=yuv420p"]

    def tf(name: str, text: str) -> Path:
        p = workdir / f"s{idx:02d}_{name}.txt"
        p.write_text(text, encoding="utf-8")
        return p

    # Brand tag (top left)
    filters.append(_drawtext(tf("brand", "5-MINUTE"), font=font, size=40, color=_hex(style["cream"]),
                             x="60", y="90"))

    # Big on-screen text (upper third), one centred line at a time
    for n, line in enumerate(_text_lines(scene.on_screen_text.upper(), 16)):
        filters.append(_drawtext(tf(f"title{n}", line), font=font, size=84, color="white",
                                 x="(w-tw)/2", y=f"{int(H * 0.20) + n * 125}",
                                 box=f"{_hex(style['coral'])}@0.92"))

    # Word-by-word style captions (lower third), timed over the voiceover
    chunks = _caption_chunks(scene.voiceover)
    total_chars = sum(len(c) for c in chunks) or 1
    t = 0.0
    for n, chunk in enumerate(chunks):
        d = scene.audio_seconds * len(chunk) / total_chars
        filters.append(_drawtext(tf(f"cap{n}", chunk), font=font, size=66, color="white",
                                 x="(w-tw)/2", y=f"{int(H * 0.68)}",
                                 box=f"{_hex(style['espresso'])}@0.70",
                                 enable=f"between(t,{t:.3f},{t + d:.3f})"))
        t += d

    # Countdown timer (top right): maps the Short's length onto the routine's length
    if style.get("show_timer", True) and timer_seconds > 0:
        rem = rf"max(0\,{timer_seconds}*(1-({offset:.3f}+t)/{total:.3f}))"
        text = rf"%{{eif\:trunc({rem}/60)\:d}}\:%{{eif\:mod(trunc({rem})\,60)\:d\:2}}"
        filters.append(
            f"drawtext=fontfile='{font}':text='{text}':fontsize=54:fontcolor=white:"
            f"box=1:boxcolor={_hex(style['coral'])}:boxborderw=18:x=w-tw-70:y=82")

    script = workdir / f"s{idx:02d}_filter.txt"
    script.write_text(f"[0:v]{','.join(filters)}[v];[1:a]apad,aresample=44100[a]", encoding="utf-8")

    if scene.clip:
        video_in = ["-stream_loop", "-1", "-i", str(scene.clip)]
    else:
        video_in = ["-f", "lavfi", "-i", f"color=c={_hex(style['cream'])}:s={W}x{H}:r={FPS}"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *video_in, "-i", str(scene.audio),
                    "-filter_complex_script", str(script), "-map", "[v]", "-map", "[a]",
                    "-t", f"{duration:.3f}", "-r", str(FPS),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-ac", "2", str(out)], check=True)
    return out


def render_short(scenes: list[SceneMedia], out: Path, workdir: Path, *, style: dict, pause: float,
                 timer_seconds: int, music: Path | None = None, music_volume: float = 0.08) -> Path:
    total = sum(s.audio_seconds + pause for s in scenes)
    parts, offset = [], 0.0
    for i, scene in enumerate(scenes):
        parts.append(render_scene(scene, workdir / f"scene{i:02d}.mp4", workdir, i, style=style, pause=pause,
                                  timer_seconds=timer_seconds, offset=offset, total=total))
        offset += scene.audio_seconds + pause

    listing = workdir / "concat.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    joined = workdir / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-c", "copy", str(joined)], check=True)

    if music and music.exists():
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-stream_loop", "-1",
                        "-i", str(music), "-filter_complex",
                        f"[1:a]volume={music_volume}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]",
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                        str(out)], check=True)
    else:
        joined.replace(out)
    return out
