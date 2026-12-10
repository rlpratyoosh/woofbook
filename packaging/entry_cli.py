"""Frozen PyInstaller entrypoint shim for the `woofbook` CLI."""

from woofbook.cli import main

if __name__ == "__main__":
    main()
