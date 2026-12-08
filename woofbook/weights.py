import hashlib
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

from platformdirs import user_cache_dir

from .console import status_icon, supports_ansi

WEIGHTS_FILENAME = "woof_int8.npz"
WEIGHTS_SHA256 = "d895fbbe84b8f4f461e3e94ab48b1164353b1988ce8d365f5aa8263d0de1203e"
DEFAULT_WEIGHTS_URL = (
    "https://github.com/rlpratyoosh/woofbook/releases/latest/download/woof_int8.npz"
)
_DOWNLOAD_CHUNK_BYTES = 64 * 1024
_DOWNLOAD_TIMEOUT_SECONDS = 60


class WeightsDownloadError(RuntimeError):
    """Raised when downloading or verifying model weights fails."""


def get_cached_weights_path() -> Path:
    """Return the user cache path where downloaded weights are stored."""
    return (Path(user_cache_dir("woofbook")) / WEIGHTS_FILENAME).resolve()


def get_weights_download_url() -> str:
    """Resolve the model weights download URL, respecting WOOFBOOK_WEIGHTS_URL."""
    override_url = os.environ.get("WOOFBOOK_WEIGHTS_URL", "").strip()
    return override_url or DEFAULT_WEIGHTS_URL


def compute_file_sha256(file_path: Path) -> str:
    """Compute hex SHA-256 digest of a file."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as file_handle:
        while True:
            chunk = file_handle.read(_DOWNLOAD_CHUNK_BYTES)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def download_weights(
    destination_path: Optional[str | Path] = None,
    url: Optional[str] = None,
    expected_sha256: str = WEIGHTS_SHA256,
    force: bool = False,
    timeout_seconds: int = _DOWNLOAD_TIMEOUT_SECONDS,
) -> Path:
    """Download and SHA-256 verify woof_int8.npz atomically into the cache directory."""
    target_path = (
        Path(destination_path).expanduser().resolve()
        if destination_path is not None
        else get_cached_weights_path()
    )

    if not force and target_path.exists() and target_path.stat().st_size > 0:
        return target_path

    download_url = (url or get_weights_download_url()).strip()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    ansi_enabled = supports_ansi(sys.stdout)
    interactive_tty = bool(getattr(sys.stdout, "isatty", lambda: False)())

    print(
        f"{status_icon('⬇️', '[Download]')} Downloading model weights ({WEIGHTS_FILENAME})..."
    )
    print(f"   Source: {download_url}")
    print(f"   Cache : {target_path}")

    temp_file_path: Optional[Path] = None
    hasher = hashlib.sha256()
    bytes_downloaded = 0

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target_path.parent,
            prefix=f".{WEIGHTS_FILENAME}.",
            suffix=".part",
            delete=False,
        ) as temp_handle:
            temp_file_path = Path(temp_handle.name)
            request = urllib.request.Request(
                download_url,
                headers={"User-Agent": "woofbook-cli"},
            )
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                content_length_header = response.headers.get("Content-Length")
                total_bytes = (
                    int(content_length_header)
                    if content_length_header and content_length_header.isdigit()
                    else None
                )

                while True:
                    chunk = response.read(_DOWNLOAD_CHUNK_BYTES)
                    if not chunk:
                        break
                    temp_handle.write(chunk)
                    hasher.update(chunk)
                    bytes_downloaded += len(chunk)

                    if interactive_tty and total_bytes and total_bytes > 0:
                        pct = min(100, int((bytes_downloaded / total_bytes) * 100))
                        mb_done = bytes_downloaded / (1024 * 1024)
                        mb_total = total_bytes / (1024 * 1024)
                        line = f"   [{pct:3d}%] {mb_done:.1f} / {mb_total:.1f} MB"
                        if ansi_enabled:
                            sys.stdout.write(f"\r{line}\033[K")
                        else:
                            sys.stdout.write(f"\r{line:<40}")
                        sys.stdout.flush()

        if interactive_tty:
            sys.stdout.write("\n")

        actual_sha256 = hasher.hexdigest().lower()
        if expected_sha256 and actual_sha256 != expected_sha256.lower():
            raise WeightsDownloadError(
                f"SHA-256 verification failed for downloaded '{WEIGHTS_FILENAME}': "
                f"expected {expected_sha256}, got {actual_sha256}."
            )

        os.replace(temp_file_path, target_path)
        temp_file_path = None
        print(
            f"{status_icon('✅', '[OK]')} Model weights verified and saved to {target_path}"
        )
        return target_path

    except WeightsDownloadError:
        if temp_file_path is not None:
            temp_file_path.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
        if temp_file_path is not None:
            temp_file_path.unlink(missing_ok=True)
        raise WeightsDownloadError(
            f"Failed to download '{WEIGHTS_FILENAME}' from {download_url}: {exc}\n"
            f"If you are offline or behind a proxy, place '{WEIGHTS_FILENAME}' manually at:\n"
            f"  {target_path}\n"
            "or pass --weights <path> / set WOOF_WEIGHTS_PATH."
        ) from exc
    except BaseException:
        if temp_file_path is not None:
            temp_file_path.unlink(missing_ok=True)
        raise
