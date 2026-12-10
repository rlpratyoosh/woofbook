#!/usr/bin/env python3
"""Build and verify the standalone dual-executable PyInstaller --onedir bundle."""

import argparse
import http.cookiejar
import json
import queue
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import List

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = REPO_ROOT / "packaging" / "woofbook.spec"


def directory_size_bytes(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def create_archive(bundle_dir: Path, archive_path: Path) -> Path:
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    if archive_path.suffix == ".zip":
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(bundle_dir.rglob("*")):
                zf.write(item, item.relative_to(bundle_dir.parent))
    else:
        with tarfile.open(archive_path, "w:gz") as tf:
            tf.add(bundle_dir, arcname=bundle_dir.name)
    return archive_path


def verify_bundle_layout(bundle_dir: Path) -> tuple[Path, Path]:
    exe_suffix = ".exe" if sys.platform == "win32" else ""
    cli_exe = bundle_dir / f"woofbook{exe_suffix}"
    server_exe = bundle_dir / f"woofbook-server{exe_suffix}"

    if not cli_exe.exists():
        raise FileNotFoundError(f"Expected CLI executable not found: {cli_exe}")
    if not server_exe.exists():
        raise FileNotFoundError(f"Expected server executable not found: {server_exe}")

    npz_copies = [p for p in bundle_dir.rglob("woof_int8.npz") if p.is_file()]
    if len(npz_copies) != 1:
        raise RuntimeError(
            f"Expected exactly 1 copy of woof_int8.npz in shared bundle, found {len(npz_copies)}: {npz_copies}"
        )

    static_index = list(bundle_dir.rglob("woofbook/web/static/index.html"))
    if not static_index:
        raise FileNotFoundError("Missing bundled woofbook/web/static/index.html in bundle.")

    lexicons = list(bundle_dir.rglob("underdog_woof/respell.tsv"))
    if not lexicons:
        raise FileNotFoundError("Missing bundled underdog_woof/respell.tsv in bundle.")

    return cli_exe, server_exe


def _smoke_test_cli(cli_exe: Path, sample_pdf: Path) -> None:
    print("Smoke-testing frozen `woofbook` CLI from external temp directory...")
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        isolated_pdf = tmp_path / "sample_book.pdf"
        shutil.copy2(sample_pdf, isolated_pdf)
        out_dir = tmp_path / "audio_out"

        subprocess.run([str(cli_exe), "--help"], cwd=tmp_path, check=True)
        subprocess.run(
            [str(cli_exe), str(isolated_pdf), "--list-chapters"],
            cwd=tmp_path,
            check=True,
        )
        subprocess.run(
            [str(cli_exe), str(isolated_pdf), "--format", "mp3", "-o", str(out_dir)],
            cwd=tmp_path,
            check=True,
        )

        mp3_files = list(out_dir.glob("*.mp3"))
        if len(mp3_files) < 2:
            raise AssertionError(f"Expected chapter + master MP3s, found: {mp3_files}")
        master_mp3 = out_dir / "sample_book_complete.mp3"
        if not master_mp3.exists() or master_mp3.stat().st_size <= 0:
            raise AssertionError(f"Missing or empty master MP3: {master_mp3}")
        print(f"CLI smoke test passed ({len(mp3_files)} MP3 files generated).")


def _smoke_test_server(server_exe: Path, timeout_seconds: float = 20.0) -> None:
    print("Smoke-testing frozen `woofbook-server` from external temp directory...")
    with tempfile.TemporaryDirectory() as tmp_dir:
        server_cwd = Path(tmp_dir)
        proc = subprocess.Popen(
            [str(server_exe), "--no-browser"],
            cwd=server_cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        captured_lines: List[str] = []
        line_queue: queue.Queue[str | None] = queue.Queue()

        def _drain_stdout() -> None:
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    line_queue.put(line)
            finally:
                line_queue.put(None)

        reader = threading.Thread(target=_drain_stdout, daemon=True)
        reader.start()

        try:
            auth_url = None
            deadline = time.time() + timeout_seconds
            while time.time() < deadline:
                remaining = max(0.1, deadline - time.time())
                try:
                    line = line_queue.get(timeout=min(0.5, remaining))
                except queue.Empty:
                    if proc.poll() is not None:
                        break
                    continue

                if line is None:
                    break
                captured_lines.append(line)
                match = re.search(r"http://127\.0\.0\.1:\d+/auth\?token=\S+", line)
                if match:
                    auth_url = match.group(0)
                    break

            if auth_url is None:
                logs = "".join(captured_lines)
                raise RuntimeError(
                    "Timed out or exited before printing authenticated server URL.\n"
                    f"Captured output:\n{logs}"
                )

            base_url = auth_url.split("/auth", 1)[0]

            # 1. Verify unauthenticated /api/model/status is rejected (401).
            try:
                urllib.request.urlopen(f"{base_url}/api/model/status", timeout=5)
                raise AssertionError("Expected HTTP 401 for unauthenticated /api/model/status")
            except urllib.error.HTTPError as err:
                if err.code != 401:
                    raise AssertionError(f"Expected HTTP 401, got {err.code}") from err

            # 2. Exchange token at /auth -> capture woofbook_session cookie -> verify GET / returns 200 HTML.
            cookie_jar = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))
            with opener.open(auth_url, timeout=5) as resp:
                if resp.status != 200:
                    raise AssertionError(f"Expected HTTP 200 from /, got {resp.status}")
                html_body = resp.read().decode("utf-8", errors="replace")
                if "Woofbook" not in html_body:
                    raise AssertionError("Expected Woofbook HTML on GET /")

            for static_asset in ("/static/styles.css", "/static/app.js", "/static/scene.svg"):
                with opener.open(f"{base_url}{static_asset}", timeout=5) as resp:
                    if resp.status != 200 or not resp.read():
                        raise AssertionError(f"Expected non-empty 200 on {static_asset}")

            if not any(cookie.name == "woofbook_session" for cookie in cookie_jar):
                raise AssertionError("Expected woofbook_session cookie after /auth exchange")

            # 3. Verify authenticated GET /api/model/status detects bundled weights.
            with opener.open(f"{base_url}/api/model/status", timeout=5) as resp:
                if resp.status != 200:
                    raise AssertionError(f"Expected HTTP 200 on model status, got {resp.status}")
                status_payload = json.loads(resp.read().decode("utf-8"))
                if not status_payload.get("weights_cached"):
                    raise AssertionError(
                        f"Expected bundled weights_cached=True, got: {status_payload}"
                    )

            # 4. Graceful shutdown via POST /api/shutdown with session cookie.
            shutdown_req = urllib.request.Request(f"{base_url}/api/shutdown", method="POST")
            with opener.open(shutdown_req, timeout=5) as resp:
                if resp.status != 200:
                    raise AssertionError(f"Expected HTTP 200 on shutdown, got {resp.status}")
                shutdown_payload = json.loads(resp.read().decode("utf-8"))
                if shutdown_payload.get("status") != "shutting_down":
                    raise AssertionError(f"Unexpected shutdown payload: {shutdown_payload}")

            exit_code = proc.wait(timeout=10)
            if exit_code != 0:
                logs = "".join(captured_lines)
                raise AssertionError(
                    f"Expected server exit code 0, got {exit_code}.\nLogs:\n{logs}"
                )

            # 5. Confirm zero stray files written to Path.cwd().
            stray_entries = list(server_cwd.iterdir())
            if stray_entries:
                raise AssertionError(
                    f"Expected server not to write to CWD, found: {stray_entries}"
                )

            print(f"Server smoke test passed ({base_url}, exit code 0, CWD untouched).")
        except Exception:
            while not line_queue.empty():
                extra = line_queue.get_nowait()
                if extra:
                    captured_lines.append(extra)
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            print("--- Frozen server captured output ---", file=sys.stderr)
            print("".join(captured_lines), file=sys.stderr)
            raise


