import argparse
import secrets
import socket
import sys
import threading
import webbrowser
from typing import Optional

import uvicorn
from uvicorn.config import LOGGING_CONFIG

from woofbook.console import configure_console_encoding

from .manager import JobManager, ModelManager
from .server import create_app


def _bind_loopback_socket(port: int = 0) -> tuple[socket.socket, int]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(128)
    sock.setblocking(False)
    bound_port = int(sock.getsockname()[1])
    return sock, bound_port


def main(argv: Optional[list[str]] = None) -> None:
    configure_console_encoding()

    parser = argparse.ArgumentParser(
        prog="woofbook-server",
        description="Start the local Woofbook web UI server on 127.0.0.1.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="TCP port to bind on 127.0.0.1 (default: 0 for OS-assigned ephemeral port).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open a web browser after starting.",
    )
    args = parser.parse_args(argv)

    sock, bound_port = _bind_loopback_socket(args.port)
    auth_token = secrets.token_urlsafe(24)
    auth_url = f"http://127.0.0.1:{bound_port}/auth?token={auth_token}"
    allowed_hosts = {
        f"127.0.0.1:{bound_port}",
        f"localhost:{bound_port}",
    }

    model_manager = ModelManager()
    job_manager = JobManager(model_manager=model_manager)

    server_holder: dict[str, uvicorn.Server] = {}

    def request_shutdown() -> None:
        srv = server_holder.get("server")
        if srv is not None:
            srv.should_exit = True

    def on_startup() -> None:
        print("\n" + "=" * 65)
        print("Woofbook local web server running")
        print(f"Open URL: {auth_url}")
        print("Use the 'Shutdown Server' button in the UI or Ctrl+C to stop.")
        print("=" * 65 + "\n", flush=True)

        if not args.no_browser:
            threading.Thread(
                target=lambda: webbrowser.open(auth_url),
                name="woofbook-browser-launch",
                daemon=True,
            ).start()

    app = create_app(
        auth_token=auth_token,
        allowed_hosts=allowed_hosts,
        model_manager=model_manager,
        job_manager=job_manager,
        shutdown_callback=request_shutdown,
        on_startup=on_startup,
    )

    # Fallback cleanly if launched without console streams in a frozen environment.
    resolved_log_config = (
        None if (sys.stdout is None or sys.stderr is None) else LOGGING_CONFIG
    )
    config = uvicorn.Config(
        app=app,
        host="127.0.0.1",
        port=bound_port,
        log_level="info",
        log_config=resolved_log_config,
    )
    server = uvicorn.Server(config=config)
    server_holder["server"] = server

    try:
        server.run(sockets=[sock])
    except KeyboardInterrupt:
        pass
    finally:
        job_manager.shutdown()
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
