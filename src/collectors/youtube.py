"""YouTube channel fetch via yt-dlp (no API key).

Given a channel name/handle/URL, pull the videos it published in the last N
hours (default 24h). Used by the company video-idea generator.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone


def _channel_candidates(raw: str) -> list[str]:
    """Candidate '/videos' tab URLs for a user-supplied channel name/handle/URL."""
    raw = raw.strip()
    if raw.startswith("http"):
        base = raw.rstrip("/")
        if not base.endswith("/videos"):
            base += "/videos"
        return [base]
    if raw.startswith("@"):
        return [f"https://www.youtube.com/{raw}/videos"]
    slug = raw.replace(" ", "")
    return [
        f"https://www.youtube.com/@{slug}/videos",
        f"https://www.youtube.com/c/{slug}/videos",
        f"https://www.youtube.com/user/{slug}/videos",
    ]


def fetch_channel_videos(
    channels: list[str],
    within_hours: int = 24,
    max_per_channel: int = 15,
) -> list[dict]:
    """Fetch a channel's videos published in the last `within_hours` (default 24h).

    No topic filtering — the caller supplies arbitrary channels for any
    industry. Returns dicts: {channel, title, url, views, likes, comments,
    published_at, description, id}.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=within_hours)
    out: list[dict] = []

    for raw_channel in channels:
        raw_channel = raw_channel.strip()
        if not raw_channel:
            continue

        entries = _dump_channel(raw_channel, max_per_channel)
        kept = 0
        for data in entries:
            published = _published_iso(data)
            if not published or not _is_after(published, cutoff):
                continue
            video_id = data.get("id")
            title = data.get("title")
            if not video_id or not title:
                continue
            out.append({
                "channel": data.get("channel") or data.get("uploader") or raw_channel,
                "title": title,
                "url": data.get("webpage_url") or f"https://youtube.com/watch?v={video_id}",
                "views": int(data.get("view_count") or 0),
                "likes": int(data.get("like_count") or 0),
                "comments": int(data.get("comment_count") or 0),
                "published_at": published,
                "description": (data.get("description") or "")[:500],
                "id": video_id,
            })
            kept += 1
        print(f"    [youtube] {raw_channel}: {kept} video(s) in last {within_hours}h")

    return out


def _dump_channel(raw_channel: str, max_per_channel: int) -> list[dict]:
    """Try each candidate channel URL; return dumped video JSON from the first that works."""
    # Coarse pre-filter at the yt-dlp level (2 days), strict window applied later.
    for url in _channel_candidates(raw_channel):
        cmd = [
            sys.executable, "-m", "yt_dlp",
            "--dump-json", "--no-warnings", "--ignore-errors",
            "--playlist-end", str(max_per_channel),
            "--dateafter", "today-2day",
            url,
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            print(f"    [youtube] channel fetch error ({url}): {e}")
            continue

        entries: list[dict] = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        if entries:
            return entries
    return []


def _is_after(published_iso: str, cutoff: datetime) -> bool:
    try:
        dt = datetime.fromisoformat(published_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt >= cutoff
    except (ValueError, TypeError):
        return False


def _published_iso(data: dict) -> str:
    """Return an ISO-8601 UTC timestamp the base date filter can parse."""
    ts = data.get("timestamp")
    if ts:
        try:
            return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
        except (ValueError, OSError, OverflowError):
            pass
    upload_date = data.get("upload_date")  # "YYYYMMDD"
    if upload_date and len(upload_date) == 8:
        try:
            dt = datetime.strptime(upload_date, "%Y%m%d").replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            pass
    return ""
