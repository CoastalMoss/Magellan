from __future__ import annotations

import functools
import http.server
import os
import re
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Iterator

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

# Ensure tests/e2e modules can be imported cleanly without requiring tests/__init__.py
E2E_DIR = Path(__file__).resolve().parent
if str(E2E_DIR) not in sys.path:
    sys.path.insert(0, str(E2E_DIR))

WORKSPACE_ROOT = E2E_DIR.parents[1]
EDGE_WEBGL_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
]


def _artifacts_root() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "mappa3d-e2e-artifacts"
    return Path.home() / ".mappa3d-e2e-artifacts"


def _sanitize_nodeid(nodeid: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", nodeid).strip("_")[:120]


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[object]):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("mappa3d-e2e")
    group.addoption("--base-url", action="store", default=None, help="Existing Mappa 3D base URL.")
    group.addoption("--headed", action="store_true", default=False, help="Run Edge in headed mode.")
    group.addoption("--slow-mo", action="store", type=int, default=0, help="Playwright slow_mo in ms.")
    group.addoption(
        "--skip-missing-app",
        action="store_true",
        default=False,
        help="Skip live-app tests if index.html is not built yet.",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "harness_smoke: self-contained Edge/SwiftShader WebGL harness smoke test")
    config.addinivalue_line("markers", "allow_console_errors: allow console.error in negative import/storage tests")
    config.addinivalue_line("markers", "tier1: Tier 1 feature coverage E2E tests")
    config.addinivalue_line("markers", "tier2: Tier 2 boundary and corner-case E2E tests")
    config.addinivalue_line("markers", "tier3: Tier 3 pairwise cross-feature combination E2E tests")
    config.addinivalue_line("markers", "tier4: Tier 4 real-world application scenarios and sample map tests")
    config.addinivalue_line("markers", "tier5: Tier 5 white-box adversarial E2E tests")


class _MappaStaticHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".html": "text/html; charset=utf-8",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


class _ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_http(url: str, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0):
                return
        except Exception:
            time.sleep(0.1)
    raise TimeoutError(f"HTTP server at {url} did not become ready within {timeout}s")


def _serve_py_supports_port(serve_py: Path) -> bool:
    try:
        res = subprocess.run(
            [sys.executable, str(serve_py), "--help"],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        return "--port" in (res.stdout + res.stderr)
    except Exception:
        return False


@pytest.fixture(scope="session")
def base_url(pytestconfig: pytest.Config) -> Iterator[str]:
    explicit = pytestconfig.getoption("--base-url") or os.environ.get("MAPPA3D_BASE_URL")
    if explicit:
        yield explicit.rstrip("/")
        return

    port = _find_free_port()
    url = f"http://127.0.0.1:{port}"
    serve_py = WORKSPACE_ROOT / "scripts" / "serve.py"

    if serve_py.is_file() and _serve_py_supports_port(serve_py):
        proc = subprocess.Popen(
            [sys.executable, "-B", str(serve_py), "--port", str(port), "--quiet"],
            cwd=str(WORKSPACE_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            _wait_for_http(url)
            yield url
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        return

    handler = functools.partial(_MappaStaticHandler, directory=str(WORKSPACE_ROOT))
    httpd = _ThreadingHTTPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        _wait_for_http(url)
        yield url
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.fixture(scope="session")
def playwright_instance() -> Iterator[Playwright]:
    with sync_playwright() as pw:
        yield pw


@pytest.fixture(scope="session")
def browser(playwright_instance: Playwright, pytestconfig: pytest.Config) -> Iterator[Browser]:
    b = playwright_instance.chromium.launch(
        channel="msedge",
        headless=not pytestconfig.getoption("--headed"),
        slow_mo=pytestconfig.getoption("--slow-mo"),
        args=EDGE_WEBGL_ARGS,
    )
    try:
        yield b
    finally:
        b.close()


@pytest.fixture
def context(browser: Browser) -> Iterator[BrowserContext]:
    ctx = browser.new_context(
        viewport={"width": 1440, "height": 900},
        accept_downloads=True,
    )
    ctx.tracing.start(screenshots=True, snapshots=True, sources=False)
    try:
        yield ctx
    finally:
        ctx.close()


@pytest.fixture
def page_errors() -> dict[str, list[str]]:
    return {"console": [], "pageerror": [], "requestfailed": []}


@pytest.fixture
def page(
    context: BrowserContext,
    page_errors: dict[str, list[str]],
    request: pytest.FixtureRequest,
) -> Iterator[Page]:
    p = context.new_page()
    p.set_default_timeout(15000)
    p.set_default_navigation_timeout(20000)

    def _on_console(msg) -> None:
        if msg.type == "error":
            page_errors["console"].append(msg.text)

    def _on_pageerror(err) -> None:
        page_errors["pageerror"].append(str(err))

    def _on_req_failed(req) -> None:
        if not req.url.endswith("/favicon.ico"):
            failure = req.failure or "failed"
            page_errors["requestfailed"].append(f"{req.url}: {failure}")

    def _on_response(resp) -> None:
        if resp.status >= 400 and resp.url.startswith("http://127.0.0.1") and not resp.url.endswith("/favicon.ico"):
            page_errors["requestfailed"].append(f"{resp.url}: HTTP {resp.status}")

    p.on("console", _on_console)
    p.on("pageerror", _on_pageerror)
    p.on("requestfailed", _on_req_failed)
    p.on("response", _on_response)

    yield p

    rep_call = getattr(request.node, "rep_call", None)
    rep_setup = getattr(request.node, "rep_setup", None)
    failed = bool((rep_call and rep_call.failed) or (rep_setup and rep_setup.failed))

    if failed:
        artifact_dir = _artifacts_root() / _sanitize_nodeid(request.node.nodeid)
        artifact_dir.mkdir(parents=True, exist_ok=True)
        try:
            p.screenshot(path=str(artifact_dir / "failure.png"), full_page=True)
        except Exception:
            pass
        try:
            context.tracing.stop(path=str(artifact_dir / "trace.zip"))
        except Exception:
            pass
    else:
        try:
            context.tracing.stop()
        except Exception:
            pass

    allow_errors = request.node.get_closest_marker("allow_console_errors") is not None
    if not allow_errors:
        assert not page_errors["pageerror"], f"Uncaught pageerror(s): {page_errors['pageerror']}"
        assert not page_errors["console"], f"Console error(s): {page_errors['console']}"
        assert not page_errors["requestfailed"], f"Failed request(s): {page_errors['requestfailed']}"


@pytest.fixture
def app(
    page: Page,
    base_url: str,
    tmp_path: Path,
    page_errors: dict[str, list[str]],
    pytestconfig: pytest.Config,
):
    from helpers import AppDriver

    index_path = WORKSPACE_ROOT / "index.html"
    if not index_path.is_file():
        msg = f"Mappa 3D entry point not found at {index_path} (M2/M4 not yet present)."
        if pytestconfig.getoption("--skip-missing-app"):
            pytest.skip(msg)
        pytest.fail(msg)

    driver = AppDriver(page=page, base_url=base_url, tmp_path=tmp_path, errors=page_errors)
    driver.goto(clear_storage=True)
    return driver
