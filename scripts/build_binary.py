#!/usr/bin/env python3
"""Build a standalone PyInstaller --onedir binary bundle for Woofbook."""

import argparse
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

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


def main() -> int:
    parser = argparse.ArgumentParser(description="Build standalone Woofbook --onedir binary.")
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
    args = parser.parse_args()

    weights_path = REPO_ROOT / "woof_int8.npz"
    lexicon_path = REPO_ROOT / "underdog_woof" / "respell.tsv"
    if not weights_path.exists():
        raise FileNotFoundError(f"Missing model weights required for bundle: {weights_path}")
    if not lexicon_path.exists():
        raise FileNotFoundError(f"Missing lexicon required for bundle: {lexicon_path}")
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

    exe_name = "woofbook.exe" if sys.platform == "win32" else "woofbook"
    executable_path = bundle_dir / exe_name
    if not executable_path.exists():
        raise FileNotFoundError(f"Expected built executable not found: {executable_path}")

    size_mb = directory_size_bytes(bundle_dir) / (1024 * 1024)
    print(f"Built --onedir bundle at: {bundle_dir} ({size_mb:.1f} MB)")

    if args.archive_name:
        archive_path = dist_dir / args.archive_name
        create_archive(bundle_dir, archive_path)
        archive_mb = archive_path.stat().st_size / (1024 * 1024)
        print(f"Created archive: {archive_path} ({archive_mb:.1f} MB)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
