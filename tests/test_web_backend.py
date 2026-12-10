import io
import json
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
from fastapi.testclient import TestClient

from woofbook.tts_engine import SynthesisCancelledError
from woofbook.web.manager import JobManager, ModelBusyError, ModelManager
from woofbook.web.server import create_app, load_index_html


class _FakeTTSEngine:
    def __init__(self, model_weights_path=None, voice="juno", **kwargs):
        self.model_weights_path = Path(model_weights_path or "woof_int8.npz").resolve()
        self.voice = voice
        self.sample_rate = 24000
        self.delay_per_paragraph = 0.0

    def synthesize_paragraphs(
        self,
        paragraphs,
        pause_duration_seconds=0.45,
        pause_seconds=None,
        progress_callback=None,
        cancel_event=None,
    ):
        total = len(paragraphs)
        for idx, text in enumerate(paragraphs, start=1):
            if cancel_event is not None and cancel_event.is_set():
                raise SynthesisCancelledError("Synthesis cancelled.")
            if self.delay_per_paragraph > 0:
                time.sleep(self.delay_per_paragraph)
            if cancel_event is not None and cancel_event.is_set():
                raise SynthesisCancelledError("Synthesis cancelled.")
            if progress_callback:
                progress_callback(idx, total, text)
        return np.zeros(12000, dtype=np.float32)


