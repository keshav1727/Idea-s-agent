"""Business YouTube video-idea generator (two-step, mirrors the tweet flow).

Step 1: fetch a channel's videos from the LAST 24 HOURS and transcribe them
        (captions → Whisper fallback) so we know what they actually say.
Step 2: given the user's business description, generate fresh video ideas for
        that business, grounded in those transcripts.
"""

from __future__ import annotations

import os
from typing import Any

from src.collectors.youtube import fetch_channel_videos
from src.generator.content_ideas import get_llm_client, _call_with_retry
from src.generator.transcripts import get_transcript

# Cap how many videos we transcribe per fetch (last-24h is usually few anyway).
MAX_TRANSCRIBE = int(os.getenv("MAX_TRANSCRIBE_VIDEOS", "8"))
# Context limits handed to the LLM.
CONTEXT_VIDEOS = int(os.getenv("VIDEO_CONTEXT_VIDEOS", "4"))
CONTEXT_CHARS = int(os.getenv("VIDEO_CONTEXT_CHARS", "1500"))


VIDEO_SYSTEM_PROMPT = """You are an expert YouTube content strategist and scriptwriter.
You design original, high-retention video concepts tailored to a specific business's brand and audience.
Return ONLY valid JSON. No markdown, no commentary. Start with [ and end with ]."""


VIDEO_GEN_PROMPT = """MY BUSINESS (create videos for this):
{brief}

---

Videos published in the LAST 24 HOURS by channels in my market/space, with
transcripts of what they actually say. Study the topics, angles, and framing
that are landing right now. Do NOT copy them — create original concepts for MY
business.

{videos_context}

---

Generate exactly {n} original YouTube video ideas FOR MY BUSINESS described above.

Rules:
- Ground each idea in what these videos are actually covering right now.
- Match my business's product, voice, and audience.
- Make each idea distinct — different topics and formats.

Return a JSON array of {n} objects. Each object MUST have:
- "hook": string — the thumbnail text / title (under 60 chars, curiosity-driven)
- "topic": string — the subject
- "angle": string — 2-3 sentences on the narrative approach
- "why_it_works": string — why this lands given the current market signal
- "script_outline": array of 6-8 strings — section-by-section breakdown

Return ONLY the JSON array."""


# ── Step 1: fetch + transcribe ──

def fetch_and_transcribe_videos(channels: list[str], within_hours: int = 24) -> list[dict]:
    """Fetch each channel's last-24h videos and attach a transcript to each."""
    videos = fetch_channel_videos(channels, within_hours=within_hours)
    videos.sort(key=lambda v: v.get("views", 0), reverse=True)

    for i, v in enumerate(videos):
        if i >= MAX_TRANSCRIBE:
            v["transcript"] = ""
            v["transcript_source"] = "skipped"
            continue
        try:
            text, source = get_transcript(v["url"], allow_whisper=True)
        except Exception as e:
            print(f"  [video-gen] transcript failed for {v['url']}: {e}")
            text, source = None, ""
        v["transcript"] = (text or "").strip()
        v["transcript_source"] = source or ("none" if not text else "")
    return videos


# ── Step 2: generate ideas from transcripts ──

def _videos_context(videos: list[dict]) -> str:
    with_text = [v for v in videos if v.get("transcript")]
    with_text.sort(key=lambda v: v.get("views", 0), reverse=True)
    blocks = []
    for v in with_text[:CONTEXT_VIDEOS]:
        excerpt = " ".join(v["transcript"].split())[:CONTEXT_CHARS]
        blocks.append(f'▶ "{v.get("title", "")}" [{v.get("channel", "")}]\n{excerpt}...')
    if not blocks:
        # No transcripts available — fall back to titles so ideas still relate.
        for v in videos[:CONTEXT_VIDEOS]:
            blocks.append(f'▶ "{v.get("title", "")}" [{v.get("channel", "")}] ({v.get("views", 0)} views)')
    if not blocks:
        return "(No videos were published by these channels in the last 24 hours.)"
    return "\n\n".join(blocks)


def generate_business_videos(business_brief: str, videos: list[dict], n: int = 5) -> dict[str, Any]:
    """Generate n video ideas for the user's business from the fetched transcripts."""
    if not business_brief.strip():
        raise ValueError("Business description is required")
    if not videos:
        raise ValueError("No fetched videos to learn from — fetch videos first")

    client, backend = get_llm_client()
    print(f"  [video-gen] Writing {n} video ideas from {len(videos)} fetched videos using {backend}")

    prompt = VIDEO_GEN_PROMPT.format(
        brief=business_brief.strip(),
        videos_context=_videos_context(videos),
        n=n,
    )
    generated = _call_with_retry(client, prompt, list, system=VIDEO_SYSTEM_PROMPT) or []

    if not generated:
        raise RuntimeError("LLM failed to generate video ideas")

    return {
        "business_brief": business_brief.strip(),
        "based_on_count": len(videos),
        "generated_videos": generated,
    }
