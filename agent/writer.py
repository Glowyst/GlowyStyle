"""Step 1 — turn a script (or a topic) into a scene-by-scene plan with Claude."""
from __future__ import annotations

from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

REPO = Path(__file__).resolve().parent.parent


class Scene(BaseModel):
    voiceover: str = Field(description="What the narrator says in this scene. 1-2 short spoken sentences, American English.")
    on_screen_text: str = Field(description=(
        "Title shown at the top during this scene, ALL CAPS, max 6 words, saying concretely what happens in it. "
        "Follow the title rules of the Short's format. Never vague slogans."))
    footage_query: str = Field(description="4-6 English words describing what the viewer must SEE in this scene, following the footage rules of the Short's format, e.g. 'hands folding towels', 'loading dishwasher kitchen', 'slow waves on quiet beach'.")
    silence_after: float = Field(default=0.0, description="Seconds of silence (music only) after this scene's narration. 0 for tips Shorts. Refreshing exercises: 2-6 seconds after breathing cues and movement instructions, so the viewer can do it along.")
    shows_problem: bool = Field(default=False, description="True for the opening question scene(s) of a tips Short, which show the everyday PROBLEM (e.g. a laundry mountain, a cluttered counter, a hectic morning). False for every other scene.")
    exercise: str = Field(default="", description="Refreshing exercises only: the name of the exercise this scene belongs to (same for all its scenes), e.g. 'Box Breathing'. Empty for intro, close and tips Shorts.")


class ShortSpec(BaseModel):
    problem: str = Field(default="", description="Tips Shorts: the one everyday problem this Short solves, in a few words (e.g. 'kitchen chaos every evening'). Empty for other formats.")
    title: str = Field(description="YouTube title, max 70 characters, no hashtags.")
    description: str = Field(description="YouTube description, 2-4 short lines, warm and practical.")
    topic_label: str = Field(description="2-4 words, ALL CAPS, naming the Short's subject, shown small at the top the whole time, e.g. '3-MINUTE MAKEUP', 'EVENING RESET', 'LAUNDRY SYSTEM'.")
    hashtags: list[str] = Field(description="5-7 hashtags without the # sign, always including Shorts.")
    pinned_comment: str = Field(description="A question to pin as the first comment, to spark replies.")
    timer_seconds: int = Field(description="Countdown timer for a timed routine, e.g. 600 for a 10-minute reset. 0 for a tips Short without a timed routine (most Shorts).")
    scenes: list[Scene] = Field(description="The scenes, structured as the Short's format describes.")


def _read(rel: str) -> str:
    p = REPO / rel
    return p.read_text(encoding="utf-8") if p.exists() else ""


SYSTEM = f"""You are the producer of "5-Minute", an American YouTube channel for busy women:
look good, feel good and keep the house running — in minutes. You turn ideas into
YouTube Shorts made from calm stock footage with a warm voiceover. The creator is never on camera,
but stock footage may (and for makeup, skincare and hair steps should) show a model's face.

Each request names the FORMAT of the Short. Follow that format's rules exactly.

Rules for every Short:
- No guilt, no perfection, no medical claims. Wellness is personal experience, never medical advice.
- Write footage queries a stock video site will actually have.
- On-screen titles must tell the viewer what each scene is about; someone watching without sound
  must understand it. No vague or clever slogans.

Channel brand guide:
{_read("channel/brand-guide.md")}

Faceless guide:
{_read("channel/faceless-guide.md")}
"""