class TestWebBackend(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.jobs_root = self.tmp_path / "web_jobs"
        self.sample_pdf = Path("books/sample_book.pdf").resolve()
        self.auth_token = "test-launch-token-123"
        self.shutdown_called = threading.Event()

        self.model_manager = ModelManager()
        self.job_manager = JobManager(
            model_manager=self.model_manager,
            jobs_root=self.jobs_root,
        )
        self.app = create_app(
            auth_token=self.auth_token,
            allowed_hosts=("127.0.0.1:8765", "localhost:8765"),
            model_manager=self.model_manager,
            job_manager=self.job_manager,
            shutdown_callback=self.shutdown_called.set,
        )

    def tearDown(self):
        self.job_manager.shutdown()
        self.tmp_dir.cleanup()

    def _make_client(self) -> TestClient:
        return TestClient(self.app, base_url="http://127.0.0.1:8765")

    def test_auth_exchange_unauthenticated_api_and_host_validation(self):
        with self._make_client() as client:
            # Invalid Host header -> 403 Forbidden
            bad_host = client.get("/", headers={"Host": "evil.example.com"})
            self.assertEqual(bad_host.status_code, 403)

            # Unauthenticated /api/* -> 401 Unauthorized
            unauth = client.get("/api/model/status")
            self.assertEqual(unauth.status_code, 401)

            # Invalid token at /auth -> 401
            bad_auth = client.get("/auth?token=wrong", follow_redirects=False)
            self.assertEqual(bad_auth.status_code, 401)

            # Valid token at /auth -> 302 redirect + HttpOnly SameSite=Strict cookie
            good_auth = client.get(
                f"/auth?token={self.auth_token}",
                follow_redirects=False,
            )
            self.assertEqual(good_auth.status_code, 302)
            self.assertEqual(good_auth.headers["location"], "/")
            set_cookie = good_auth.headers.get("set-cookie", "")
            self.assertIn("woofbook_session=", set_cookie)
            self.assertIn("HttpOnly", set_cookie)
            self.assertIn("SameSite=strict", set_cookie)

            # Cookie allows authenticated API calls
            authed_status = client.get("/api/model/status")
            self.assertEqual(authed_status.status_code, 200)
            self.assertEqual(authed_status.json()["state"], "unloaded")

            # Header token also works without cookie
            header_client = TestClient(
                self.app,
                base_url="http://localhost:8765",
                headers={"X-Woofbook-Token": self.auth_token},
            )
            res = header_client.get("/api/model/status")
            self.assertEqual(res.status_code, 200)

    def test_model_manager_load_unload_and_busy_refusal(self):
        with (
            patch("woofbook.web.manager.TTSEngine", _FakeTTSEngine),
            patch(
                "woofbook.web.manager.resolve_weights_path",
                return_value=Path("woof_int8.npz").resolve(),
            ),
        ):
            with self._make_client() as client:
                client.get(f"/auth?token={self.auth_token}", follow_redirects=False)

                load_res = client.post("/api/model/load", json={"voice": "mira"})
                self.assertEqual(load_res.status_code, 200)
                self.assertEqual(load_res.json()["state"], "ready")
                self.assertEqual(load_res.json()["voice"], "mira")

                # Simulate an active job blocking unload -> 409 Conflict
                with patch.object(self.job_manager, "has_active_job", return_value=True):
                    busy_res = client.post("/api/model/unload")
                    self.assertEqual(busy_res.status_code, 409)

                unload_res = client.post("/api/model/unload")
                self.assertEqual(unload_res.status_code, 200)
                self.assertEqual(unload_res.json()["state"], "unloaded")

    def test_create_job_input_validation_and_pdf_inspect(self):
        with self._make_client() as client:
            client.get(f"/auth?token={self.auth_token}", follow_redirects=False)

            # Neither upload nor pdf_path -> 400
            neither = client.post("/api/jobs", data={"voice": "juno"})
            self.assertEqual(neither.status_code, 400)

            # Both upload and pdf_path -> 400
            both = client.post(
                "/api/jobs",
                data={"pdf_path": str(self.sample_pdf)},
                files={"file": ("book.pdf", b"%PDF-1.4 dummy", "application/pdf")},
            )
            self.assertEqual(both.status_code, 400)

            # Non-PDF magic bytes -> 400
            bad_magic = client.post(
                "/api/jobs",
                files={"file": ("fake.pdf", b"NOT_A_PDF_HEADER", "application/pdf")},
            )
            self.assertEqual(bad_magic.status_code, 400)

            # Wrong extension -> 400
            bad_ext = client.post(
                "/api/jobs",
                files={"file": ("notes.txt", b"%PDF-1.4", "text/plain")},
            )
            self.assertEqual(bad_ext.status_code, 400)

            # Missing local path -> 400
            missing_local = client.post(
                "/api/jobs",
                json={"pdf_path": str(self.tmp_path / "missing.pdf")},
            )
            self.assertEqual(missing_local.status_code, 400)

            # Valid local path inspection
            inspect_res = client.post(
                "/api/pdf/inspect",
                json={"pdf_path": str(self.sample_pdf)},
            )
            self.assertEqual(inspect_res.status_code, 200)
            inspect_data = inspect_res.json()
            self.assertEqual(inspect_data["pages"], 1)
            self.assertEqual(len(inspect_data["chapters"]), 3)

    def test_job_execution_sse_download_and_delete(self):
        with (
            patch("woofbook.web.manager.TTSEngine", _FakeTTSEngine),
            patch(
                "woofbook.web.manager.resolve_weights_path",
                return_value=Path("woof_int8.npz").resolve(),
            ),
        ):
            with self._make_client() as client:
                client.get(f"/auth?token={self.auth_token}", follow_redirects=False)

                # Submit via uploaded PDF bytes
                pdf_bytes = self.sample_pdf.read_bytes()
                submit_res = client.post(
                    "/api/jobs",
                    data={"voice": "juno", "audio_format": "wav", "merge_master": "true"},
                    files={"file": ("sample_book.pdf", pdf_bytes, "application/pdf")},
                )
                self.assertEqual(submit_res.status_code, 202)
                job_id = submit_res.json()["job_id"]

                # Stream SSE events until terminal state
                events = []
                with client.stream("GET", f"/api/jobs/{job_id}/events") as sse:
                    self.assertEqual(sse.status_code, 200)
                    for line in sse.iter_lines():
                        if line.startswith("data: "):
                            payload = json.loads(line[len("data: "):])
                            events.append(payload)
                            if payload["status"] in ("completed", "failed", "cancelled"):
                                break

                self.assertTrue(events)
                final_state = events[-1]
                self.assertEqual(final_state["status"], "completed")
                self.assertTrue(final_state["download_ready"])
                self.assertIsNotNone(final_state["master_file"])

                # Polling endpoint agrees
                poll_res = client.get(f"/api/jobs/{job_id}")
                self.assertEqual(poll_res.status_code, 200)
                self.assertEqual(poll_res.json()["status"], "completed")

                # Download merged master file
                dl_res = client.get(f"/api/jobs/{job_id}/download")
                self.assertEqual(dl_res.status_code, 200)
                self.assertIn("attachment;", dl_res.headers.get("content-disposition", ""))
                self.assertGreater(len(dl_res.content), 0)

                # Download zip bundle
                zip_res = client.get(f"/api/jobs/{job_id}/download?bundle=zip")
                self.assertEqual(zip_res.status_code, 200)
                with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
                    names = zf.namelist()
                    self.assertGreaterEqual(len(names), 3)

                # Delete finished job cleans workspace
                workspace = self.jobs_root / job_id
                self.assertTrue(workspace.exists())
                del_res = client.delete(f"/api/jobs/{job_id}")
                self.assertEqual(del_res.status_code, 200)
                self.assertFalse(workspace.exists())
                self.assertEqual(client.get(f"/api/jobs/{job_id}").status_code, 404)

    def test_job_cooperative_cancellation_via_local_path(self):
        class _SlowFakeTTSEngine(_FakeTTSEngine):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.delay_per_paragraph = 0.15

        with (
            patch("woofbook.web.manager.TTSEngine", _SlowFakeTTSEngine),
            patch(
                "woofbook.web.manager.resolve_weights_path",
                return_value=Path("woof_int8.npz").resolve(),
            ),
        ):
            with self._make_client() as client:
                client.get(f"/auth?token={self.auth_token}", follow_redirects=False)

                submit_res = client.post(
                    "/api/jobs",
                    json={
                        "pdf_path": str(self.sample_pdf),
                        "audio_format": "wav",
                        "merge_master": True,
                    },
                )
                self.assertEqual(submit_res.status_code, 202)
                job_id = submit_res.json()["job_id"]

                cancel_res = client.post(f"/api/jobs/{job_id}/cancel")
                self.assertEqual(cancel_res.status_code, 200)

                deadline = time.time() + 5.0
                status = None
                while time.time() < deadline:
                    job_data = client.get(f"/api/jobs/{job_id}").json()
                    status = job_data["status"]
                    if status in ("cancelled", "completed", "failed"):
                        break
                    time.sleep(0.05)

                self.assertEqual(status, "cancelled")

    def test_shutdown_endpoint_triggers_callback(self):
        with self._make_client() as client:
            client.get(f"/auth?token={self.auth_token}", follow_redirects=False)
            res = client.post("/api/shutdown")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["status"], "shutting_down")
            self.assertTrue(self.shutdown_called.is_set())

    def test_load_index_html_supports_resource_and_meipass(self):
        html = load_index_html()
        self.assertIn("Load Model", html)
        self.assertIn("Shutdown Server", html)

        meipass_dir = self.tmp_path / "meipass"
        static_dir = meipass_dir / "woofbook" / "web" / "static"
        static_dir.mkdir(parents=True)
        (static_dir / "index.html").write_text("<html>MEIPASS</html>", encoding="utf-8")

        with patch.object(sys, "_MEIPASS", str(meipass_dir), create=True):
            self.assertEqual(load_index_html(), "<html>MEIPASS</html>")

    def test_static_assets_serving_mime_types_and_traversal_guard(self):
        with self._make_client() as client:
            root_res = client.get("/")
            self.assertEqual(root_res.status_code, 200)
            self.assertIn("/static/styles.css", root_res.text)
            self.assertIn("/static/app.js", root_res.text)

            css_res = client.get("/static/styles.css")
            self.assertEqual(css_res.status_code, 200)
            self.assertIn("text/css", css_res.headers.get("content-type", ""))
            self.assertIn("#FAF5EE", css_res.text)

            js_res = client.get("/static/app.js")
            self.assertEqual(js_res.status_code, 200)
            self.assertIn("application/javascript", js_res.headers.get("content-type", ""))
            self.assertIn("EventSource", js_res.text)

            svg_res = client.get("/static/scene.svg")
            self.assertEqual(svg_res.status_code, 200)
            self.assertIn("image/svg+xml", svg_res.headers.get("content-type", ""))
            self.assertIn("<svg", svg_res.text)

            favicon_res = client.get("/static/favicon.svg")
            self.assertEqual(favicon_res.status_code, 200)
            self.assertIn("image/svg+xml", favicon_res.headers.get("content-type", ""))
            self.assertIn("<svg", favicon_res.text)

            # Path traversal and missing static assets -> 404
            self.assertEqual(client.get("/static/../server.py").status_code, 404)
            self.assertEqual(client.get("/static/nonexistent.css").status_code, 404)

            # Host validation still protects static assets
            self.assertEqual(
                client.get("/static/styles.css", headers={"Host": "evil.example.com"}).status_code,
                403,
            )

            # UI copy / layout regression checks: clean title, no subtitle/127.0.0.1 badge, favicon, custom dropdown, dark mode, no long dashes
            index_html = root_res.text
            self.assertIn("<title>Woofbook</title>", index_html)
            self.assertIn('href="/static/favicon.svg"', index_html)
            self.assertNotIn("Local Audiobook Generator", index_html)
            self.assertIn('id="shutdown-modal"', index_html)
            self.assertIn('id="theme-toggle-btn"', index_html)
            self.assertIn('role="combobox"', index_html)
            self.assertIn('role="listbox"', index_html)
            self.assertNotIn("Connected: 127.0.0.1", index_html)
            self.assertNotIn("127.0.0.1", index_html)
            self.assertIn("blur(14px) saturate(165%)", css_res.text)
            self.assertIn('html[data-theme="dark"]', css_res.text)
            self.assertIn("prefers-reduced-transparency: reduce", css_res.text)
            self.assertNotIn("has-active-cards", css_res.text)
            self.assertIn("woofbook_theme", js_res.text)
            self.assertNotIn("has-active-cards", js_res.text)

            repo_root = Path(__file__).resolve().parent.parent
            asset_dirs = [repo_root / "woofbook" / "web" / "static"]
            docs_dir = repo_root / "docs"
            self.assertTrue(docs_dir.is_dir())
            self.assertFalse((repo_root / "site").exists())
            asset_dirs.append(docs_dir)
            for asset_dir in asset_dirs:
                for asset_file in asset_dir.rglob("*"):
                    if asset_file.is_file() and asset_file.suffix in {".html", ".css", ".js", ".svg"}:
                        text = asset_file.read_text(encoding="utf-8")
                        for forbidden in ("\u2014", "\u2013", "&mdash;", "&ndash;"):
                            self.assertNotIn(
                                forbidden,
                                text,
                                f"Found forbidden dash {forbidden!r} in {asset_file}",
                            )

            # Docs GitHub Pages subpath & offline checks
            docs_html = (docs_dir / "index.html").read_text(encoding="utf-8")
            docs_js = (docs_dir / "app.js").read_text(encoding="utf-8")
            self.assertTrue((docs_dir / ".nojekyll").is_file())
            self.assertIn('href="./styles.css"', docs_html)
            self.assertIn('src="./app.js"', docs_html)
            self.assertIn('href="./favicon.svg"', docs_html)
            self.assertNotIn('href="/styles.css"', docs_html)
            self.assertNotIn('src="/app.js"', docs_html)
            for forbidden_host in ("api.github.com", "fonts.googleapis.com", "cdn.tailwindcss.com", "unpkg.com"):
                self.assertNotIn(forbidden_host, docs_html)
                self.assertNotIn(forbidden_host, docs_js)
            for archive in (
                "woofbook-windows-x86_64.zip",
                "woofbook-macos-arm64.tar.gz",
                "woofbook-macos-x86_64.tar.gz",
                "woofbook-linux-x86_64.tar.gz",
            ):
                self.assertIn(archive, docs_html)
                self.assertIn(archive, docs_js)


if __name__ == "__main__":
    unittest.main()
