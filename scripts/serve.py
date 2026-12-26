"""Lightweight local HTTP static server for Mappa 3D and test harnesses."""

from __future__ import annotations

import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading


class StaticHandler(SimpleHTTPRequestHandler):
    """Static HTTP handler with explicit ES module MIME types and no-store caching."""

    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }

    def __init__(self, *args, directory: str | None = None, quiet: bool = False, **kwargs):
        self.quiet = quiet
        super().__init__(*args, directory=directory, **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self) -> None:
        req_path = self.path.split("?", 1)[0]
        if req_path == "/favicon.ico":
            favicon = Path(self.directory) / "favicon.ico"
            if not favicon.is_file():
                self.send_response(204)
                self.end_headers()
                return
        super().do_GET()

    def log_message(self, format: str, *args) -> None:
        if not self.quiet:
            super().log_message(format, *args)


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server that ignores harmless client connection abort errors."""

    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address) -> None:
        _, exc_value, _ = sys.exc_info()
        if isinstance(exc_value, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def start_server(
    directory: str | Path,
    host: str = "127.0.0.1",
    port: int = 0,
    quiet: bool = True,
) -> tuple[ThreadingHTTPServer, str, threading.Thread]:
    """Start the static HTTP server in a background daemon thread and return (server, base_url, thread)."""
    serve_dir = str(Path(directory).resolve())
    handler = functools.partial(StaticHandler, directory=serve_dir, quiet=quiet)
    server = QuietThreadingHTTPServer((host, port), handler)
    actual_host, actual_port = server.server_address[:2]
    base_url = f"http://{actual_host}:{actual_port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, base_url, thread


def stop_server(server: ThreadingHTTPServer, thread: threading.Thread) -> None:
    """Shut down and clean up a running static HTTP server."""
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve Mappa 3D static files.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Port to bind (default: 8080; 0 for ephemeral)")
    parser.add_argument(
        "--dir",
        default=str(Path(__file__).resolve().parent.parent),
        help="Directory to serve (default: repository root)",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress request logs")
    args = parser.parse_args()

    server, base_url, thread = start_server(args.dir, host=args.host, port=args.port, quiet=args.quiet)
    if not args.quiet:
        print(f"Serving {Path(args.dir).resolve()} at {base_url}", flush=True)
    try:
        thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        stop_server(server, thread)


if __name__ == "__main__":
    main()
