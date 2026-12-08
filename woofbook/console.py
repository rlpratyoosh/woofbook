import os
import sys


def configure_console_encoding() -> None:
    """Best-effort UTF-8 console reconfiguration for Windows terminals."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def supports_ansi(stream=None) -> bool:
    """Return True only when the target stream is an interactive ANSI-capable terminal."""
    target = stream or sys.stdout
    isatty = getattr(target, "isatty", None)
    if not callable(isatty) or not isatty():
        return False

    if os.environ.get("TERM") == "dumb":
        return False

    if sys.platform != "win32":
        return True

    if any(
        os.environ.get(var)
        for var in ("WT_SESSION", "ANSICON", "TERM_PROGRAM")
    ) or os.environ.get("ConEmuANSI") == "ON":
        return True

    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
            if mode.value & ENABLE_VIRTUAL_TERMINAL_PROCESSING:
                return True
            if kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING):
                return True
    except Exception:
        pass

    return False


def supports_unicode_icons(stream=None) -> bool:
    """Check whether the target stream encoding can represent Unicode status emojis."""
    target = stream or sys.stdout
    encoding = getattr(target, "encoding", None) or "utf-8"
    try:
        "📖✅❌⚠️🎙️".encode(encoding)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def status_icon(emoji: str, ascii_fallback: str, stream=None) -> str:
    """Return emoji when stream encoding supports it, otherwise an ASCII fallback."""
    return emoji if supports_unicode_icons(stream) else ascii_fallback
