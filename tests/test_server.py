"""Tests for IntegriCheck HTTP server, static safety, AI proxy, and secret hygiene."""

from __future__ import annotations

import http.client
import json
import os
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

import server  # noqa: E402


class TestIntegriCheckServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = server.create_server("127.0.0.1", 0)
        cls.port = cls.httpd.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _request(
        self,
        path: str,
        method: str = "GET",
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def test_static_serving_and_query_string(self) -> None:
        status, html = self._request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"SimilarityChecker", html)

        status_css, _ = self._request("/style.css?v=123")
        self.assertEqual(status_css, 200)

        status_js, js_bytes = self._request("/app.js")
        self.assertEqual(status_js, 200)
        self.assertIn(b"computeHybrid", js_bytes)

    def test_path_traversal_blocked(self) -> None:
        status, _ = self._request("/../backend/server.py")
        self.assertEqual(status, 404)

    def test_health_and_missing_api_key(self) -> None:
        with patch.dict(os.environ, {"NVIDIA_API_KEY": ""}, clear=False):
            status, body = self._request("/api/health")
            self.assertEqual(status, 200)
            payload = json.loads(body.decode("utf-8"))
            self.assertEqual(payload["status"], "ok")
            self.assertFalse(payload["ai_configured"])

            st_ai, err_body = self._request(
                "/api/analyze",
                method="POST",
                body=json.dumps({"messages": [{"role": "user", "content": "hi"}]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(st_ai, 503)
            self.assertIn("NVIDIA_API_KEY", json.loads(err_body.decode("utf-8"))["error"])

    def test_analyze_validation_and_proxy_passthrough(self) -> None:
        with patch.dict(os.environ, {"NVIDIA_API_KEY": "test-key-not-real"}, clear=False):
            st_bad, _ = self._request(
                "/api/analyze",
                method="POST",
                body=b"{not-json",
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(st_bad, 400)

            st_bad_num, err_num = self._request(
                "/api/analyze",
                method="POST",
                body=json.dumps(
                    {
                        "messages": [{"role": "user", "content": "Compare"}],
                        "max_tokens": "not-an-int",
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(st_bad_num, 400)
            self.assertIn("error", json.loads(err_num.decode("utf-8")))

            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.putrequest("POST", "/api/analyze")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(server.MAX_BODY_BYTES + 10))
            conn.endheaders()
            st_big = conn.getresponse().status
            conn.close()
            self.assertEqual(st_big, 413)

            mock_resp = MagicMock()
            mock_resp.__enter__.return_value = mock_resp
            mock_resp.read.return_value = json.dumps(
                {"choices": [{"message": {"content": "VERDICT: No Copying"}}]}
            ).encode("utf-8")

            with patch("server.urllib.request.urlopen", return_value=mock_resp):
                st_ok, ok_body = self._request(
                    "/api/analyze",
                    method="POST",
                    body=json.dumps({"messages": [{"role": "user", "content": "Compare"}]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(st_ok, 200)
                self.assertIn("VERDICT", json.loads(ok_body.decode("utf-8"))["choices"][0]["message"]["content"])

    def test_no_hardcoded_nvidia_keys_in_source(self) -> None:
        for folder in ("backend", "frontend"):
            for path in (ROOT_DIR / folder).rglob("*"):
                if path.is_file():
                    text = path.read_text(encoding="utf-8", errors="ignore")
                    self.assertNotIn("nvapi-", text, f"Hardcoded API key found in {path}")


if __name__ == "__main__":
    unittest.main()
