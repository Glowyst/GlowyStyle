"""Step 1 — turn a script (or a topic) into a scene-by-scene plan with Claude."""
from __future__ import annotations

from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

REPO = Path(__file__).resolve().parent.parent


class Scene(BaseModel):
    voiceover: str = Field(description="What the narrator says in this scene. 1-2 short spoken sentences, American English.")
    on_screen_text: str = Field(description="Big text shown on screen, max 6 words, ALL CAPS. Empty string if none.")
    footage_query: str = Field(description="3-5 English words describing the exact action of this step, filmed calmly indoors at home, e.g. 'hands folding towels', 'hands applying concealer', 'loading dishwasher'. Never nature, scenery or faces.")


class ShortSpec(BaseModel):
    title: str = Field(description="YouTube title, max 70 characters, no hashtags.")
    description: str = Field(description="YouTube description, 2-4 short lines, warm and practical.")
    hashtags: list[str] = Field(description="5-7 hashtags without the # sign, always including Shorts.")
    pinned_comment: str = Field(description="A question to pin as the first comment, to spark replies.")
    timer_seconds: int = Field(description="Number shown on the countdown timer for the routine, e.g. 180 for a 3-minute routine. 0 if the Short is not about a timed task.")
    scenes: list[Scene] = Field(description="5-8 scenes. The first scene is the hook. The last scene ends with the sign-off.")


def _read(rel: str) -> str:
    p = REPO / rel
    return p.read_text(encoding="utf-8") if p.exists() else ""


SYSTEM = f"""You are the producer of "5-Minute", an American YouTube channel for busy women:
look good, feel good and keep the house running — in minutes. You turn ideas into
FACELESS YouTube Shorts: hands, rooms, objects and food on screen, with a warm voiceover.

Rules for every Short:
- 35-55 seconds of narration in total (about 90-140 spoken words). Never longer.
- The first scene is a hook that grabs attention in under 2 seconds.
- Sound upbeat, positive and encouraging, like a cheerful friend who is smiling while she talks.
  Light, happy energy; a natural exclamation now and then is welcome. No guilt, no perfection,
  no medical claims.
- Skincare or wellness tips are personal experience, never medical advice.
- Footage: every scene must SHOW the step being explained, so the viewer sees what to do —
  close-ups of hands doing the action, in a home (kitchen, bathroom, bedroom, laundry, living room).
  Calm and slow, not busy. NEVER nature, landscapes, outdoor scenery, plants, flowers, sky, water
  or animals, and never faces. Write queries a stock video site will have.
- End with the channel sign-off or a pointer to the channel, in a few words.

Channel brand guide:
{_read("channel/brand-guide.md")}

Faceless guide:
{_read("channel/faceless-guide.md")}
"""


def write_spec(*, client: anthropic.Anthropic, model: str, effort: str,
               script_markdown: str | None = None, topic: str | None = None,
               avoid_titles: list[str] | None = None) -> ShortSpec:
    if script_markdown:
        task = ("Turn this existing script into a faceless Short. Keep its hook, tips and tone, "
                "use its 'Faceless version' section where present, and keep the title close to the original.\n\n"
                + script_markdown)
    elif topic:
        task = f"Write a brand-new faceless Short about: {topic}"
    else:
        task = ("Pick a fresh, useful topic that fits the channel's three pillars and write a faceless Short about it. "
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
