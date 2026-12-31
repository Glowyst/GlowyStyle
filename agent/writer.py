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
        "First scene: the topic (e.g. '3 LAUNDRY TIPS'). Tip scenes: 'TIP n · ' + the action "
        "(e.g. 'TIP 1 · ONE LOAD A DAY', 'TIP 2 · FOLD DURING ONE SHOW'). "
        "Last scene: a short recap (e.g. 'TRY ONE TONIGHT'). Never vague slogans."))
    footage_query: str = Field(description="4-6 English words describing what the viewer must SEE in this step, e.g. 'woman applying concealer under eyes', 'woman brushing eyebrows mirror', 'hands folding towels', 'loading dishwasher kitchen'. Never nature or scenery.")


class ShortSpec(BaseModel):
    title: str = Field(description="YouTube title, max 70 characters, no hashtags.")
    description: str = Field(description="YouTube description, 2-4 short lines, warm and practical.")
    topic_label: str = Field(description="2-4 words, ALL CAPS, naming the Short's subject, shown small at the top the whole time, e.g. '3-MINUTE MAKEUP', 'EVENING RESET', 'LAUNDRY SYSTEM'.")
    hashtags: list[str] = Field(description="5-7 hashtags without the # sign, always including Shorts.")
    pinned_comment: str = Field(description="A question to pin as the first comment, to spark replies.")
    timer_seconds: int = Field(description="Countdown timer for a timed routine, e.g. 600 for a 10-minute reset. 0 for a tips Short without a timed routine (most Shorts).")
    scenes: list[Scene] = Field(description=(
        "5-7 scenes: 1 hook scene naming the problem and promising 3 tips; then the 3 tips (one scene per tip, "
        "or two scenes for a tip that needs it); then 1 closing scene that recaps and ends with the sign-off."))


def _read(rel: str) -> str:
    p = REPO / rel
    return p.read_text(encoding="utf-8") if p.exists() else ""


SYSTEM = f"""You are the producer of "5-Minute", an American YouTube channel for busy women:
look good, feel good and keep the house running — in minutes. You turn ideas into
YouTube Shorts made from calm stock footage with a warm voiceover. The creator is never on camera,
but stock footage may (and for makeup, skincare and hair steps should) show a model's face.

Every Short has the same format: TOP 3 TIPS YOU CAN USE TODAY, about running the house or family life.
- Hook: name a relatable problem in one line and promise 3 quick tips.
- Each tip is concrete and doable right now or tonight: what to do, in one or two short sentences,
  plus why it helps in a few words. No vague advice ("be organised"), no products to buy.
- Close: a one-line recap ("Pick one and try it tonight") and the sign-off.
- Title on YouTube: clear and specific, e.g. "3 Laundry Tips You Can Use Today".

Rules for every Short:
- 35-55 seconds of narration in total (about 90-140 spoken words). Never longer.
- The first scene is a hook that grabs attention in under 2 seconds.
- Sound upbeat, positive and encouraging, like a cheerful friend who is smiling while she talks.
  Light, happy energy; a natural exclamation now and then is welcome. No guilt, no perfection,
  no medical claims.
- Skincare or wellness tips are personal experience, never medical advice.
- Footage: every scene must SHOW the step being explained, so the viewer sees exactly what to do.
  Beauty steps (makeup, skincare, hair): a woman doing that exact step on her own face or hair,
  calm close-up, often at a mirror or in a bathroom — e.g. "woman applying concealer under eyes".
  Home and family steps: close-ups of hands doing the task in a home (kitchen, laundry, bedroom).
  Calm, slow, natural speed. NEVER nature, landscapes, scenery, animals, food prep with meat,
  time-lapses or busy fast footage. Write queries a stock video site will have.
- End with the channel sign-off or a pointer to the channel, in a few words.
- On-screen titles must tell the viewer what each scene is about (topic, then 'STEP n · action',
  then a recap). No vague or clever slogans — someone watching without sound must understand it.

Channel brand guide:
{_read("channel/brand-guide.md")}

Faceless guide:
{_read("channel/faceless-guide.md")}
"""


def write_spec(*, client: anthropic.Anthropic, model: str, effort: str,
               script_markdown: str | None = None, topic: str | None = None,
               avoid_titles: list[str] | None = None, pillar: str = "") -> ShortSpec:
    if script_markdown:
        task = ("Turn this existing script into a 'top 3 tips' Short in the format above. Use its best ideas, "
                "hook and tone; pick or merge them into exactly 3 tips.\n\n" + script_markdown)
    elif topic:
        task = f"Write a brand-new 'top 3 tips' Short about: {topic}"
    else:
        task = (f"Pick a fresh, useful topic about {pillar or 'one of the channel pillars'} and write a 'top 3 tips' Short about it. "
                "Do NOT repeat any of these existing titles:\n- " + "\n- ".join(avoid_titles or []))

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
    reason: str = Field(description="One short sentence.")


def _media_type(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:3] == b"GIF":
        return "image/gif"
    return "image/jpeg"


def pick_clip(*, client: anthropic.Anthropic, model: str, scene: Scene, candidates: list[dict]) -> int | None:
    """Look at stock-clip thumbnails and return the index of the one that really shows the scene (or None)."""
    import base64
    content: list[dict] = [{"type": "text", "text": (
        "You pick stock footage for a calm, warm YouTube Short for busy women.\n"
        f"Narration of this scene: \"{scene.voiceover}\"\n"
        f"What the viewer should see: {scene.footage_query}\n\n"
        "Below are numbered still frames from candidate clips. Choose the ONE that clearly shows this exact "
        "step (for makeup: a woman doing it on her face). Reject anything off-topic, odd, unappetising, "
        "messy, busy, outdoors or scenic, text-heavy, or that would feel out of place on a calm beauty and "
        "home channel. If none fits well, answer 0 — a plain background is better than a wrong image.")}]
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
    print(f"    clip pick: {choice.best} — {choice.reason}", flush=True)
    return choice.best - 1 if 1 <= choice.best <= len(candidates) else None
