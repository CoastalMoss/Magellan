"""Full-app M4 integration tests (bidirectional 2D<->3D, CollisionModal, planeOffset, samples)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, expect
import pytest


ALL_SAMPLE_SPECS = [
    ("screenshot-2d", "2d", True),
    ("themis-1-2d", "2d", True),
    ("themis-2-2d", "2d", True),
    ("screenshot-3d-noncolliding", "3d", True),
    ("themis-1-3d-noncolliding", "3d", True),
    ("themis-2-3d-noncolliding", "3d", True),
    ("screenshot-3d-colliding", "3d", False),
    ("themis-1-3d-colliding", "3d", False),
    ("themis-2-3d-colliding", "3d", False),
]


def _wait_frames(page: Page, count: int = 2) -> None:
    page.evaluate(
        """(n) => new Promise((resolve) => {
            let left = Math.max(1, n);
            const step = () => {
                left -= 1;
                if (left <= 0) resolve();
                else requestAnimationFrame(step);
            };
            requestAnimationFrame(step);
        })""",
        count,
    )


def _export_doc(page: Page) -> dict[str, Any]:
    with page.expect_download() as dl_info:
        page.locator('[data-testid="btn-export-json"]').click()
    dl_path = dl_info.value.path()
    assert dl_path is not None
    return json.loads(Path(dl_path).read_text(encoding="utf-8"))


def _import_doc(page: Page, tmp_path: Path, doc: dict[str, Any], name: str = "m4.json") -> None:
    fpath = tmp_path / name
    fpath.write_text(json.dumps(doc), encoding="utf-8")
    page.locator('[data-testid="input-import-json"]').set_input_files(str(fpath))
    _wait_frames(page, 3)


def _make_box(
    box_id: str,
    text: str,
    x: float,
    y: float,
    z: float = 0,
    width: float = 160,
    height: float = 72,
) -> dict[str, Any]:
    return {
        "id": box_id,
        "text": text,
        "x": x,
        "y": y,
        "z": z,
        "width": width,
        "height": height,
        "depth": 16,
        "shape": "rounded",
        "fillColor": "#ffffff",
        "borderColor": "#1a1a1a",
        "textColor": "#1a1a1a",
        "fontSize": 14,
    }


@pytest.fixture
def m4_page(browser: Browser, base_url: str):
    context = browser.new_context(
        viewport={"width": 1440, "height": 900},
        accept_downloads=True,
    )
    page = context.new_page()
    page.set_default_timeout(15000)
    errors: dict[str, list[str]] = {"pageerror": [], "console": [], "network": []}

    page.on("pageerror", lambda err: errors["pageerror"].append(str(err)))
    page.on(
        "console",
        lambda msg: errors["console"].append(msg.text) if msg.type == "error" else None,
    )
    page.on(
        "requestfailed",
        lambda req: None
        if req.url.endswith("/favicon.ico")
        else errors["network"].append(f"{req.url}: {req.failure}"),
    )
    page.on(
        "response",
        lambda resp: errors["network"].append(f"{resp.url}: HTTP {resp.status}")
        if resp.status >= 400 and not resp.url.endswith("/favicon.ico")
        else None,
    )

    page.goto(f"{base_url}/index.html", wait_until="load")
    page.wait_for_function("() => Boolean(window.__mappa3dApp)")
    page.evaluate("() => window.localStorage.clear()")
    page.reload(wait_until="load")
    page.wait_for_function("() => Boolean(window.__mappa3dApp)")
    expect(page.locator('[data-testid="canvas-2d"]')).to_be_visible()
    _wait_frames(page, 2)
    try:
        yield page, errors
    finally:
        context.close()
        assert errors["pageerror"] == [], f"pageerror(s): {errors['pageerror']}"
        assert errors["console"] == [], f"console.error(s): {errors['console']}"
        assert errors["network"] == [], f"network error(s): {errors['network']}"


def test_m4_full_app_2d_to_3d_webgl_resize_presets_and_hit_targets(m4_page, tmp_path: Path) -> None:
    page, _ = m4_page
    doc_2d = {
        "version": 1,
        "mode": "2d",
        "activePlane": "xy",
        "planeOffset": 0,
        "boxes": {
            "b1": _make_box("b1", "Root Node", -220, 40, 0),
            "b2": _make_box("b2", "Child Node", 220, -40, 0),
        },
        "connectors": {
            "c1": {
                "id": "c1",
                "sourceId": "b1",
                "targetId": "b2",
                "label": "links",
                "style": "solid",
                "routing": "orthogonal",
                "arrow": "end",
                "color": "#2563eb",
            }
        },
    }
    _import_doc(page, tmp_path, doc_2d, "start_2d.json")
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 2
    assert page.locator('[data-testid="canvas-3d"] [data-box-id]').count() == 0

    # Switch 2D -> 3D
    page.locator('[data-testid="btn-mode-3d"]').click()
    expect(page.locator('[data-testid="canvas-3d"] canvas')).to_be_visible()
    _wait_frames(page, 3)

    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    expect(page.locator('[data-testid="canvas-3d"]')).to_be_visible()
    expect(page.locator('[data-testid="canvas-2d"]')).to_be_hidden()
    assert page.locator('[data-testid="canvas-3d-placeholder"]').count() == 0

    # WebGL context active & non-zero dimensions
    webgl_info = page.evaluate(
        """() => {
            const c = document.querySelector('[data-testid="canvas-3d"] canvas');
            const gl = c ? (c.getContext('webgl2') || c.getContext('webgl')) : null;
            return {
                exists: Boolean(c),
                w: c ? c.width : 0,
                h: c ? c.height : 0,
                hasGl: Boolean(gl),
                lost: gl ? gl.isContextLost() : true,
            };
        }"""
    )
    assert webgl_info["exists"] is True
    assert webgl_info["w"] > 0 and webgl_info["h"] > 0
    assert webgl_info["hasGl"] is True and webgl_info["lost"] is False

    # Hit targets exist ONLY in active 3D viewport (0 stale DOM nodes in hidden 2D viewport)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 0
    assert page.locator('[data-testid="canvas-2d"] [data-connector-id]').count() == 0
    assert page.locator('[data-testid="canvas-3d"] [data-box-id]').count() == 2
    assert page.locator('[data-testid="canvas-3d"] [data-connector-id]').count() == 1
    expect(page.locator('[data-box-id="b1"]').first).to_be_visible()
    expect(page.locator('[data-connector-id="c1"]').first).to_be_visible()

    # ResizeObserver 0x0 -> visible recovery in full app
    page.evaluate(
        """() => {
            const vp = document.querySelector('.viewport-stage');
            vp.style.width = '0px';
            vp.style.height = '0px';
        }"""
    )
    _wait_frames(page, 3)
    page.evaluate(
        """() => {
            const vp = document.querySelector('.viewport-stage');
            vp.style.width = '';
            vp.style.height = '';
        }"""
    )
    _wait_frames(page, 4)
    size_after = page.evaluate(
        """() => {
            const c = document.querySelector('[data-testid="canvas-3d"] canvas');
            return { w: c.width, h: c.height, cw: c.clientWidth, ch: c.clientHeight };
        }"""
    )
    assert size_after["cw"] > 200 and size_after["ch"] > 200
    assert size_after["w"] > 200 and size_after["h"] > 200

    # Camera presets visible & functional
    for testid in ("btn-camera-top", "btn-camera-iso", "btn-camera-front"):
        btn = page.locator(f'[data-testid="{testid}"]')
        expect(btn).to_be_visible()
        btn.click()
        _wait_frames(page, 2)

    # Select & drag box in 3D via [data-box-id] hit target
    b2_hit = page.locator('[data-box-id="b2"]').first
    b2_rect = b2_hit.bounding_box()
    assert b2_rect is not None
    sx = b2_rect["x"] + b2_rect["width"] / 2
    sy = b2_rect["y"] + b2_rect["height"] / 2
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx + 80, sy - 60, steps=8)
    page.mouse.up()
    _wait_frames(page, 3)

    moved_doc = _export_doc(page)
    assert moved_doc["boxes"]["b2"]["x"] > 220

    # Select & connect boxes in 3D via tool-connect + hit targets
    page.locator('[data-testid="tool-connect"]').click()
    page.locator('[data-box-id="b2"]').first.click()
    _wait_frames(page, 1)
    page.locator('[data-box-id="b1"]').first.click()
    _wait_frames(page, 2)
    assert len(_export_doc(page)["connectors"]) == 2
    assert page.locator('[data-testid="canvas-3d"] [data-connector-id]').count() == 2

    # Squash back 3D -> 2D
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 3)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 2
    assert page.locator('[data-testid="canvas-3d"] [data-box-id]').count() == 0
    assert page.locator('[data-testid="canvas-3d"] [data-connector-id]').count() == 0


def test_m4_collision_modal_blocking_xss_dismiss_and_highlight_clearing(m4_page, tmp_path: Path) -> None:
    page, _ = m4_page
    xss_label = '<script>window.__xss=99</script><img src=x onerror="window.__xss=100">'
    colliding_doc = {
        "version": 1,
        "mode": "3d",
        "activePlane": "xy",
        "planeOffset": 0,
        "boxes": {
            "a": _make_box("a", xss_label, 0, 0, 0),
            "b": _make_box("b", "Overlapping Layer", 40, 15, 160),
        },
        "connectors": {
            "ab": {
                "id": "ab",
                "sourceId": "a",
                "targetId": "b",
                "label": "depth link",
                "style": "solid",
                "routing": "orthogonal",
                "arrow": "end",
                "color": "#1a1a1a",
            }
        },
    }
    _import_doc(page, tmp_path, colliding_doc, "colliding_xss.json")
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    expect(page.locator('[data-testid="canvas-3d"] canvas')).to_be_visible()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="btn-undo"]')).to_be_disabled()

    canvas_3d = page.locator('[data-testid="canvas-3d"] canvas')
    normal_png = canvas_3d.screenshot()
    before_doc = _export_doc(page)

    # Attempt 3D -> 2D -> blocked
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 3)

    modal = page.locator('[data-testid="collision-modal"]')
    expect(modal).to_be_visible()
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    expect(page.locator('[data-testid="collision-summary"]')).to_contain_text("1 collision(s)")
    expect(page.locator('[data-testid="collision-summary"]')).to_contain_text("XY")

    items = page.locator('[data-testid="collision-list"] [data-collision-item="true"]')
    assert items.count() == 1
    expect(items.first).to_contain_text(xss_label)
    expect(items.first).to_contain_text("Overlapping Layer")
    assert items.first.get_attribute("data-box-a-id") == "a"
    assert items.first.get_attribute("data-box-b-id") == "b"
    assert page.evaluate("() => window.__xss || 0") == 0

    # Undo stack untouched and 3D layout preserved while modal is open
    expect(page.locator('[data-testid="btn-undo"]')).to_be_disabled()
    assert page.evaluate("() => window.__mappa3dApp.getDoc()") == before_doc

    # Collision highlights visible in 3D uiState and canvas pixels
    assert set(page.evaluate("() => window.__mappa3dApp.getUiState().collidingBoxIds")) == {"a", "b"}
    highlighted_png = canvas_3d.screenshot()
    assert highlighted_png != normal_png

    # Keyboard Delete and Ctrl+Z behind modal must NOT mutate state
    page.keyboard.press("Delete")
    page.keyboard.press("Control+z")
    _wait_frames(page, 2)
    assert len(page.evaluate("() => Object.keys(window.__mappa3dApp.getDoc().boxes)")) == 2

    # 1) Dismiss via Escape
    page.keyboard.press("Escape")
    _wait_frames(page, 2)
    expect(modal).to_be_hidden()
    assert page.evaluate("() => window.__mappa3dApp.getUiState().collidingBoxIds") == []
    assert canvas_3d.screenshot() == normal_png

    # 2) Trigger again, dismiss via backdrop click
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(modal).to_be_visible()
    modal.click(position={"x": 10, "y": 10})
    _wait_frames(page, 2)
    expect(modal).to_be_hidden()
    assert page.evaluate("() => window.__mappa3dApp.getUiState().collidingBoxIds") == []

    # 3) Trigger again, dismiss via collision-dismiss button
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(modal).to_be_visible()
    page.locator('[data-testid="collision-dismiss"]').click()
    _wait_frames(page, 2)
    expect(modal).to_be_hidden()
    assert _export_doc(page) == before_doc

    # Isolated highlight clearing on plane switch WITHOUT clicking collision-dismiss first
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(modal).to_be_visible()
    assert set(page.evaluate("() => window.__mappa3dApp.getUiState().collidingBoxIds")) == {"a", "b"}
    page.locator('[data-testid="select-projection-plane"]').select_option("xz", force=True)
    _wait_frames(page, 2)
    expect(modal).to_be_hidden()
    assert page.evaluate("() => window.__mappa3dApp.getUiState().collidingBoxIds") == []
    page.locator('[data-testid="select-projection-plane"]').select_option("xy")
    _wait_frames(page, 2)
    assert canvas_3d.screenshot() == normal_png

    # Box move via Inspector X clears collidingBoxIds and resolves collision
    page.locator('[data-box-id="b"]').first.click()
    x_in = page.locator('[data-testid="inspector-x"]')
    x_in.fill("300")
    x_in.press("Tab")
    _wait_frames(page, 2)
    assert page.evaluate("() => window.__mappa3dApp.getUiState().collidingBoxIds") == []

    # Now non-colliding -> squash succeeds
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
    expect(modal).to_be_hidden()


def test_m4_plane_offset_retention_and_plane_switching(m4_page, tmp_path: Path) -> None:
    page, _ = m4_page
    offset_2d = {
        "version": 1,
        "mode": "2d",
        "activePlane": "xy",
        "planeOffset": 75,
        "boxes": {
            "n1": _make_box("n1", "Offset Node 1", -150, 0, 75),
            "n2": _make_box("n2", "Offset Node 2", 150, 0, 75),
        },
        "connectors": {},
    }
    _import_doc(page, tmp_path, offset_2d, "offset_2d.json")

    # 2D -> 3D preserves planeOffset = 75
    page.locator('[data-testid="btn-mode-3d"]').click()
    expect(page.locator('[data-testid="canvas-3d"] canvas')).to_be_visible()
    _wait_frames(page, 3)
    doc_3d = _export_doc(page)
    assert doc_3d["planeOffset"] == 75
    assert all(b["z"] == 75 for b in doc_3d["boxes"].values())

    # Creating a new box in 3D pins z = planeOffset (75)
    page.locator('[data-testid="tool-add-box"]').click()
    cbox = page.locator('[data-testid="canvas-3d"]').bounding_box()
    assert cbox is not None
    page.mouse.click(cbox["x"] + cbox["width"] / 2, cbox["y"] + cbox["height"] / 2)
    _wait_frames(page, 2)
    doc_after_create = _export_doc(page)
    assert len(doc_after_create["boxes"]) == 3
    assert all(b["z"] == 75 for b in doc_after_create["boxes"].values())

    # Delete newly created box and squash back 3D -> 2D -> planeOffset still 75
    page.locator('[data-testid="btn-delete"]').click()
    _wait_frames(page, 2)
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    doc_back_2d = _export_doc(page)
    assert doc_back_2d["mode"] == "2d"
    assert doc_back_2d["planeOffset"] == 75

    # Plane switching: stacked in Z (XY colliding, XZ and YZ non-colliding)
    layered_3d = {
        "version": 1,
        "mode": "3d",
        "activePlane": "xy",
        "planeOffset": 0,
        "boxes": {
            "front": _make_box("front", "Front", 0, 0, 140),
            "back": _make_box("back", "Back", 20, 10, -140),
        },
        "connectors": {},
    }
    _import_doc(page, tmp_path, layered_3d, "layered_planes.json")

    # XY blocks
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="collision-modal"]')).to_be_visible()
    page.locator('[data-testid="collision-dismiss"]').click()

    # Switch to XZ -> squashes cleanly
    page.locator('[data-testid="select-projection-plane"]').select_option("xz")
    _wait_frames(page, 2)
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
    assert _export_doc(page)["activePlane"] == "xz"

    # Undo back to 3D, switch to YZ -> squashes cleanly
    page.locator('[data-testid="btn-undo"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    page.locator('[data-testid="select-projection-plane"]').select_option("yz")
    _wait_frames(page, 2)
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
    assert _export_doc(page)["activePlane"] == "yz"


def test_m4_undo_redo_across_modes_overlay_cancel_and_connect_reset(m4_page, tmp_path: Path) -> None:
    page, _ = m4_page
    base_doc = {
        "version": 1,
        "mode": "2d",
        "activePlane": "xy",
        "planeOffset": 0,
        "boxes": {
            "u1": _make_box("u1", "Keep Original", -180, 0, 0),
            "u2": _make_box("u2", "Second", 180, 0, 0),
        },
        "connectors": {},
    }
    _import_doc(page, tmp_path, base_doc, "undo_modes.json")

    # 1) 2D -> 3D
    page.locator('[data-testid="btn-mode-3d"]').click()
    expect(page.locator('[data-testid="canvas-3d"] canvas')).to_be_visible()
    _wait_frames(page, 3)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")

    # 2) TextEditOverlay3D Escape cancel must preserve text AND clear editingBoxId
    b1 = page.locator('[data-box-id="u1"]').first
    b1.dblclick()
    ta = page.locator('[data-testid="editor3d-text-overlay"]')
    ta.wait_for(state="visible")
    ta.fill("Discarded Edit")
    page.keyboard.press("Escape")
    ta.wait_for(state="detached")
    _wait_frames(page, 2)
    assert _export_doc(page)["boxes"]["u1"]["text"] == "Keep Original"
    assert page.evaluate("() => window.__mappa3dApp.getUiState().editingBoxId") is None

    # 3) Partial connectSourceId clears on Escape and on mode change
    page.locator('[data-testid="tool-connect"]').click()
    b1.click()
    _wait_frames(page, 2)
    assert page.evaluate("() => window.__mappa3dApp.getUiState().connectSourceId") == "u1"
    page.keyboard.press("Escape")
    _wait_frames(page, 1)
    assert page.evaluate("() => window.__mappa3dApp.getUiState().connectSourceId") is None

    # 4) Modify Z in 3D, squash to 2D, then undo/redo across modes
    b1.click()
    z_in = page.locator('[data-testid="inspector-z"]')
    z_in.fill("110")
    z_in.press("Tab")
    _wait_frames(page, 2)
    assert _export_doc(page)["boxes"]["u1"]["z"] == 110

    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
    assert _export_doc(page)["boxes"]["u1"]["z"] == 0

    # Undo squash -> back to 3D with z=110
    page.locator('[data-testid="btn-undo"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    assert _export_doc(page)["boxes"]["u1"]["z"] == 110

    # Undo Z edit -> z=0 in 3D
    page.locator('[data-testid="btn-undo"]').click()
    _wait_frames(page, 2)
    assert _export_doc(page)["boxes"]["u1"]["z"] == 0

    # Undo 2D->3D -> back to 2D
    page.locator('[data-testid="btn-undo"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")

    # Redo all 3 steps -> back to 2D after squash
    for _ in range(3):
        page.locator('[data-testid="btn-redo"]').click()
        _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")


def test_m4_all_9_samples_and_localstorage_3d_reload(m4_page) -> None:
    page, _ = m4_page

    for sample_id, expected_mode, expect_squash_ok in ALL_SAMPLE_SPECS:
        page.locator('[data-testid="select-sample-map"]').select_option(sample_id)
        page.locator('[data-testid="btn-load-sample"]').click()
        _wait_frames(page, 3)

        expect(page.locator('[data-testid="mode-indicator"]')).to_have_text(expected_mode.upper())
        doc = _export_doc(page)
        assert doc["mode"] == expected_mode
        assert len(doc["boxes"]) > 0
        assert len(doc["connectors"]) > 0

        if expected_mode == "2d":
            page.locator('[data-testid="btn-mode-3d"]').click()
            _wait_frames(page, 3)
            expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
            doc_3d = _export_doc(page)
            assert len(doc_3d["boxes"]) == len(doc["boxes"])
            assert len(doc_3d["connectors"]) == len(doc["connectors"])
            page.locator('[data-testid="btn-mode-2d"]').click()
            _wait_frames(page, 2)
            expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
        else:
            before_3d = doc
            page.locator('[data-testid="btn-mode-2d"]').click()
            _wait_frames(page, 3)
            if expect_squash_ok:
                expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
                expect(page.locator('[data-testid="collision-modal"]')).to_be_hidden()
            else:
                expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
                expect(page.locator('[data-testid="collision-modal"]')).to_be_visible()
                assert page.locator('[data-testid="collision-list"] [data-collision-item="true"]').count() >= 1
                page.locator('[data-testid="collision-dismiss"]').click()
                _wait_frames(page, 2)
                expect(page.locator('[data-testid="collision-modal"]')).to_be_hidden()
                assert _export_doc(page) == before_3d

    # Reload in 3D mode via localStorage persistence
    page.locator('[data-testid="select-sample-map"]').select_option("themis-1-3d-noncolliding")
    page.locator('[data-testid="btn-load-sample"]').click()
    _wait_frames(page, 3)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")

    page.reload(wait_until="load")
    page.wait_for_function("() => Boolean(window.__mappa3dApp)")
    _wait_frames(page, 3)

    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    expect(page.locator('[data-testid="canvas-3d"]')).to_be_visible()
    expect(page.locator('[data-testid="canvas-2d"]')).to_be_hidden()
    assert page.locator('[data-testid="canvas-3d"] [data-box-id]').count() == 17
    assert page.locator('[data-testid="canvas-3d"] [data-connector-id]').count() == 20


def test_m4_domcontentloaded_ready_immediate_3d_import_and_depth_hit_order(
    browser: Browser, base_url: str, tmp_path: Path
) -> None:
    context = browser.new_context(
        viewport={"width": 1440, "height": 900},
        accept_downloads=True,
    )
    page = context.new_page()
    page.set_default_timeout(15000)
    errors: dict[str, list[str]] = {"pageerror": [], "console": [], "network": []}

    page.on("pageerror", lambda err: errors["pageerror"].append(str(err)))
    page.on(
        "console",
        lambda msg: errors["console"].append(msg.text) if msg.type == "error" else None,
    )
    page.on(
        "requestfailed",
        lambda req: None
        if req.url.endswith("/favicon.ico")
        else errors["network"].append(f"{req.url}: {req.failure}"),
    )
    page.on(
        "response",
        lambda resp: errors["network"].append(f"{resp.url}: HTTP {resp.status}")
        if resp.status >= 400 and not resp.url.endswith("/favicon.ico")
        else None,
    )

    try:
        # 1) domcontentloaded + immediate btn-mode-3d click + reload() in 3D mode
        page.goto(f"{base_url}/index.html", wait_until="domcontentloaded")
        page.locator('[data-testid="btn-mode-3d"]').click()
        _wait_frames(page, 2)
        expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
        expect(page.locator('[data-testid="canvas-3d"] canvas')).to_be_visible()

        page.reload(wait_until="domcontentloaded")
        _wait_frames(page, 2)
        expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
        expect(page.locator('[data-testid="canvas-3d"] canvas')).to_be_visible()

        # Reset back to clean 2D session for cold-start 3D JSON import
        page.evaluate("() => window.localStorage.clear()")
        page.reload(wait_until="domcontentloaded")
        _wait_frames(page, 2)
        expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")

        # 2) Import 3D JSON via set_input_files + 3 rAFs -> canvas, camera HUD, hit targets ready
        depth_doc = {
            "version": 1,
            "mode": "3d",
            "activePlane": "xy",
            "planeOffset": 0,
            "boxes": {
                "box-front": _make_box("box-front", "Front Box", 0, 0, 150),
                "box-back": _make_box("box-back", "Back Box", 0, 0, 0),
            },
            "connectors": {},
        }
        fpath = tmp_path / "depth_order_3d.json"
        fpath.write_text(json.dumps(depth_doc), encoding="utf-8")
        page.locator('[data-testid="input-import-json"]').set_input_files(str(fpath))
        _wait_frames(page, 3)

        expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
        expect(page.locator('[data-testid="canvas-3d"] canvas')).to_be_visible()
        expect(page.locator('[data-testid="btn-camera-front"]')).to_be_visible()
        assert page.locator('[data-testid="canvas-3d"] [data-box-id]').count() == 2

        # 3) Depth-ordered hit targets: box-front (z=150) stacks above box-back (z=0)
        page.locator('[data-testid="btn-camera-front"]').click()
        _wait_frames(page, 2)

        z_indices = page.evaluate(
            """() => {
                const front = document.querySelector('[data-box-id="box-front"]');
                const back = document.querySelector('[data-box-id="box-back"]');
                return {
                    frontZ: Number(front?.style.zIndex || 0),
                    backZ: Number(back?.style.zIndex || 0),
                };
            }"""
        )
        assert z_indices["frontZ"] > z_indices["backZ"]

        cbox = page.locator('[data-testid="canvas-3d"]').bounding_box()
        assert cbox is not None
        page.mouse.click(cbox["x"] + cbox["width"] / 2, cbox["y"] + cbox["height"] / 2)
        _wait_frames(page, 2)
        assert page.evaluate("() => window.__mappa3dApp.getUiState().selectedBoxIds") == ["box-front"]

        # Clear selection and verify clicking [data-box-id="box-front"] directly also succeeds
        page.mouse.click(cbox["x"] + 20, cbox["y"] + 20)
        _wait_frames(page, 1)
        assert page.evaluate("() => window.__mappa3dApp.getUiState().selectedBoxIds") == []

        page.locator('[data-box-id="box-front"]').click()
        _wait_frames(page, 2)
        assert page.evaluate("() => window.__mappa3dApp.getUiState().selectedBoxIds") == ["box-front"]
    finally:
        context.close()
        assert errors["pageerror"] == [], f"pageerror(s): {errors['pageerror']}"
        assert errors["console"] == [], f"console.error(s): {errors['console']}"
        assert errors["network"] == [], f"network error(s): {errors['network']}"