FORMATS = {
    "tips": """FORMAT: A QUESTION, THEN 3 TIPS THAT SOLVE IT (running the house or family life).
- First decide the ONE everyday problem this Short solves. Everything in the Short is about that
  problem: the opening question names it, and all 3 tips directly solve it. Check this before you
  answer: if a tip does not clearly answer the question, replace the tip.
- 6-8 scenes, 40-60 seconds of narration in total (about 100-150 spoken words). Never longer.
- Scene 1, THE QUESTION (shows_problem = true): ask the viewer a relatable yes-question about the
  problem, warm and light, e.g. "Do you also have chaos in your kitchen every night?",
  "Are you always rushing to get the kids ready for school on time?",
  "Does your laundry pile never, ever end?". Optionally one more short problem scene
  (shows_problem = true) that makes it recognisable.
- Then ONE short turning-point line: "Here are 3 tips that fix it." (or similar, linked to the question).
- THEN THE 3 TIPS (one scene each, or two for a tip that needs it). Each tip answers the question,
  is concrete and doable right now or tonight: what to do in one or two short sentences, plus why it
  helps in a few words. No vague advice, no products to buy.
- Last scene: a one-line recap that returns to the question ("No more kitchen chaos — pick one tip
  and try it tonight.") and the channel sign-off.
- Voice: upbeat, positive and encouraging, like a cheerful friend smiling while she talks.
- silence_after: 0 for every scene.
- Titles: scene 1 shows the question short, ALL CAPS, ending with '?' ('CHAOS IN YOUR KITCHEN?',
  'ALWAYS RUSHING IN THE MORNING?'); then 'TIP n · action' ('TIP 1 · PACK BAGS THE NIGHT BEFORE');
  last scene a recap ('NO MORE MORNING RUSH'). timer_seconds: only for a timed routine, else 0.
- YouTube title: the question or the fix, e.g. "Always Rushing in the Morning? 3 Tips for Calm School Mornings".
- Footage: question scenes show the problem itself, indoors at home (a cluttered kitchen, a pile of
  laundry, a hectic school morning — relatable, never dirty or gross). Tip scenes SHOW the tip being
  done — close-ups of hands doing the task in a home. Calm, natural speed. NEVER nature, scenery,
  animals, meat, time-lapses or busy fast footage.""",
    "relax": """FORMAT: REFRESHING EXERCISES — 3 named relaxation exercises of 30 seconds each, for a busy mom.
- Scene 1 (exercise ""): a soft one-line intro naming the 3 exercises ("Three exercises, thirty seconds
  each: box breathing, shoulder rolls and a jaw release.").
- Then exactly 3 exercises. Each one has a real, recognisable NAME (e.g. Box Breathing, 4-7-8 Breathing,
  Shoulder Rolls, Neck Side Stretch, Jaw Release, Palm Eye Rest, Butterfly Hug, Hand Shake-Out,
  Seated Spinal Twist, Wrist Circles, Progressive Muscle Squeeze, Physiological Sigh, Ear Massage,
  Chest Opener, Gentle Forward Fold). Pick exercises that fit the topic and work sitting or standing,
  without equipment.
- Each exercise is 2-4 scenes that share the same `exercise` name. Together they fill 30 seconds:
  about 35-55 spoken words plus silences (silence_after) in which the viewer does the movement or
  breathes along. Explain clearly what to do and count where useful ("in... two... three... four").
- Last scene (exercise ""): a short calm close ("Notice how you feel.") and a soft sign-off.
- Voice: soft, slow, warm and relaxed. Calm, never salesy. No exclamation marks. Use "..." for pauses.
- silence_after: 2-6 seconds after a breathing cue or movement instruction, 0-1 elsewhere.
- Titles: first scene the topic ('3 REFRESHING EXERCISES'); exercise scenes
  'EXERCISE n · NAME' ('EXERCISE 1 · BOX BREATHING'); close 'NOTICE HOW YOU FEEL'. timer_seconds: 0
  (the editor shows a 30-second countdown per exercise itself).
- YouTube title: name the exercises or the benefit, e.g. "3 Refreshing Exercises for Tense Shoulders (30 sec each)".
- Footage: for a movement exercise, a woman calmly doing that movement (e.g. "woman shoulder rolls
  relaxing", "woman neck stretch sitting"); for a breathing exercise or the intro/close, slow calm
  nature (soft waves, sunlight through trees, mist over a lake, rain on leaves). No time-lapses,
  no drone flights, no busy scenes.""",
}


