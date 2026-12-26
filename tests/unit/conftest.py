"""Pytest fixtures and browser ES-module evaluation helper for M1 unit tests."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

from playwright.sync_api import Browser, Page, sync_playwright
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
UNIT_DIR = Path(__file__).resolve().parent
for path_entry in (str(PROJECT_ROOT), str(UNIT_DIR)):
    if path_entry not in sys.path:
        sys.path.insert(0, path_entry)

from scripts.serve import start_server, stop_server  # noqa: E402


def eval_js(page: Page, async_body: str, arg: Any = None) -> Any:
    """Execute an async JS snippet against the unit harness page."""
    return page.evaluate(f"async (arg) => {{\n{async_body}\n}}", arg)


@pytest.fixture(scope="session")
def project_root() -> Path:
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def base_url():
    server, url, thread = start_server(PROJECT_ROOT, host="127.0.0.1", port=0, quiet=True)
    try:
        yield url
    finally:
        stop_server(server, thread)


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        launched = p.chromium.launch(
            channel="msedge",
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
            ],
        )
        try:
            yield launched
        finally:
            launched.close()


@pytest.fixture
def js_page(browser: Browser, base_url: str):
    page = browser.new_page()
    errors: list[str] = []

    def on_pageerror(err) -> None:
        errors.append(f"pageerror: {err}")

    def on_console(msg) -> None:
        if msg.type == "error":
            errors.append(f"console.error: {msg.text}")

    page.on("pageerror", on_pageerror)
    page.on("console", on_console)
    page.goto(f"{base_url}/tests/unit/harness.html", wait_until="domcontentloaded")
    try:
        yield page
    finally:
        page.close()
        assert errors == [], f"Unexpected browser JS/console errors: {errors}"
