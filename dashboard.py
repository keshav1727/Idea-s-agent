#!/usr/bin/env python3
"""ViralCryptoIdeas Dashboard — serves React frontend + API for pipeline control.

Usage:
    python dashboard.py              # starts on port 8050
    python dashboard.py --port 3000  # custom port
"""

from __future__ import annotations

import argparse
import json
import re
import threading
import traceback
import webbrowser
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

ROOT = Path(__file__).resolve().parent
FRONTEND_DIST = ROOT / "frontend" / "dist"
OUTPUT = ROOT / "output"

pipeline_state = {"running": False, "error": None}


def _write_json(path: Path, data) -> None:
    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str)


# ── HTTP Server ──

class DashboardHandler(SimpleHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/api/fetched-tweets":
            self._serve_file(OUTPUT / "fetched_tweets.json", "application/json")
        elif self.path == "/api/business-tweets":
            self._serve_file(OUTPUT / "business_tweets.json", "application/json")
        elif self.path == "/api/fetched-videos":
            self._serve_file(OUTPUT / "fetched_videos.json", "application/json")
        elif self.path == "/api/business-videos":
            self._serve_file(OUTPUT / "business_videos.json", "application/json")
        elif self.path == "/api/status":
            self._send_json({"running": pipeline_state["running"], "error": pipeline_state["error"]})
        else:
            self._serve_frontend()

    def do_POST(self) -> None:
        if self.path == "/api/fetch-tweets":
            self._handle_fetch_tweets()
        elif self.path == "/api/generate/business-tweets":
            self._handle_business_tweets()
        elif self.path == "/api/fetch-videos":
            self._handle_fetch_videos()
        elif self.path == "/api/generate/business-videos":
            self._handle_business_videos()
        else:
            self.send_error(404)

    def _read_json_body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
            body = self.rfile.read(length) if length else b"{}"
            return json.loads(body or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._send_json({"error": "Invalid JSON body"}, 400)
            return None

    @staticmethod
    def _parse_list(value) -> list[str]:
        if isinstance(value, str):
            value = re.split(r"[\s,]+", value)
        return [v.strip() for v in (value or []) if v and v.strip()]

    def _handle_fetch_tweets(self) -> None:
        """Read {handles} from the body and fetch their real tweets (no generation)."""
        data = self._read_json_body()
        if data is None:
            return
        handles = self._parse_list(data.get("handles"))
        if not handles:
            self._send_json({"error": "at least one handle is required"}, 400)
            return

        def _job() -> None:
            from src.collectors.twitter import fetch_tweets_for_handles
            tweets = fetch_tweets_for_handles(handles)
            tweets.sort(key=lambda t: t.get("likes", 0), reverse=True)
            breakdown: dict[str, int] = {}
            for t in tweets:
                breakdown[t["handle"]] = breakdown.get(t["handle"], 0) + 1
            result = {
                "handles": handles,
                "count": len(tweets),
                "source_breakdown": breakdown,
                "tweets": tweets,
            }
            _write_json(OUTPUT / "fetched_tweets.json", result)

        self._run_in_background(_job)

    def _handle_business_tweets(self) -> None:
        """Generate tweets for the user's business from the already-fetched tweets."""
        data = self._read_json_body()
        if data is None:
            return
        brief = (data.get("business_brief") or "").strip()
        if not brief:
            self._send_json({"error": "business description is required"}, 400)
            return

        fetched_path = OUTPUT / "fetched_tweets.json"
        if not fetched_path.exists():
            self._send_json({"error": "fetch tweets first, then generate"}, 400)
            return
        tweets = json.loads(fetched_path.read_text()).get("tweets", [])
        if not tweets:
            self._send_json({"error": "no fetched tweets to learn from — fetch tweets first"}, 400)
            return

        def _job() -> None:
            from src.generator.tweet_writer import generate_business_tweets
            result = generate_business_tweets(brief, tweets)
            _write_json(OUTPUT / "business_tweets.json", result)

        self._run_in_background(_job)

    def _handle_fetch_videos(self) -> None:
        """Read {channels} and fetch + transcribe their last-24h videos (no generation)."""
        data = self._read_json_body()
        if data is None:
            return
        channels = self._parse_list(data.get("channels"))
        if not channels:
            self._send_json({"error": "at least one channel is required"}, 400)
            return

        def _job() -> None:
            from src.generator.video_gen import fetch_and_transcribe_videos
            videos = fetch_and_transcribe_videos(channels)
            breakdown: dict[str, int] = {}
            for v in videos:
                breakdown[v["channel"]] = breakdown.get(v["channel"], 0) + 1
            result = {
                "channels": channels,
                "count": len(videos),
                "source_breakdown": breakdown,
                "videos": videos,
            }
            _write_json(OUTPUT / "fetched_videos.json", result)

        self._run_in_background(_job)

    def _handle_business_videos(self) -> None:
        """Generate video ideas for the user's business from the already-fetched videos."""
        data = self._read_json_body()
        if data is None:
            return
        brief = (data.get("business_brief") or "").strip()
        if not brief:
            self._send_json({"error": "business description is required"}, 400)
            return

        fetched_path = OUTPUT / "fetched_videos.json"
        if not fetched_path.exists():
            self._send_json({"error": "fetch videos first, then generate"}, 400)
            return
        videos = json.loads(fetched_path.read_text()).get("videos", [])
        if not videos:
            self._send_json({"error": "no fetched videos to learn from — fetch videos first"}, 400)
            return

        def _job() -> None:
            from src.generator.video_gen import generate_business_videos
            result = generate_business_videos(brief, videos)
            _write_json(OUTPUT / "business_videos.json", result)

        self._run_in_background(_job)

    def _run_in_background(self, fn) -> None:
        if pipeline_state["running"]:
            self._send_json({"status": "already_running"}, 409)
            return
        pipeline_state["running"] = True
        pipeline_state["error"] = None

        def _run():
            try:
                fn()
                pipeline_state["error"] = None
            except Exception as e:
                pipeline_state["error"] = str(e)
                traceback.print_exc()
            finally:
                pipeline_state["running"] = False

        threading.Thread(target=_run, daemon=True).start()
        self._send_json({"status": "started"})

    def _serve_frontend(self) -> None:
        path = self.path.lstrip("/") or "index.html"
        file_path = FRONTEND_DIST / path
        if not file_path.exists() or not file_path.is_file():
            file_path = FRONTEND_DIST / "index.html"
        if not file_path.exists():
            self.send_error(404, "Frontend not built. Run: cd frontend && npm run build")
            return
        content_types = {
            ".html": "text/html", ".js": "application/javascript",
            ".css": "text/css", ".svg": "image/svg+xml",
            ".png": "image/png", ".ico": "image/x-icon",
        }
        self._serve_file(file_path, content_types.get(file_path.suffix, "application/octet-stream"))

    def _serve_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self._send_json({"error": f"Not found: {path.name}"}, 404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, data: dict, code: int = 200) -> None:
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="ViralCryptoIdeas Dashboard")
    parser.add_argument("--port", type=int, default=8050)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()

    server = HTTPServer(("0.0.0.0", args.port), DashboardHandler)
    url = f"http://localhost:{args.port}"
    print(f"\n  ViralCryptoIdeas Dashboard")
    print(f"  Running at {url}")
    print(f"  Press Ctrl+C to stop\n")

    if not args.no_open:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Dashboard stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