def write_spec(*, client: anthropic.Anthropic, model: str, effort: str,
               script_markdown: str | None = None, topic: str | None = None,
               avoid_titles: list[str] | None = None, pillar: str = "", fmt: str = "tips",
               avoid_exercises: list[str] | None = None) -> ShortSpec:
    rules = FORMATS[fmt]
    if script_markdown:
        task = ("Turn this existing script into a Short in this format. Use its best ideas, hook and tone"
                + ("; pick or merge them into exactly 3 tips" if fmt == "tips" else "") + ".\n\n" + script_markdown)
    elif topic:
        task = f"Write a brand-new Short in this format about: {topic}"
    else:
        task = (f"Pick a fresh, useful topic about {pillar or 'one of the channel pillars'} and write a Short "
                "in this format. Do NOT repeat any of these existing titles:\n- " + "\n- ".join(avoid_titles or []))
    if fmt == "relax" and avoid_exercises:
        task += ("\n\nKeep every Short fresh: do NOT use these exercises, they were in recent Shorts:\n- "
                 + "\n- ".join(avoid_exercises))
    task = rules + "\n\n" + task

    response = client.beta.messages.parse(
        model=model,
        max_tokens=16000,
        # If a request is ever declined by a safety check, the API retries it on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": effort},
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": task}],
        output_format=ShortSpec,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined to write this Short — try another topic.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise RuntimeError(f"Claude did not return a complete plan (stop_reason={response.stop_reason}).")
    return response.parsed_output


class ClipChoice(BaseModel):
    best: int = Field(description="Number of the image that best shows the scene, or 0 if none of them fits well.")
    score: int = Field(description="How well the chosen image fits, 0-10. 10 = shows exactly this, 7 = clearly right, 5 or lower = only vaguely related.")
    reason: str = Field(description="One short sentence.")


MIN_CLIP_SCORE = 7


def _media_type(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:3] == b"GIF":
        return "image/gif"
    return "image/jpeg"


def pick_clip(*, client: anthropic.Anthropic, model: str, scene: Scene, candidates: list[dict],
              fmt: str = "tips") -> int | None:
    """Look at stock-clip thumbnails and return the index of the one that really shows the scene (or None)."""
    import base64
    content: list[dict] = [{"type": "text", "text": (
        "You pick stock footage for a calm, warm YouTube Short for busy women.\n"
        f"Narration of this scene: \"{scene.voiceover}\"\n"
        f"What the viewer should see: {scene.footage_query}\n\n"
        + ("Below are numbered still frames from candidate clips for a calm RELAXATION EXERCISE. If the wanted "
           "image is a person doing a movement, choose the clip that clearly shows that movement, calm and "
           "pleasant. If it is nature, choose the most peaceful, slow, beautiful scene. Reject anything busy, "
           "gloomy, sporty/intense workouts, text, vehicles, or anything unsettling. "
           if fmt == "relax" else
           ("Below are numbered still frames from candidate clips for the OPENING of the Short, which shows the "
            "everyday PROBLEM. Choose the ONE that clearly and recognisably shows this problem at home (a "
            "relatable mess, pile or rush is good here; nothing dirty, gross, dangerous or outdoors). "
            if scene.shows_problem else
           "Below are numbered still frames from candidate clips. Choose the ONE that clearly shows this exact "
           "step (for makeup: a woman doing it on her face). Reject anything off-topic, odd, unappetising, "
           "messy, busy, outdoors or scenic, text-heavy, or that would feel out of place on a calm beauty and "
           "home channel. "))
        + "Be strict and critical: a viewer must instantly see that the image matches what is said. "
          "Reject clips that are only vaguely related, show a different task, a different room, or look "
          "staged, odd, dated or low quality. If none fits well, answer 0 — a calm plain background is "
          "much better than a wrong image.")}]
    for i, c in enumerate(candidates, start=1):
        content.append({"type": "text", "text": f"Image {i}:"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": _media_type(c["thumb_bytes"]),
                                                    "data": base64.b64encode(c["thumb_bytes"]).decode()}})
    response = client.beta.messages.parse(
        model=model,
        max_tokens=2000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": content}],
        output_format=ClipChoice,
    )
    choice = response.parsed_output
    if response.stop_reason == "refusal" or choice is None:
        return None
    print(f"    clip pick: {choice.best} (score {choice.score}) — {choice.reason}", flush=True)
    if choice.score < MIN_CLIP_SCORE:
        return None
    return choice.best - 1 if 1 <= choice.best <= len(candidates) else None
