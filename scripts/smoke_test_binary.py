#!/usr/bin/env python3
"""Smoke-test a built Woofbook --onedir binary from an external temporary directory."""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-test built Woofbook binary.")
    parser.add_argument(
        "--exe",
        default="woofbook.exe" if sys.platform == "win32" else "woofbook",
        help="Executable filename inside dist/woofbook/ (default: platform binary name).",
    )
    parser.add_argument(
        "--dist-dir",
        type=Path,
        default=REPO_ROOT / "dist" / "woofbook",
        help="Path to the built --onedir bundle directory.",
    )
    args = parser.parse_args()

    binary_path = (args.dist_dir / args.exe).resolve()
    if not binary_path.exists():
        raise FileNotFoundError(f"Built binary not found: {binary_path}")

    sample_pdf = (REPO_ROOT / "books" / "sample_book.pdf").resolve()
    if not sample_pdf.exists():
        raise FileNotFoundError(f"Sample PDF not found: {sample_pdf}")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        isolated_pdf = tmp_path / "sample_book.pdf"
        shutil.copy2(sample_pdf, isolated_pdf)
        out_dir = tmp_path / "audio_out"

        subprocess.run([str(binary_path), "--help"], cwd=tmp_path, check=True)
        subprocess.run(
            [str(binary_path), str(isolated_pdf), "--list-chapters"],
            cwd=tmp_path,
            check=True,
        )
        subprocess.run(
            [
                str(binary_path),
                str(isolated_pdf),
                "--format",
                "mp3",
                "-o",
                str(out_dir),
            ],
            cwd=tmp_path,
            check=True,
        )

        mp3_files = list(out_dir.glob("*.mp3"))
        assert len(mp3_files) >= 2, f"Expected chapter + master MP3s, found: {mp3_files}"
        master_mp3 = out_dir / "sample_book_complete.mp3"
        assert master_mp3.exists() and master_mp3.stat().st_size > 0, (
            f"Missing or empty master MP3: {master_mp3}"
        )
        print(f"Smoke test passed! Generated {len(mp3_files)} MP3 files in {out_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
