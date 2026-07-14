"""Business tweet writer.

Takes the tweets already fetched from the accounts the user follows, plus a
description of the user's own business, and asks the LLM to write fresh tweets
for that business — grounded in the real tweets as market signal.
"""

from __future__ import annotations

from typing import Any

from src.generator.content_ideas import get_llm_client, _call_with_retry


TWEET_WRITER_SYSTEM = """You are an expert social media copywriter.
You write original, high-performing tweets tailored to a specific business's voice and goals.
Return ONLY valid JSON. No markdown, no commentary. Start with [ and end with ]."""


TWEET_WRITER_PROMPT = """MY BUSINESS (write tweets for this):
{brief}

---

Here are REAL tweets from accounts in my market/space, shown in full with their
original line breaks. Study their LENGTH, format, structure, hooks, and voice.

{market_tweets}

---

STYLE TO MATCH (measured from the real tweets above):
- Typical length: about {avg_len} characters — some run up to {max_len}. {length_note}
- Format: {format_note}
- Hashtags: {hashtag_note}

Write exactly {n} original, ready-to-post tweets FOR MY BUSINESS described above.

Rules:
- MATCH the length and format described above. Do NOT write short one-liners if
  the real tweets are long and multi-line — mirror their structure closely.
- Use real line breaks (\\n) inside the tweet text, exactly like the examples do.
- Stay under 280 characters, but get as close to the example length as possible.
- Match my business's voice, product, and audience; be specific, not generic.
- Vary angles: insight, contrarian take, practical tip, question, announcement, story.

Return a JSON array of {n} objects. Each object MUST have:
- "tweet": a SINGLE string — the full tweet text. Put line breaks INSIDE the
  string as \\n. Do NOT make "tweet" an array of lines; it must be one string.
- "angle": string — short label for the strategy used
- "inspired_by": string — which market topic/style this responds to

Return ONLY the JSON array."""


def _tweet_style(tweets: list[dict]) -> dict:
    """Measure length/format stats from the fetched tweets to steer generation."""
    texts = [(t.get("text") or "") for t in tweets if (t.get("text") or "").strip()]
    if not texts:
        return {"avg_len": 200, "max_len": 280, "multiline_frac": 0.0, "hashtag_frac": 0.0}
    lengths = [len(t) for t in texts]
    multiline = sum(1 for t in texts if "\n" in t) / len(texts)
    hashtag = sum(1 for t in texts if "#" in t) / len(texts)
    return {
        "avg_len": round(sum(lengths) / len(lengths)),
        "max_len": max(lengths),
        "multiline_frac": multiline,
        "hashtag_frac": hashtag,
    }


def _format_market_tweets(tweets: list[dict], max_tweets: int = 30) -> str:
    if not tweets:
        return "(No tweets available.)"
    ranked = sorted(tweets, key=lambda t: t.get("likes", 0), reverse=True)[:max_tweets]
    blocks = []
    for t in ranked:
        text = (t.get("text") or "").strip()[:400]  # keep line breaks intact
        blocks.append(
            f'--- @{t.get("handle", "")} · {len(text)} chars · {t.get("likes", 0)} likes ---\n{text}'
        )
    return "\n\n".join(blocks)


def generate_business_tweets(business_brief: str, tweets: list[dict], n: int = 10) -> dict[str, Any]:
    """Generate n tweets for the user's business from the fetched market tweets."""
    if not business_brief.strip():
        raise ValueError("Business description is required")
    if not tweets:
        raise ValueError("No fetched tweets to learn from — fetch tweets first")

    client, backend = get_llm_client()
    print(f"  [tweet-writer] Writing {n} tweets from {len(tweets)} fetched tweets using {backend}")

    style = _tweet_style(tweets)
    length_note = (
        "These are long-form tweets — write full, substantial tweets, not quick one-liners."
        if style["avg_len"] >= 150 else
        "These are short and punchy — keep them concise."
    )
    format_note = (
        "Multi-line — break the tweet into several short lines/bullets like the examples."
        if style["multiline_frac"] >= 0.4 else
        "Mostly single-paragraph tweets."
    )
    hashtag_note = (
        "The examples use hashtags — a few are fine."
        if style["hashtag_frac"] >= 0.4 else
        "The examples rarely use hashtags — avoid hashtag stuffing; use none or at most one."
    )

    prompt = TWEET_WRITER_PROMPT.format(
        brief=business_brief.strip(),
        market_tweets=_format_market_tweets(tweets),
        avg_len=style["avg_len"],
        max_len=style["max_len"],
        length_note=length_note,
        format_note=format_note,
        hashtag_note=hashtag_note,
        n=n,
    )
    generated = _call_with_retry(client, prompt, list, system=TWEET_WRITER_SYSTEM) or []

    if not generated:
        raise RuntimeError("LLM failed to generate tweets")

    return {
        "business_brief": business_brief.strip(),
        "based_on_count": len(tweets),
        "generated_tweets": [_normalize_tweet(t) for t in generated if isinstance(t, dict)],
    }


def _normalize_tweet(item: dict) -> dict:
    """Coerce a 'tweet' field that came back as a list of lines into one string."""
    tw = item.get("tweet")
    if isinstance(tw, list):
        item["tweet"] = "\n".join(str(x) for x in tw)
    elif tw is not None and not isinstance(tw, str):
        item["tweet"] = str(tw)
    return item
