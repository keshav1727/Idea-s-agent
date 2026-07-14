"""Twitter/X handle fetch via Scweet.

Uses Scweet (v5) with a logged-in session `auth_token` copied from your
browser cookies. No paid Twitter API plan required. A residential/rotating
proxy is strongly recommended to avoid IP bans.

Setup:
    1. Log into x.com in your browser.
    2. Open DevTools → Application → Cookies → https://x.com
    3. Copy the value of the `auth_token` cookie.
    4. Put it in .env as TWITTER_AUTH_TOKEN=...
       (optionally TWITTER_PROXY=http://user:pass@host:port)
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone


def _make_scweet(auth_token: str):
    from Scweet import Scweet
    from Scweet.config import ScweetConfig

    proxy = os.getenv("TWITTER_PROXY", "").strip() or None
    # Scweet's defaults (30 requests/day) exhaust after a few fetches and then
    # refuse to scrape (AccountPoolExhausted), silently falling back to no data.
    # Raise the daily caps so real handle data actually gets fetched.
    config = ScweetConfig(
        daily_requests_limit=int(os.getenv("SCWEET_DAILY_REQUESTS", "1000")),
        daily_tweets_limit=int(os.getenv("SCWEET_DAILY_TWEETS", "50000")),
    )
    return Scweet(auth_token=auth_token, proxy=proxy, config=config)


def fetch_tweets_for_handles(
    handles: list[str],
    limit_per_handle: int = 30,
    within_hours: int = 24,
) -> list[dict]:
    """Fetch tweets from specific accounts posted in the last `within_hours` (default 24h).

    No topic filtering — the caller supplies arbitrary handles for any industry.
    Scweet's `since` is date-granular, so we query a small window and then apply
    a strict cutoff on each tweet's timestamp. Returns dicts:
    {handle, text, likes, retweets, replies, url, timestamp}.
    """
    auth_token = os.getenv("TWITTER_AUTH_TOKEN", "").strip()
    if not auth_token:
        raise ValueError("TWITTER_AUTH_TOKEN not set in .env")

    try:
        from Scweet import Scweet  # noqa: F401
    except ImportError as e:
        raise ValueError(f"Scweet not installed — run: pip install Scweet ({e})")

    cutoff = datetime.now(timezone.utc) - timedelta(hours=within_hours)
    # Query a day extra so tweets near the 24h boundary aren't cut by the
    # date-only `since`; the exact cutoff is enforced in Python below.
    since = (cutoff - timedelta(days=1)).strftime("%Y-%m-%d")
    scweet = _make_scweet(auth_token)

    out: list[dict] = []
    for raw_handle in handles:
        handle = raw_handle.lstrip("@").strip()
        if not handle:
            continue
        try:
            tweets = scweet.search(
                "",
                from_users=[handle],
                since=since,
                limit=limit_per_handle,
            )
        except Exception as e:
            print(f"    [twitter] handle @{handle} failed: {e}")
            continue

        kept = 0
        for tw in tweets:
            text = (tw.get("text") or "").strip()
            if not text:
                continue
            ts = tw.get("timestamp", "") or ""
            dt = _parse_ts(ts)
            if dt is None or dt < cutoff:
                continue  # older than the 24h window
            user = tw.get("user") or {}
            username = (user.get("screen_name") or handle).strip()
            out.append({
                "handle": username,
                "text": text,
                "likes": int(tw.get("likes", 0) or 0),
                "retweets": int(tw.get("retweets", 0) or 0),
                "replies": int(tw.get("comments", 0) or 0),
                "url": tw.get("tweet_url") or "",
                "timestamp": ts,
            })
            kept += 1
        print(f"    [twitter] @{handle}: {kept} tweet(s) in last {within_hours}h")

    return out


def _parse_ts(ts: str):
    """Parse a tweet timestamp (ISO-8601 or Twitter RFC-2822) to a UTC datetime."""
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        pass
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(ts)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None
