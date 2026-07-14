"""Transcripts for YouTube videos — captions first, Whisper fallback.

For a given video URL, grab the spoken content:
  1. If the video has captions/subtitles, pull those via yt-dlp (fast, free,
     no heavy deps).
  2. Otherwise fall back to local Whisper transcription of the audio
     (needs openai-whisper + torch + ffmpeg).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import urllib.request

# Whisper model size: tiny / base / small / medium.
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
# Skip Whisper for very long videos (seconds).
WHISPER_MAX_DURATION_S = int(os.getenv("WHISPER_MAX_DURATION_S", "1800"))

_WHISPER_MODEL_CACHE = None


def get_transcript(url: str, allow_whisper: bool = True) -> tuple[str | None, str]:
    """Return (transcript, source) for one video. source is 'captions'|'whisper'|''."""
    import yt_dlp

    opts = {"quiet": True, "skip_download": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)

    text = _from_captions(info)
    if text:
        return text, "captions"

    if not allow_whisper:
        return None, ""

    duration = info.get("duration") or 0
    if duration and duration > WHISPER_MAX_DURATION_S:
        print(f"    [transcript] skipping Whisper (video too long: {duration}s)")
        return None, ""

    text = _whisper_transcribe(url)
    if text:
        return text, "whisper"
    return None, ""


# ── Captions ──

def _from_captions(info: dict) -> str | None:
    """Pull English captions (manual preferred, then auto) from video info."""
    for source_key in ("subtitles", "automatic_captions"):
        tracks = info.get(source_key) or {}
        lang = _pick_en_lang(tracks)
        if not lang:
            continue
        text = _download_caption_text(tracks[lang])
        if text:
            return text
    return None


def _pick_en_lang(tracks: dict) -> str | None:
    if not tracks:
        return None
    for preferred in ("en", "en-US", "en-GB", "en-orig"):
        if preferred in tracks:
            return preferred
    for key in tracks:
        if key.lower().startswith("en"):
            return key
    return None


def _download_caption_text(formats: list[dict]) -> str | None:
    """Fetch a caption track and extract plain text (json3 preferred, then vtt)."""
    by_ext = {f.get("ext"): f for f in formats if f.get("url")}
    for ext in ("json3", "srv3", "vtt", "srv1"):
        fmt = by_ext.get(ext)
        if not fmt:
            continue
        try:
            with urllib.request.urlopen(fmt["url"], timeout=20) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
        except Exception:
            continue
        text = _parse_json3(raw) if ext in ("json3", "srv3") else _parse_vtt(raw)
        if text and text.strip():
            return text
    return None


def _parse_json3(raw: str) -> str:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return ""
    parts: list[str] = []
    for event in data.get("events", []):
        for seg in event.get("segs", []) or []:
            piece = seg.get("utf8", "")
            if piece and piece != "\n":
                parts.append(piece)
    return _dedupe_text("".join(parts))


def _parse_vtt(raw: str) -> str:
    lines: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line == "WEBVTT" or "-->" in line or line.isdigit():
            continue
        if line.startswith(("NOTE", "Kind:", "Language:")):
            continue
        line = re.sub(r"<[^>]+>", "", line)  # strip <c>/<00:00:00.000> tags
        if line:
            lines.append(line)
    return _dedupe_text(" ".join(lines))


def _dedupe_text(text: str) -> str:
    """Collapse the rolling duplicate words YouTube auto-captions produce."""
    cleaned = " ".join(text.split())
    # Collapse immediately-repeated words/phrases, e.g. "the the" -> "the".
    cleaned = re.sub(r"\b(\w[\w']*)( \1\b)+", r"\1", cleaned)
    return cleaned.strip()


# ── Whisper fallback ──

def _get_whisper_model():
    global _WHISPER_MODEL_CACHE
    if _WHISPER_MODEL_CACHE is None:
        import whisper  # lazy: only needed when a video lacks captions
        print(f"    [transcript] loading Whisper model '{WHISPER_MODEL}'...")
        _WHISPER_MODEL_CACHE = whisper.load_model(WHISPER_MODEL)
    return _WHISPER_MODEL_CACHE


def _whisper_transcribe(url: str) -> str | None:
    try:
        import yt_dlp  # noqa: F401
        import whisper  # noqa: F401
    except ImportError:
        print("    [transcript] Whisper not installed — skipping fallback")
        return None

    tmpdir = tempfile.mkdtemp(prefix="vci_audio_")
    try:
        out_tmpl = os.path.join(tmpdir, "audio.%(ext)s")
        opts = {
            "format": "bestaudio/best",
            "outtmpl": out_tmpl,
            "quiet": True,
            "no_warnings": True,
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "128",
            }],
        }
        import yt_dlp
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])

        mp3 = os.path.join(tmpdir, "audio.mp3")
        if not os.path.exists(mp3):
            return None

        model = _get_whisper_model()
        result = model.transcribe(mp3)
        return result.get("text", "") or None
    except Exception as e:
        print(f"    [transcript] Whisper failed: {e}")
        return None
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