def run_smoke_tests(cli_exe: Path, server_exe: Path) -> None:
    sample_pdf = (REPO_ROOT / "books" / "sample_book.pdf").resolve()
    if not sample_pdf.exists():
        raise FileNotFoundError(f"Sample PDF not found for smoke test: {sample_pdf}")

    _smoke_test_cli(cli_exe, sample_pdf)
    _smoke_test_server(server_exe)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build standalone dual-executable Woofbook --onedir bundle."
    )
    parser.add_argument(
        "--dist-dir",
        type=Path,
        default=REPO_ROOT / "dist",
        help="Output directory for PyInstaller dist (default: ./dist).",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=REPO_ROOT / "build" / "pyinstaller",
        help="Working directory for PyInstaller build artifacts.",
    )
    parser.add_argument(
        "--archive-name",
        type=str,
        default=None,
        help="Optional archive filename inside --dist-dir (e.g. woofbook-linux-x86_64.tar.gz).",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run end-to-end smoke tests on both frozen executables from an external temp dir.",
    )
    args = parser.parse_args()

    weights_path = REPO_ROOT / "woof_int8.npz"
    lexicon_path = REPO_ROOT / "underdog_woof" / "respell.tsv"
    static_index = REPO_ROOT / "woofbook" / "web" / "static" / "index.html"
    if not weights_path.exists():
        raise FileNotFoundError(f"Missing model weights required for bundle: {weights_path}")
    if not lexicon_path.exists():
        raise FileNotFoundError(f"Missing lexicon required for bundle: {lexicon_path}")
    if not static_index.exists():
        raise FileNotFoundError(f"Missing web static index.html required for bundle: {static_index}")
    if not SPEC_PATH.exists():
        raise FileNotFoundError(f"Missing PyInstaller spec file: {SPEC_PATH}")

    dist_dir = args.dist_dir.resolve()
    work_dir = args.work_dir.resolve()
    bundle_dir = dist_dir / "woofbook"
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
        str(SPEC_PATH),
    ]
    print(f"Running: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)

    cli_exe, server_exe = verify_bundle_layout(bundle_dir)
    size_mb = directory_size_bytes(bundle_dir) / (1024 * 1024)
    print(f"Built dual-executable --onedir bundle at: {bundle_dir} ({size_mb:.1f} MB)")

    if args.smoke_test:
        run_smoke_tests(cli_exe, server_exe)

    if args.archive_name:
        archive_path = dist_dir / args.archive_name
        create_archive(bundle_dir, archive_path)
        archive_mb = archive_path.stat().st_size / (1024 * 1024)
        print(f"Created archive: {archive_path} ({archive_mb:.1f} MB)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
