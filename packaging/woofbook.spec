# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

REPO_ROOT = Path(SPECPATH).resolve().parent
WEB_STATIC_DIR = REPO_ROOT / "woofbook" / "web" / "static"

shared_datas = [
    (str(REPO_ROOT / "woof_int8.npz"), "."),
    (str(REPO_ROOT / "underdog_woof" / "respell.tsv"), "underdog_woof"),
]

if WEB_STATIC_DIR.exists():
    for static_file in sorted(WEB_STATIC_DIR.rglob("*")):
        if static_file.is_file():
            rel_parent = static_file.relative_to(WEB_STATIC_DIR).parent
            dest_dir = (
                Path("woofbook/web/static") / rel_parent
                if str(rel_parent) != "."
                else Path("woofbook/web/static")
            )
            shared_datas.append((str(static_file), dest_dir.as_posix()))

shared_binaries = []
core_hiddenimports = [
    "woofbook",
    "underdog_woof",
]

for pkg_name in ("pypdfium2", "pypdfium2_raw", "imageio_ffmpeg"):
    pkg_datas, pkg_binaries, pkg_hiddenimports = collect_all(pkg_name)
    shared_datas.extend(pkg_datas)
    shared_binaries.extend(pkg_binaries)
    core_hiddenimports.extend(pkg_hiddenimports)

server_hiddenimports = [
    *core_hiddenimports,
    "woofbook.web",
    "woofbook.web.launcher",
    "woofbook.web.server",
    "woofbook.web.manager",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "anyio._backends._asyncio",
    "multipart",
    "python_multipart",
]

shared_excludes = [
    "pytest",
    "tkinter",
    "_tkinter",
    "httpx",
    "twine",
    "build",
    "PyInstaller",
]

a_cli = Analysis(
    [str(REPO_ROOT / "packaging" / "entry_cli.py")],
    pathex=[str(REPO_ROOT)],
    binaries=shared_binaries,
    datas=shared_datas,
    hiddenimports=[*core_hiddenimports, "woofbook.cli"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=shared_excludes,
    noarchive=False,
    optimize=0,
)

a_server = Analysis(
    [str(REPO_ROOT / "packaging" / "entry_server.py")],
    pathex=[str(REPO_ROOT)],
    binaries=shared_binaries,
    datas=shared_datas,
    hiddenimports=server_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=shared_excludes,
    noarchive=False,
    optimize=0,
)

pyz_cli = PYZ(a_cli.pure)
pyz_server = PYZ(a_server.pure)

exe_cli = EXE(
    pyz_cli,
    a_cli.scripts,
    [],
    exclude_binaries=True,
    name="woofbook",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

exe_server = EXE(
    pyz_server,
    a_server.scripts,
    [],
    exclude_binaries=True,
    name="woofbook-server",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe_cli,
    a_cli.binaries,
    a_cli.datas,
    exe_server,
    a_server.binaries,
    a_server.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="woofbook",
)
