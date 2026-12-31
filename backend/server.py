"""Zero-dependency HTTP server for IntegriCheck static frontend and optional NVIDIA AI proxy."""

from __future__ import annotations

import functools
import http.server
import json
import mimetypes
import os
import socketserver
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = (BACKEND_DIR.parent / "frontend").resolve()

PORT = int(os.environ.get("PORT", "5005"))
NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_MODEL = os.environ.get("NVIDIA_MODEL", "google/gemma-2-27b-it").strip() or "google/gemma-2-27b-it"
MAX_BODY_BYTES = 512 * 1024  # 512 KB cap for prompt payloads


def get_api_key() -> str:
    """Read NVIDIA API key strictly from environment (never hardcoded)."""
    return os.environ.get("NVIDIA_API_KEY", "").strip()


class IntegriCheckHandler(http.server.SimpleHTTPRequestHandler):
    """Thread-safe static asset handler + /api/health + /api/analyze proxy."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        # Keep logs clean without leaking query strings or sensitive details
        return

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.end_headers()

    def _resolve_static_file(self, raw_path: str) -> Path | None:
        rel_path = unquote(urlparse(raw_path).path).lstrip("/")
        if not rel_path:
            rel_path = "index.html"
        candidate = (FRONTEND_DIR / rel_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIR)
        except ValueError:
            return None
        if candidate.is_file():
            return candidate
        return None

    def do_GET(self) -> None:
        clean_path = urlparse(self.path).path
        if clean_path == "/api/health":
            self._send_json(
                {
                    "status": "ok",
                    "ai_configured": bool(get_api_key()),
                    "model": DEFAULT_MODEL,
                }
            )
            return

        if clean_path.startswith("/api/"):
            self._send_json({"error": "Not found"}, status=404)
            return

        target = self._resolve_static_file(self.path)
        if not target:
            self._send_json({"error": "File not found"}, status=404)
            return

        ctype, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8" if (ctype or "").startswith("text/") or ctype in ("application/javascript", "application/json") else (ctype or "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        clean_path = urlparse(self.path).path
        if clean_path != "/api/analyze":
            self._send_json({"error": "Not found"}, status=404)
            return

        api_key = get_api_key()
        if not api_key:
            self._send_json(
                {
                    "error": (
                        "NVIDIA_API_KEY is not configured on this server. "
                        "Client-side hybrid similarity analysis still works completely offline."
                    )
                },
                status=503,
            )
            return

        try:
            content_length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send_json({"error": "Invalid Content-Length header"}, status=400)
            return

        if content_length <= 0:
            self._send_json({"error": "Empty request body"}, status=400)
            return
        if content_length > MAX_BODY_BYTES:
            self._send_json({"error": "Request payload exceeds 512 KB limit"}, status=413)
            return

        raw_body = self.rfile.read(content_length)
        try:
            body_obj = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json({"error": "Invalid JSON body"}, status=400)
            return

        if not isinstance(body_obj, dict):
            self._send_json({"error": "JSON body must be an object"}, status=400)
            return

        messages = body_obj.get("messages")
        if not isinstance(messages, list) or not messages:
            self._send_json({"error": "Request must include a non-empty 'messages' list"}, status=400)
            return

        try:
            raw_max_tokens = body_obj.get("max_tokens")
            raw_temp = body_obj.get("temperature")
            raw_top_p = body_obj.get("top_p")
            max_tokens = min(max(1, int(512 if raw_max_tokens is None else raw_max_tokens)), 2048)
            temperature = float(0.2 if raw_temp is None else raw_temp)
            top_p = float(0.7 if raw_top_p is None else raw_top_p)
        except (TypeError, ValueError):
            self._send_json(
                {"error": "Invalid numeric value for max_tokens, temperature, or top_p"},
                status=400,
            )
            return

        forward_payload = {
            "model": str(body_obj.get("model") or DEFAULT_MODEL),
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "top_p": top_p,
        }

        try:
            req = urllib.request.Request(
                NVIDIA_URL,
                data=json.dumps(forward_payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                res_bytes = resp.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(res_bytes)))
                self.end_headers()
                self.wfile.write(res_bytes)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:300]
            self._send_json(
                {"error": f"Upstream AI returned HTTP {exc.code}", "detail": err_body},
                status=502 if exc.code >= 500 else exc.code,
            )
        except Exception as exc:
            self._send_json({"error": f"Upstream AI request failed: {exc}"}, status=502)


class ThreadedHTTPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    """Handle concurrent requests safely across threads."""

    allow_reuse_address = True
    daemon_threads = True


def create_server(host: str = "", port: int = PORT) -> ThreadedHTTPServer:
    handler_cls = functools.partial(IntegriCheckHandler)
    return ThreadedHTTPServer((host, port), handler_cls)


if __name__ == "__main__":
    with create_server("", PORT) as httpd:
        print(f"IntegriCheck server running at http://0.0.0.0:{PORT} (AI configured={bool(get_api_key())})")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down...")
