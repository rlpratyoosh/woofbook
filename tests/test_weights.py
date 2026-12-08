import hashlib
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from woofbook.weights import (
    DEFAULT_WEIGHTS_URL,
    WeightsDownloadError,
    download_weights,
    get_weights_download_url,
)


class _MockHTTPResponse:
    def __init__(self, payload: bytes, chunk_size: int = 1024):
        self._payload = payload
        self._offset = 0
        self._chunk_size = chunk_size
        self.headers = {"Content-Length": str(len(payload))}

    def read(self, size: int = -1) -> bytes:
        if self._offset >= len(self._payload):
            return b""
        take = self._chunk_size if size < 0 else min(size, self._chunk_size)
        chunk = self._payload[self._offset : self._offset + take]
        self._offset += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestWeightsDownloader(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.cache_dir = Path(self.tmp_dir.name)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_cache_hit_skips_network_download(self):
        cached_weights = self.cache_dir / "woof_int8.npz"
        cached_weights.write_bytes(b"already-cached-weights")

        with patch("woofbook.weights.urllib.request.urlopen") as mock_urlopen:
            resolved = download_weights(destination_path=cached_weights)

        self.assertEqual(resolved, cached_weights.resolve())
        mock_urlopen.assert_not_called()

    def test_download_writes_atomically_and_verifies_sha256(self):
        payload = b"valid-model-weights-payload" * 20
        expected_sha256 = hashlib.sha256(payload).hexdigest()
        target_path = self.cache_dir / "woof_int8.npz"

        with patch(
            "woofbook.weights.urllib.request.urlopen",
            return_value=_MockHTTPResponse(payload),
        ) as mock_urlopen:
            downloaded = download_weights(
                destination_path=target_path,
                url="https://example.com/woof_int8.npz",
                expected_sha256=expected_sha256,
            )

        self.assertEqual(downloaded, target_path.resolve())
        self.assertTrue(target_path.exists())
        self.assertEqual(target_path.read_bytes(), payload)
        self.assertEqual(list(self.cache_dir.glob("*.part")), [])
        mock_urlopen.assert_called_once()

    def test_sha256_mismatch_raises_and_cleans_temp_file(self):
        payload = b"corrupted-model-weights"
        target_path = self.cache_dir / "woof_int8.npz"

        with patch(
            "woofbook.weights.urllib.request.urlopen",
            return_value=_MockHTTPResponse(payload),
        ):
            with self.assertRaises(WeightsDownloadError):
                download_weights(
                    destination_path=target_path,
                    url="https://example.com/woof_int8.npz",
                    expected_sha256="0" * 64,
                )

        self.assertFalse(target_path.exists())
        self.assertEqual(list(self.cache_dir.glob("*.part")), [])

    def test_network_error_cleans_temp_file_and_gives_actionable_error(self):
        target_path = self.cache_dir / "woof_int8.npz"

        with patch(
            "woofbook.weights.urllib.request.urlopen",
            side_effect=urllib.error.URLError("offline"),
        ):
            with self.assertRaises(WeightsDownloadError) as ctx:
                download_weights(destination_path=target_path)

        self.assertFalse(target_path.exists())
        self.assertEqual(list(self.cache_dir.glob("*.part")), [])
        self.assertIn("--weights", str(ctx.exception))

    def test_woofbook_weights_url_env_override_is_respected(self):
        custom_url = "https://mirror.example.org/custom/woof_int8.npz"
        original = os.environ.get("WOOFBOOK_WEIGHTS_URL")
        try:
            os.environ["WOOFBOOK_WEIGHTS_URL"] = custom_url
            self.assertEqual(get_weights_download_url(), custom_url)

            payload = b"mirror-weights"
            expected_sha256 = hashlib.sha256(payload).hexdigest()
            target_path = self.cache_dir / "woof_int8.npz"

            with patch(
                "woofbook.weights.urllib.request.urlopen",
                return_value=_MockHTTPResponse(payload),
            ) as mock_urlopen:
                download_weights(
                    destination_path=target_path,
                    expected_sha256=expected_sha256,
                )

            req = mock_urlopen.call_args[0][0]
            self.assertEqual(req.full_url, custom_url)

            os.environ.pop("WOOFBOOK_WEIGHTS_URL", None)
            self.assertEqual(get_weights_download_url(), DEFAULT_WEIGHTS_URL)
        finally:
            if original is not None:
                os.environ["WOOFBOOK_WEIGHTS_URL"] = original
            else:
                os.environ.pop("WOOFBOOK_WEIGHTS_URL", None)

    def test_tts_engine_triggers_download_when_default_weights_missing(self):
        from woofbook.tts_engine import TTSEngine

        missing_path = self.cache_dir / "missing_default.npz"
        real_weights = Path("woof_int8.npz").resolve()
        with (
            patch("woofbook.tts_engine.DEFAULT_MODEL_WEIGHTS_PATH", str(missing_path)),
            patch("woofbook.tts_engine.resolve_weights_path", return_value=missing_path),
            patch("woofbook.tts_engine.download_weights", return_value=real_weights) as mock_dl,
        ):
            engine = TTSEngine()
            mock_dl.assert_called_once()
            self.assertEqual(engine.model_weights_path, real_weights)


if __name__ == "__main__":
    unittest.main()
