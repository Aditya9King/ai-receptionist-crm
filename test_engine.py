from __future__ import annotations

import base64
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

tmp_dir = tempfile.mkdtemp()
os.environ["DATA_DIR"] = tmp_dir
os.environ["CONFIG_PATH"] = str(Path(tmp_dir) / "config.json")
os.environ["ADMIN_PASSWORD"] = "secret123"

import server  # noqa: E402


class LeadEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.LeadEngineHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _raw(self, path: str, payload: dict | None = None, auth: bool = True) -> str:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        if auth:
            token = base64.b64encode(b"admin:secret123").decode("ascii")
            headers["Authorization"] = f"Basic {token}"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
        with urllib.request.urlopen(req) as resp:
            return resp.read().decode("utf-8")

    def _req(self, path: str, payload: dict | None = None, auth: bool = True) -> dict:
        return json.loads(self._raw(path, payload, auth=auth))

    def test_auth_protection_and_public_widget(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._raw("/", auth=False)
        self.assertEqual(ctx.exception.code, 401)

        with self.assertRaises(urllib.error.HTTPError) as ctx2:
            self._raw("/config", {"business_name": "Hacked"}, auth=False)
        self.assertEqual(ctx2.exception.code, 401)

        html = self._raw("/", auth=True)
        self.assertIn("AI Receptionist", html)

        js = self._raw("/widget.js", auth=False)
        self.assertIn("/webhook/lead", js)

    def test_white_label_config_and_public_lead_webhook(self) -> None:
        cfg = self._req("/config", {"business_name": "FitZone Gym", "booking_url": "https://cal.com/fitzone"}, auth=True)
        self.assertEqual(cfg["business_name"], "FitZone Gym")

        res = self._req(
            "/webhook/lead",
            {"channel": "whatsapp", "sender": "Rahul Sharma", "message": "Hi, I want to book a trial visit"},
            auth=False,
        )
        self.assertEqual(res["intent"], "booking")
        self.assertIn("https://cal.com/fitzone", res["reply"])

        updated = self._req("/leads/status", {"id": res["id"], "status": "booked"}, auth=True)
        self.assertEqual(updated["status"], "booked")

        csv_text = self._raw("/leads.csv", auth=True)
        self.assertIn("Rahul Sharma", csv_text)
        self.assertIn("booked", csv_text)

    def test_review_followup(self) -> None:
        res = self._req("/webhook/review", {"customer": "Priya"}, auth=True)
        self.assertEqual(res["status"], "ready")
        self.assertIn("Priya", res["message"])


if __name__ == "__main__":
    unittest.main()
