"""Frozen PyInstaller entrypoint shim for the `woofbook-server` web launcher."""

from woofbook.web.launcher import main

if __name__ == "__main__":
    main()
