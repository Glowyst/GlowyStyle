"""5-Minute Shorts agent — makes faceless Shorts and uploads them to YouTube as private videos.

Usage:
  python agent/main.py                 # normal run (needs API keys, see agent/README.md)
  python agent/main.py --count 1       # make just one Short
  python agent/main.py --no-upload     # make the videos but don't upload them
  python agent/main.py --test          # demo run without any API keys (silent, plain background)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import os
import re
import sys
import traceback
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor import SceneMedia, render_short  # noqa: E402
from media import audio_duration, find_footage, make_calm_music, make_silence, make_voiceover, prepare_music  # noqa: E402
from writer import Scene, ShortSpec  # noqa: E402

AGENT = Path(__file__).resolve().parent
REPO = AGENT.parent
STATE = AGENT / "state.json"
HISTORY = AGENT / "history"
OUTPUT = AGENT / "output"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "short"


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {"done": []}


PILLARS = {
    "house": "running the house (cleaning, laundry, cooking, organizing)",
    "family": "family life with kids (routines, games, calm parenting)",
    "beauty": "quick beauty (makeup, skincare, hair)",
    "mind": "feeling good (mental load, small self-care rituals)",
    "relax": "refreshing relaxation exercises (breathing, gentle stretches, tension release)",
}
FORMAT_OF = {"relax": "relax"}  # every other group uses the "tips" format


def fit_exercises(scenes: list[SceneMedia], names: list[str], seconds: float, pause: float) -> None:
    """Make every named exercise last exactly `seconds` (extra quiet at its end) and give it a countdown."""
    i = 0
    while i < len(scenes):
        name = names[i]
        if not name:
            i += 1
            continue
        j = i
        while j < len(scenes) and names[j] == name:
            j += 1
        group = scenes[i:j]
        used = sum(s.audio_seconds + pause + s.silence_after for s in group)
        if used < seconds:
            group[-1].silence_after += seconds - used
        else:
            print(f"  note: '{name}' runs {used:.0f}s (longer than {seconds:.0f}s)", flush=True)
        left = max(seconds, used)
        for s in group:
            s.countdown = left
            left -= s.audio_seconds + pause + s.silence_after
        i = j


def next_jobs(state: dict, count: int, make_now: list[str]) -> list[dict]:
    """Next Shorts to make: alternates between the enabled pillars, top to bottom within each."""
    done = {d["id"] for d in state["done"]}
    groups = yaml.safe_load((AGENT / "topics.yaml").read_text(encoding="utf-8")) or {}
    queues: dict[str, list[dict]] = {}
    for pillar in make_now:
        q = []
        for item in groups.get(pillar) or []:
            if isinstance(item, dict) and item.get("script"):
                md = REPO / "shorts" / f"{item['script']}.md"
                job = {"id": f"short:{md.stem}", "script": md.read_text(encoding="utf-8")} if md.exists() else None
            else:
                job = {"id": f"topic:{item}", "topic": str(item)}
            if job and job["id"] not in done:
                q.append({**job, "pillar": pillar})
        queues[pillar] = q
    jobs, n, turn = [], 0, 0
    while len(jobs) < count and make_now:
        pillar = make_now[turn % len(make_now)]
        turn += 1
        if queues[pillar]:
            jobs.append(queues[pillar].pop(0))
        else:
            n += 1
            jobs.append({"id": f"auto:{pillar}:{dt.date.today().isoformat()}-{n}", "pillar": pillar})
    return jobs


def test_spec() -> ShortSpec:
    return ShortSpec(
        title="TEST — The 10-minute evening reset that saves your morning",
        description="Test video made by the 5-Minute agent in test mode.",
        hashtags=["Shorts", "EveningReset", "MomHacks"],
        pinned_comment="Which step would save YOUR morning the most?",
        topic_label="EVENING RESET",
        timer_seconds=600,
        scenes=[
            Scene(voiceover="This mess is tomorrow-me's problem. Unless I give it ten minutes.",
                  on_screen_text="CHAOS IN YOUR KITCHEN?", footage_query="messy kitchen", shows_problem=True),
            Scene(voiceover="Minutes one to three: dishwasher running, counters wiped. Not perfect. Clear.",
                  on_screen_text="TIP 1 · DISHES AND COUNTERS", footage_query="wiping kitchen counter"),
            Scene(voiceover="Ten minutes tonight, a calm morning tomorrow. Future-you says thanks.",
                  on_screen_text="DONE IN 10 MINUTES", footage_query="calm kitchen morning"),
        ],
    )


def require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Missing setting: {name}. See agent/README.md, step 'Sleutels toevoegen'.")
    return value


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int)
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--test", action="store_true", help="demo run without API keys")
    args = ap.parse_args()

    cfg = yaml.safe_load((AGENT / "config.yaml").read_text(encoding="utf-8"))
    count = args.count or int(cfg.get("shorts_per_run", 3))
    state = load_state()
    OUTPUT.mkdir(exist_ok=True)
    HISTORY.mkdir(exist_ok=True)

    yt_keys = {k: os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")}
    upload = not (args.test or args.no_upload) and all(yt_keys.values())

    if args.test:
        jobs, client = [{"id": "test"}], None
    else:
        import anthropic
        require("ANTHROPIC_API_KEY")
        eleven_key, voice_id = require("ELEVENLABS_API_KEY"), require("ELEVENLABS_VOICE_ID")
        calm_voice_id = os.environ.get("ELEVENLABS_MEDITATION_VOICE_ID", "").strip() or voice_id
        # Stock footage: Pixabay (preferred) or Pexels — whichever key is set.
        if os.environ.get("PIXABAY_API_KEY", "").strip():
            stock_provider, stock_key = "pixabay", os.environ["PIXABAY_API_KEY"].strip()
        elif os.environ.get("PEXELS_API_KEY", "").strip():
            stock_provider, stock_key = "pexels", os.environ["PEXELS_API_KEY"].strip()
        else:
            sys.exit("Missing setting: PIXABAY_API_KEY (or PEXELS_API_KEY). See agent/README.md.")
        client = anthropic.Anthropic()
        jobs = next_jobs(state, count, list(cfg.get("make_now") or ["house", "family"]))

    report = [f"# 5-Minute agent — {dt.date.today().isoformat()}", ""]
    if not upload and not args.test:
        report += ["> ⚠️ Not uploaded to YouTube (YouTube keys missing or --no-upload). "
                   "Download the videos from the *Artifacts* of this run.", ""]
    made = 0

    for job in jobs:
        try:
            print(f"\n=== {job['id']} ===", flush=True)
            fmt = FORMAT_OF.get(job.get("pillar", ""), "tips")
            med = cfg.get("relax") or {}
            voice_cfg = {**cfg["voice"], **(med.get("voice") or {})} if fmt == "relax" else cfg["voice"]
            style_cfg = {**cfg["style"], **(med.get("style") or {})} if fmt == "relax" else cfg["style"]
            # 1. Script → scene plan
            if args.test:
                spec = test_spec()
            else:
                from writer import write_spec
                avoid = [d.get("title", "") for d in state["done"]]
                spec = write_spec(client=client, model=cfg["claude"]["model"], effort=cfg["claude"]["effort"],
                                  script_markdown=job.get("script"), topic=job.get("topic"), avoid_titles=avoid,
                                  pillar=PILLARS.get(job.get("pillar", ""), ""), fmt=fmt,
                                  avoid_exercises=[x for d in state["done"][-12:] for x in d.get("exercises", [])])
            print(f"Title: {spec.title}", flush=True)

            work = OUTPUT / f"{dt.date.today().isoformat()}-{slugify(spec.title)}"
            work.mkdir(parents=True, exist_ok=True)
            (work / "spec.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")

            # 2 + 3. Voice and footage per scene
            scenes, used = [], set()
            for i, sc in enumerate(spec.scenes):
                audio = work / f"vo{i:02d}.mp3"
                if args.test:
                    make_silence(sc.voiceover, audio)
                else:
                    make_voiceover(sc.voiceover, audio, api_key=eleven_key,
                                   voice_id=calm_voice_id if fmt == "relax" else voice_id, cfg=voice_cfg)
                secs = audio_duration(audio)
                clip = None
                if not args.test:
                    from writer import pick_clip
                    clip = find_footage(sc.footage_query, secs, work / f"clip{i:02d}.mp4",
                                        provider=stock_provider, api_key=stock_key, used_ids=used,
                                        allow_nature=(fmt == "relax"),
                                        choose=lambda cands, sc=sc: pick_clip(client=client, model=cfg["claude"]["model"],
                                                                              scene=sc, candidates=cands, fmt=fmt))
                    print(f"  scene {i + 1}: {'clip' if clip else 'no good clip → plain background'}", flush=True)
                silence = min(8.0, max(0.0, float(sc.silence_after or 0))) if fmt == "relax" else 0.0
                scenes.append(SceneMedia(sc.voiceover, sc.on_screen_text, audio, secs, clip, silence))
            if fmt == "relax":
                fit_exercises(scenes, [sc.exercise for sc in spec.scenes],
                              float(med.get("seconds_per_exercise", 30)), float(voice_cfg.get("pause_after_scene", 0.25)))

            # 4. Edit
            pause = float(voice_cfg.get("pause_after_scene", 0.25))
            music_path, music_volume = None, float(cfg["style"].get("music_volume", 0.08))
            if fmt == "relax":
                folder = REPO / (med.get("music_folder") or "agent/music/relax")
                tracks = sorted(p for p in folder.glob("*") if p.suffix.lower() in {".mp3", ".m4a", ".wav"}) \
                    if folder.is_dir() else []
                total = sum(s.audio_seconds + pause + s.silence_after for s in scenes)
                source = random.choice(tracks) if tracks else make_calm_music(total + 1, work / "pad.mp3")
                print(f"  music: {source.name}", flush=True)
                music_path = prepare_music(source, total + 1, work / "music.mp3",
                                           loudness=float(med.get("music_loudness", -30)))
                music_volume = 1.0
            elif cfg["style"].get("music_file"):
                music_path = REPO / cfg["style"]["music_file"]
            final = render_short(scenes, work / "final.mp4", work, style=style_cfg, pause=pause,
                                 timer_seconds=spec.timer_seconds, music=music_path,
                                 music_volume=music_volume, topic=spec.topic_label)
            length = audio_duration(final)
            print(f"Video: {final} ({length:.1f}s)", flush=True)

            # 5. Upload (private)
            tags = [h.lstrip("#") for h in spec.hashtags]
            description = (spec.description + "\n\n" + " ".join(f"#{t}" for t in tags)
                           + ("" if args.test else
                              f"\n\nStock footage: {'Pixabay' if stock_provider == 'pixabay' else 'Pexels'}"))
            (work / "upload.txt").write_text(
                "COPY THESE INTO THE YOUTUBE APP\n\n"
                f"TITLE:\n{spec.title}\n\n"
                f"DESCRIPTION:\n{description}\n\n"
                f"PINNED COMMENT (post after publishing):\n{spec.pinned_comment}\n\n"
                "SETTINGS:\n- Audience: No, it's not made for kids\n"
                f"- Altered or synthetic content: {'Yes (AI voice)' if cfg['youtube'].get('synthetic_media', True) else 'No'}\n",
                encoding="utf-8")
            video_id = None
            if upload:
                from uploader import upload_private
                video_id = upload_private(final, title=spec.title, description=description, tags=tags,
                                          yt_cfg=cfg["youtube"], client_id=yt_keys["YT_CLIENT_ID"],
                                          client_secret=yt_keys["YT_CLIENT_SECRET"],
                                          refresh_token=yt_keys["YT_REFRESH_TOKEN"])
                print(f"Uploaded (private): https://youtu.be/{video_id}", flush=True)

            made += 1
            report += [f"## {spec.title}", "",
                       f"- Length: {length:.0f} sec",
                       f"- YouTube (private): https://studio.youtube.com/video/{video_id}/edit" if video_id
                       else "- YouTube: not uploaded — see Artifacts",
                       f"- Pinned comment to post after publishing: *{spec.pinned_comment}*", ""]
            if not args.test:
                entry = {"id": job["id"], "title": spec.title, "date": dt.date.today().isoformat(),
                         "video_id": video_id}
                if fmt == "relax":
                    entry["exercises"] = list(dict.fromkeys(sc.exercise for sc in spec.scenes if sc.exercise))
                state["done"].append(entry)
                STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
                (HISTORY / f"{work.name}.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")
        except Exception as exc:  # keep going with the next Short
            traceback.print_exc()
            report += [f"## ❌ {job['id']}", "", f"Failed: `{exc}`", ""]

    report += ["---", "**Next step:** open YouTube Studio → Content, watch each private Short, "
               "then set it to Public or schedule it (Mon / Wed / Fri)."]
    text = "\n".join(report)
    (OUTPUT / "report.md").write_text(text, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    print("\n" + text)
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
