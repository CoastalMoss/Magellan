"""Unit & browser integration tests for M3 src/editor3d/* (F10, F11, F12)."""

from __future__ import annotations

import math
from typing import Any

import pytest
from playwright.sync_api import Browser, Page


@pytest.fixture
def page_3d(browser: Browser, base_url: str):
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    errors: list[str] = []

    def on_pageerror(err) -> None:
        errors.append(f"pageerror: {err}")

    def on_console(msg) -> None:
        if msg.type == "error":
            errors.append(f"console.error: {msg.text}")

    def on_requestfailed(req) -> None:
        errors.append(f"requestfailed: {req.url} ({req.failure})")

    def on_response(resp) -> None:
        if resp.status >= 400 and not resp.url.endswith("/favicon.ico"):
            errors.append(f"http {resp.status}: {resp.url}")

    page.on("pageerror", on_pageerror)
    page.on("console", on_console)
    page.on("requestfailed", on_requestfailed)
    page.on("response", on_response)

    page.goto(f"{base_url}/tests/unit/harness_3d.html", wait_until="domcontentloaded")
    page.wait_for_function("() => window.__harness3dReady === true")
    try:
        yield page
    finally:
        page.close()
        assert errors == [], f"Unexpected 3D harness errors: {errors}"


def _wait_frames(page: Page, count: int = 2) -> None:
    page.evaluate(
        f"""() => new Promise((resolve) => {{
            let left = {count};
            const step = () => {{
                left -= 1;
                if (left <= 0) resolve();
                else requestAnimationFrame(step);
            }};
            requestAnimationFrame(step);
        }})"""
    )


def _setup_doc(page: Page, boxes: list[dict[str, Any]], connectors: list[dict[str, Any]] | None = None, active_plane: str = "xy", plane_offset: float = 0) -> dict[str, Any]:
    return page.evaluate(
        """async ({ boxes, connectors, activePlane, planeOffset }) => {
            const m = await import('/src/core/model.js');
            let doc = m.createDocument({ mode: '3d', activePlane, planeOffset });
            for (const b of boxes) {
                doc = m.createBox(doc, b);
            }
            for (const c of (connectors || [])) {
                doc = m.createConnector(doc, c);
            }
            window.__harness3d.setDoc(doc);
            window.__harness3d.resetEvents();
            return doc;
        }""",
        {
            "boxes": boxes,
            "connectors": connectors or [],
            "activePlane": active_plane,
            "planeOffset": plane_offset,
        },
    )


def _cam_state(page: Page) -> dict[str, Any]:
    return page.evaluate("() => window.__harness3d.scene.getCameraState()")


def _box_bounds(page: Page, box_id: str) -> dict[str, Any]:
    return page.evaluate("(id) => window.__harness3d.scene.getBoxScreenBounds(id)", box_id)


def test_f10_init_webgl_and_orbit_pan_zoom(page_3d: Page) -> None:
    ready_info = page_3d.evaluate("() => window.__harness3dReadyInfo")
    assert ready_info == {"mode": "3d", "webgl": True}

    canvas_info = page_3d.evaluate(
        """() => {
            const c = document.querySelector('#scene-root canvas');
            const gl = c.getContext('webgl2') || c.getContext('webgl');
            return {
                exists: Boolean(c),
                width: c.width,
                height: c.height,
                hasGl: Boolean(gl),
                lost: gl ? gl.isContextLost() : true,
            };
        }"""
    )
    assert canvas_info["exists"] is True
    assert canvas_info["width"] > 0 and canvas_info["height"] > 0
    assert canvas_info["hasGl"] is True and canvas_info["lost"] is False

    doc_before = page_3d.evaluate("() => window.__harness3d.getDoc()")
    c0 = _cam_state(page_3d)

    # Orbit (left-drag on empty canvas)
    page_3d.mouse.move(100, 100)
    page_3d.mouse.down()
    page_3d.mouse.move(260, 190, steps=8)
    page_3d.mouse.up()
    _wait_frames(page_3d)
    c1 = _cam_state(page_3d)
    assert math.hypot(c1["position"]["x"] - c0["position"]["x"], c1["position"]["y"] - c0["position"]["y"]) > 0.5

    # Pan (right-drag on empty canvas)
    page_3d.mouse.move(100, 100)
    page_3d.mouse.down(button="right")
    page_3d.mouse.move(220, 180, steps=8)
    page_3d.mouse.up(button="right")
    _wait_frames(page_3d)
    c2 = _cam_state(page_3d)
    assert math.hypot(c2["target"]["x"] - c1["target"]["x"], c2["target"]["y"] - c1["target"]["y"]) > 0.1

    # Zoom (wheel)
    d_before = math.dist(
        [c2["position"]["x"], c2["position"]["y"], c2["position"]["z"]],
        [c2["target"]["x"], c2["target"]["y"], c2["target"]["z"]],
    )
    page_3d.mouse.move(640, 360)
    page_3d.mouse.wheel(0, -400)
    _wait_frames(page_3d)
    c3 = _cam_state(page_3d)
    d_after = math.dist(
        [c3["position"]["x"], c3["position"]["y"], c3["position"]["z"]],
        [c3["target"]["x"], c3["target"]["y"], c3["target"]["z"]],
    )
    assert d_after < d_before

    doc_after = page_3d.evaluate("() => window.__harness3d.getDoc()")
    assert doc_after == doc_before


def test_f10_presets_hud_fit_and_resize_observer(page_3d: Page) -> None:
    # Empty fitToContent is a safe no-op
    c_empty_before = _cam_state(page_3d)
    page_3d.evaluate("() => window.__harness3d.scene.fitToContent()")
    c_empty_after = _cam_state(page_3d)
    assert c_empty_after == c_empty_before

    _setup_doc(
        page_3d,
        [
            {"id": "b1", "text": "Far Left", "x": -1100, "y": -500, "z": 0},
            {"id": "b2", "text": "Far Right", "x": 1100, "y": 500, "z": 120},
        ],
    )

    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    page_3d.evaluate("() => window.__harness3d.scene.fitToContent()")
    _wait_frames(page_3d)
    cam_front = _cam_state(page_3d)

    for bid in ("b1", "b2"):
        bounds = _box_bounds(page_3d, bid)
        assert bounds["visible"] is True
        assert 0 <= bounds["left"] and bounds["right"] <= 1280
        assert 0 <= bounds["top"] and bounds["bottom"] <= 720

    # HUD buttons work without firing canvas onSelect
    page_3d.evaluate("() => window.__harness3d.resetEvents()")
    page_3d.locator('[data-testid="btn-camera-top"]').click()
    _wait_frames(page_3d)
    cam_top = _cam_state(page_3d)
    assert cam_top["position"]["y"] > cam_front["position"]["y"]

    page_3d.locator('[data-testid="btn-camera-iso"]').click()
    _wait_frames(page_3d)
    cam_iso = _cam_state(page_3d)
    assert cam_iso["position"]["x"] > 0.5 and cam_iso["position"]["y"] > 0.5 and cam_iso["position"]["z"] > 0.5

    page_3d.locator('[data-testid="btn-camera-front"]').click()
    _wait_frames(page_3d)
    cam_front_2 = _cam_state(page_3d)
    assert abs(cam_front_2["position"]["z"] - cam_front["position"]["z"]) < 0.05

    events = page_3d.evaluate("() => window.__harness3d.getEvents()")
    assert [e for e in events if e["type"] == "onSelect"] == []

    # ResizeObserver ignores 0x0 and recovers cleanly on non-zero size
    page_3d.evaluate(
        """() => {
            const root = document.getElementById('scene-root');
            root.style.width = '0px';
            root.style.height = '0px';
        }"""
    )
    _wait_frames(page_3d, 3)
    page_3d.evaluate(
        """() => {
            const root = document.getElementById('scene-root');
            root.style.width = '960px';
            root.style.height = '540px';
        }"""
    )
    _wait_frames(page_3d, 3)
    size_after = page_3d.evaluate(
        """() => {
            const c = document.querySelector('#scene-root canvas');
            return { cw: c.clientWidth, ch: c.clientHeight, w: c.width, h: c.height };
        }"""
    )
    assert size_after["cw"] == 960 and size_after["ch"] == 540
    assert size_after["w"] >= 960 and size_after["h"] >= 540


def test_f11_all_9_shapes_transparent_and_collision_highlight(page_3d: Page) -> None:
    shapes = [
        "rounded",
        "rect",
        "circle",
        "diamond",
        "hexagon",
        "pentagon",
        "cylinder",
        "sticky",
        "text",
    ]
    boxes = []
    for idx, shape in enumerate(shapes):
        col = idx % 3
        row = idx // 3
        is_text = shape == "text"
        boxes.append(
            {
                "id": f"s_{shape}",
                "text": f"Shape {shape}\nLine Two Wraps Nicely",
                "x": (col - 1) * 240,
                "y": (1 - row) * 140,
                "z": 0,
                "width": 170,
                "height": 84,
                "depth": 14,
                "shape": shape,
                "fillColor": "transparent" if is_text else ("#fef08a" if shape == "sticky" else "#e0f2fe"),
                "borderColor": "transparent" if is_text else ("#eab308" if shape == "sticky" else "#0284c7"),
                "textColor": "#0f172a",
                "fontSize": 13,
            }
        )

    _setup_doc(page_3d, boxes)
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('iso')")
    page_3d.evaluate("() => window.__harness3d.scene.fitToContent()")
    _wait_frames(page_3d)

    canvas = page_3d.locator("#scene-root canvas")
    png_normal = canvas.screenshot()
    assert len(png_normal) > 2000

    # Collision highlight produces unmistakable pixel change and reverts cleanly
    page_3d.evaluate("() => window.__harness3d.setCollidingBoxIds(['s_rounded', 's_diamond'])")
    _wait_frames(page_3d)
    png_colliding = canvas.screenshot()
    assert png_colliding != png_normal

    page_3d.evaluate("() => window.__harness3d.setCollidingBoxIds([])")
    _wait_frames(page_3d)
    png_cleared = canvas.screenshot()
    assert png_cleared == png_normal


def test_f11_raycast_selection_and_empty_click(page_3d: Page) -> None:
    _setup_doc(
        page_3d,
        [
            {"id": "boxA", "text": "Alpha", "x": -180, "y": 0, "z": 0},
            {"id": "boxB", "text": "Beta", "x": 180, "y": 0, "z": 0},
        ],
    )
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    _wait_frames(page_3d)

    bounds_a = _box_bounds(page_3d, "boxA")
    page_3d.mouse.click(bounds_a["centerX"], bounds_a["centerY"])
    _wait_frames(page_3d)
    assert page_3d.evaluate("() => window.__harness3d.getUiState().selectedBoxIds") == ["boxA"]

    bounds_b = _box_bounds(page_3d, "boxB")
    page_3d.mouse.click(bounds_b["centerX"], bounds_b["centerY"])
    _wait_frames(page_3d)
    assert page_3d.evaluate("() => window.__harness3d.getUiState().selectedBoxIds") == ["boxB"]

    # Empty click clears selection
    page_3d.mouse.click(40, 40)
    _wait_frames(page_3d)
    assert page_3d.evaluate("() => window.__harness3d.getUiState().selectedBoxIds") == []


@pytest.mark.parametrize(
    ("plane", "preset", "invariant_axis", "offset"),
    [
        ("xy", "front", "z", 45),
        ("xz", "top", "y", -30),
        ("yz", "iso", "x", 60),
    ],
)
def test_f11_active_plane_drag(page_3d: Page, plane: str, preset: str, invariant_axis: str, offset: float) -> None:
    init_pos = {"x": 0, "y": 0, "z": 0}
    init_pos[invariant_axis] = offset
    _setup_doc(
        page_3d,
        [{"id": "drag1", "text": "Move Me", **init_pos}],
        active_plane=plane,
        plane_offset=offset,
    )
    page_3d.evaluate("(p) => window.__harness3d.scene.setCameraPreset(p)", preset)
    _wait_frames(page_3d)

    cam_before = _cam_state(page_3d)
    bounds = _box_bounds(page_3d, "drag1")
    sx, sy = bounds["centerX"], bounds["centerY"]

    page_3d.mouse.move(sx, sy)
    page_3d.mouse.down()
    page_3d.mouse.move(sx + 120, sy - 70, steps=10)
    page_3d.mouse.up()
    _wait_frames(page_3d)

    cam_after = _cam_state(page_3d)
    assert cam_after == cam_before

    box = page_3d.evaluate("() => window.__harness3d.getDoc().boxes.drag1")
    assert box[invariant_axis] == offset
    changed = [ax for ax in ("x", "y", "z") if ax != invariant_axis and abs(box[ax] - init_pos[ax]) > 10]
    assert len(changed) >= 1

    # Already-selected box dragged from its center in front view must still move in XY plane (not Z-handle)
    page_3d.evaluate("() => window.__harness3d.setUiState({ selectedBoxIds: ['drag1'] })")
    _wait_frames(page_3d)
    if plane == "xy":
        bounds2 = _box_bounds(page_3d, "drag1")
        x_before_2, y_before_2 = box["x"], box["y"]
        page_3d.mouse.move(bounds2["centerX"], bounds2["centerY"])
        page_3d.mouse.down()
        page_3d.mouse.move(bounds2["centerX"] - 80, bounds2["centerY"] + 50, steps=8)
        page_3d.mouse.up()
        _wait_frames(page_3d)
        box2 = page_3d.evaluate("() => window.__harness3d.getDoc().boxes.drag1")
        assert box2["z"] == offset
        assert abs(box2["x"] - x_before_2) > 10 or abs(box2["y"] - y_before_2) > 10

    move_events = [e for e in page_3d.evaluate("() => window.__harness3d.getEvents()") if e["type"] == "onMoveBox"]
    assert len(move_events) == (2 if plane == "xy" else 1)


def test_f11_z_depth_drag_via_handle_and_shift_drag(page_3d: Page) -> None:
    _setup_doc(
        page_3d,
        [{"id": "zbox", "text": "Depth Box", "x": 0, "y": 0, "z": 0}],
        active_plane="xy",
        plane_offset=0,
    )

    # 1. Z-handle drag in Iso view
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('iso')")
    page_3d.evaluate("() => window.__harness3d.setUiState({ selectedBoxIds: ['zbox'] })")
    _wait_frames(page_3d)

    cam_before = _cam_state(page_3d)
    zh = page_3d.evaluate("() => window.__harness3d.scene.getZHandleScreenPoint('zbox')")
    assert zh is not None and zh["visible"] is True

    page_3d.mouse.move(zh["x"], zh["y"])
    page_3d.mouse.down()
    page_3d.mouse.move(zh["x"] + 90, zh["y"] - 40, steps=10)
    page_3d.mouse.up()
    _wait_frames(page_3d)

    assert _cam_state(page_3d) == cam_before
    box_after_handle = page_3d.evaluate("() => window.__harness3d.getDoc().boxes.zbox")
    assert abs(box_after_handle["z"]) >= 20
    assert box_after_handle["z"] % 20 == 0
    assert box_after_handle["x"] == 0 and box_after_handle["y"] == 0

    # 2. Shift+drag on box in Front XY view (head-on fallback; must NOT pan OrbitControls!)
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    _wait_frames(page_3d)
    cam_front_before = _cam_state(page_3d)
    bounds = _box_bounds(page_3d, "zbox")
    z_before = box_after_handle["z"]

    page_3d.keyboard.down("Shift")
    page_3d.mouse.move(bounds["centerX"], bounds["centerY"])
    page_3d.mouse.down()
    page_3d.mouse.move(bounds["centerX"], bounds["centerY"] - 80, steps=10)
    page_3d.mouse.up()
    page_3d.keyboard.up("Shift")
    _wait_frames(page_3d)

    assert _cam_state(page_3d) == cam_front_before
    box_after_shift = page_3d.evaluate("() => window.__harness3d.getDoc().boxes.zbox")
    assert box_after_shift["z"] >= z_before + 20
    assert box_after_shift["z"] % 20 == 0
    assert box_after_shift["x"] == 0 and box_after_shift["y"] == 0


def test_f11_resize_handle_drag(page_3d: Page) -> None:
    _setup_doc(
        page_3d,
        [{"id": "rbox", "text": "Resize", "x": 0, "y": 0, "z": 0, "width": 160, "height": 72}],
    )
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    page_3d.evaluate("() => window.__harness3d.setUiState({ selectedBoxIds: ['rbox'] })")
    _wait_frames(page_3d)

    rh = page_3d.evaluate("() => window.__harness3d.scene.getResizeHandleScreenPoint('rbox', 1, 1)")
    assert rh is not None and rh["visible"] is True

    page_3d.mouse.move(rh["x"], rh["y"])
    page_3d.mouse.down()
    page_3d.mouse.move(rh["x"] + 80, rh["y"] - 80, steps=8)
    page_3d.mouse.up()
    _wait_frames(page_3d)

    box = page_3d.evaluate("() => window.__harness3d.getDoc().boxes.rbox")
    assert box["width"] > 170
    assert box["height"] > 80
    # Opposite-corner anchoring: dragging top-right (+1, +1) keeps bottom-left (-80, -36) fixed
    left_edge = box["x"] - box["width"] / 2
    bottom_edge = box["y"] - box["height"] / 2
    assert abs(left_edge - (-80.0)) < 1e-2
    assert abs(bottom_edge - (-36.0)) < 1e-2
    # Dragged right & top edges snap to default 20px grid
    right_edge = box["x"] + box["width"] / 2
    top_edge = box["y"] + box["height"] / 2
    assert abs(right_edge % 20) < 1e-2 or abs((right_edge % 20) - 20) < 1e-2
    assert abs(top_edge % 20) < 1e-2 or abs((top_edge % 20) - 20) < 1e-2


def test_f11_inline_text_edit_commit_multiline_and_cancel(page_3d: Page) -> None:
    _setup_doc(
        page_3d,
        [{"id": "t1", "text": "Original", "x": 0, "y": 0, "z": 0}],
    )
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    _wait_frames(page_3d)

    bounds = _box_bounds(page_3d, "t1")
    page_3d.mouse.dblclick(bounds["centerX"], bounds["centerY"])

    ta = page_3d.locator('[data-testid="editor3d-text-overlay"]')
    ta.wait_for(state="visible")

    # Backspace inside textarea must NOT delete the box
    ta.fill("Hello")
    page_3d.keyboard.press("Backspace")
    assert page_3d.evaluate("() => Boolean(window.__harness3d.getDoc().boxes.t1)") is True

    # Shift+Enter inserts newline without committing
    page_3d.keyboard.press("Shift+Enter")
    page_3d.keyboard.type("World")
    assert ta.is_visible()

    # Enter commits
    page_3d.keyboard.press("Enter")
    ta.wait_for(state="detached")
    assert page_3d.evaluate("() => window.__harness3d.getDoc().boxes.t1.text") == "Hell\nWorld"

    # Enter key on selected box opens overlay; Escape cancels without modifying text
    page_3d.keyboard.press("Enter")
    ta.wait_for(state="visible")
    ta.fill("Discarded")
    page_3d.keyboard.press("Escape")
    ta.wait_for(state="detached")
    assert page_3d.evaluate("() => window.__harness3d.getDoc().boxes.t1.text") == "Hell\nWorld"


def test_f11_add_box_and_delete_key(page_3d: Page) -> None:
    _setup_doc(page_3d, [], active_plane="xy", plane_offset=48)
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    page_3d.evaluate("() => window.__harness3d.setTool('add-box')")
    _wait_frames(page_3d)

    page_3d.mouse.click(560, 320)
    _wait_frames(page_3d)

    doc = page_3d.evaluate("() => window.__harness3d.getDoc()")
    assert len(doc["boxes"]) == 1
    created = next(iter(doc["boxes"].values()))
    assert created["z"] == 48

    # Selected box can be deleted with Delete key
    page_3d.keyboard.press("Delete")
    _wait_frames(page_3d)
    assert len(page_3d.evaluate("() => Object.keys(window.__harness3d.getDoc().boxes)")) == 0

    # xz plane add-box pins y = planeOffset, and Backspace deletes selected connector
    _setup_doc(
        page_3d,
        [
            {"id": "b1", "text": "B1", "x": -150, "y": -25, "z": 0},
            {"id": "b2", "text": "B2", "x": 150, "y": -25, "z": 0},
        ],
        [{"id": "k1", "sourceId": "b1", "targetId": "b2"}],
        active_plane="xz",
        plane_offset=-25,
    )
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('top')")
    page_3d.evaluate("() => window.__harness3d.setTool('add-box')")
    _wait_frames(page_3d)
    page_3d.mouse.click(640, 220)
    _wait_frames(page_3d)
    boxes_xz = page_3d.evaluate("() => window.__harness3d.getDoc().boxes")
    assert len(boxes_xz) == 3
    newest_id = [k for k in boxes_xz if k not in ("b1", "b2")][0]
    assert boxes_xz[newest_id]["y"] == -25

    page_3d.evaluate("() => window.__harness3d.setUiState({ selectedBoxIds: [], selectedConnectorId: 'k1' })")
    _wait_frames(page_3d)
    page_3d.keyboard.press("Backspace")
    _wait_frames(page_3d)
    assert len(page_3d.evaluate("() => Object.keys(window.__harness3d.getDoc().connectors)")) == 0


def test_f12_connectors_styles_arrows_labels_live_update_and_connect_tool(page_3d: Page) -> None:
    _setup_doc(
        page_3d,
        [
            {"id": "a", "text": "Start", "x": -240, "y": 60, "z": 0},
            {"id": "b", "text": "End", "x": 240, "y": -60, "z": 80},
            {"id": "c", "text": "Other", "x": 0, "y": 240, "z": 0},
        ],
        [
            {
                "id": "c1",
                "sourceId": "a",
                "targetId": "b",
                "label": "Orthogonal Link",
                "style": "solid",
                "routing": "orthogonal",
                "arrow": "end",
                "color": "#2563eb",
            },
            {
                "id": "c2",
                "sourceId": "a",
                "targetId": "c",
                "label": "Dashed Both",
                "style": "dashed",
                "routing": "straight",
                "arrow": "both",
                "color": "#059669",
            },
            {
                "id": "c3",
                "sourceId": "c",
                "targetId": "b",
                "label": "",
                "style": "dotted",
                "routing": "orthogonal",
                "arrow": "none",
                "color": "#dc2626",
            },
        ],
    )
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    page_3d.evaluate("() => window.__harness3d.scene.fitToContent()")
    _wait_frames(page_3d)

    pt_before = page_3d.evaluate("() => window.__harness3d.scene.getConnectorScreenPoint('c1')")
    assert pt_before is not None and pt_before["visible"] is True

    # Dragging endpoint box 'b' updates connector 'c1' live and on commit
    bounds_b = _box_bounds(page_3d, "b")
    page_3d.mouse.move(bounds_b["centerX"], bounds_b["centerY"])
    page_3d.mouse.down()
    page_3d.mouse.move(bounds_b["centerX"] + 90, bounds_b["centerY"] - 80, steps=10)
    pt_mid = page_3d.evaluate("() => window.__harness3d.scene.getConnectorScreenPoint('c1')")
    assert math.hypot(pt_mid["x"] - pt_before["x"], pt_mid["y"] - pt_before["y"]) > 5
    page_3d.mouse.up()
    _wait_frames(page_3d)

    # Clicking connector selects it
    pt_after = page_3d.evaluate("() => window.__harness3d.scene.getConnectorScreenPoint('c1')")
    page_3d.mouse.click(pt_after["x"], pt_after["y"])
    _wait_frames(page_3d)
    assert page_3d.evaluate("() => window.__harness3d.getUiState().selectedConnectorId") == "c1"

    # Connect tool creates a new connector between two clicked boxes
    page_3d.evaluate("() => window.__harness3d.setTool('connect')")
    bounds_a = _box_bounds(page_3d, "a")
    bounds_c = _box_bounds(page_3d, "c")
    page_3d.mouse.click(bounds_a["centerX"], bounds_a["centerY"])
    _wait_frames(page_3d)
    page_3d.mouse.click(bounds_c["centerX"], bounds_c["centerY"])
    _wait_frames(page_3d)

    conns = page_3d.evaluate("() => window.__harness3d.getDoc().connectors")
    assert len(conns) == 4
    conn_events = [e for e in page_3d.evaluate("() => window.__harness3d.getEvents()") if e["type"] == "onCreateConnector"]
    assert len(conn_events) == 1
    assert conn_events[0]["payload"] == {"sourceId": "a", "targetId": "c"}


def test_f10_f11_f12_destroy_cleanup(page_3d: Page) -> None:
    _setup_doc(
        page_3d,
        [{"id": "d1", "text": "Cleanup", "x": 0, "y": 0, "z": 0}],
    )
    page_3d.evaluate("() => window.__harness3d.setUiState({ selectedBoxIds: ['d1'] })")
    _wait_frames(page_3d)

    page_3d.evaluate("() => window.__harness3d.destroy()")
    child_count = page_3d.evaluate("() => document.getElementById('scene-root').children.length")
    assert child_count == 0

    # Subsequent user input must produce zero errors
    page_3d.mouse.click(400, 300)
    page_3d.mouse.wheel(0, -120)
    page_3d.keyboard.press("Delete")
    _wait_frames(page_3d)


def test_regression_connect_resets_after_tool_switch_and_source_deletion(page_3d: Page) -> None:
    _setup_doc(
        page_3d,
        [
            {"id": "a", "text": "Box A", "x": -220, "y": 0, "z": 0},
            {"id": "b", "text": "Box B", "x": 0, "y": 0, "z": 0},
            {"id": "c", "text": "Box C", "x": 220, "y": 0, "z": 0},
        ],
    )
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    _wait_frames(page_3d)

    bounds_a = _box_bounds(page_3d, "a")
    bounds_b = _box_bounds(page_3d, "b")
    bounds_c = _box_bounds(page_3d, "c")

    # 1. Click 'a' in connect mode, switch to select, switch back to connect, click 'b'
    page_3d.evaluate("() => window.__harness3d.setTool('connect')")
    page_3d.mouse.click(bounds_a["centerX"], bounds_a["centerY"])
    _wait_frames(page_3d)
    assert page_3d.evaluate("() => window.__harness3d.getUiState().connectSourceId") == "a"

    page_3d.evaluate("() => window.__harness3d.setTool('select')")
    page_3d.evaluate("() => window.__harness3d.setTool('connect')")
    page_3d.mouse.click(bounds_b["centerX"], bounds_b["centerY"])
    _wait_frames(page_3d)

    assert len(page_3d.evaluate("() => window.__harness3d.getDoc().connectors")) == 0
    assert page_3d.evaluate("() => window.__harness3d.getUiState().connectSourceId") == "b"

    # 2. Click 'a' in connect mode -> select -> Delete 'a' -> connect -> click 'b' -> click 'c'
    page_3d.evaluate("() => window.__harness3d.setTool('connect')")
    page_3d.mouse.click(bounds_a["centerX"], bounds_a["centerY"])
    _wait_frames(page_3d)

    page_3d.evaluate("() => window.__harness3d.setTool('select')")
    page_3d.mouse.click(bounds_a["centerX"], bounds_a["centerY"])
    _wait_frames(page_3d)
    page_3d.keyboard.press("Delete")
    _wait_frames(page_3d)
    assert "a" not in page_3d.evaluate("() => window.__harness3d.getDoc().boxes")

    page_3d.evaluate("() => window.__harness3d.setTool('connect')")
    page_3d.mouse.click(bounds_b["centerX"], bounds_b["centerY"])
    _wait_frames(page_3d)
    assert len(page_3d.evaluate("() => window.__harness3d.getDoc().connectors")) == 0
    assert page_3d.evaluate("() => window.__harness3d.getUiState().connectSourceId") == "b"

    # Clicking 'c' now creates a valid b -> c connector
    page_3d.mouse.click(bounds_c["centerX"], bounds_c["centerY"])
    _wait_frames(page_3d)
    conns = page_3d.evaluate("() => Object.values(window.__harness3d.getDoc().connectors)")
    assert len(conns) == 1
    assert conns[0]["sourceId"] == "b" and conns[0]["targetId"] == "c"

    # 3. Deleting pending source box while staying in connect mode with stale connectSourceId
    page_3d.evaluate("() => window.__harness3d.setTool('connect')")
    page_3d.mouse.click(bounds_b["centerX"], bounds_b["centerY"])
    _wait_frames(page_3d)
    page_3d.evaluate(
        """async () => {
            const m = await import('/src/core/model.js');
            const nextDoc = m.deleteBox(window.__harness3d.getDoc(), 'b');
            window.__harness3d.setDoc(nextDoc);
        }"""
    )
    _wait_frames(page_3d)
    page_3d.mouse.click(bounds_c["centerX"], bounds_c["centerY"])
    _wait_frames(page_3d)
    assert len(page_3d.evaluate("() => window.__harness3d.getDoc().connectors")) == 0
    assert page_3d.evaluate("() => window.__harness3d.getUiState().connectSourceId") == "c"


def test_regression_grazing_ray_add_box_on_yz_plane_in_front_view(page_3d: Page) -> None:
    _setup_doc(page_3d, [], active_plane="yz", plane_offset=60)
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    page_3d.evaluate("() => window.__harness3d.setTool('add-box')")
    _wait_frames(page_3d)

    # Slight off-center click produces a shallow grazing ray against x = 60 in front view
    page_3d.mouse.click(644, 360)
    _wait_frames(page_3d)

    boxes = page_3d.evaluate("() => Object.values(window.__harness3d.getDoc().boxes)")
    assert len(boxes) == 1
    created = boxes[0]
    assert created["x"] == 60
    assert math.isfinite(created["y"]) and math.isfinite(created["z"])
    assert -500 <= created["y"] <= 500
    assert -500 <= created["z"] <= 500


def test_regression_editing_box_id_stays_closed_after_escape(page_3d: Page) -> None:
    _setup_doc(
        page_3d,
        [{"id": "t1", "text": "Original", "x": 0, "y": 0, "z": 0}],
    )
    page_3d.evaluate("() => window.__harness3d.scene.setCameraPreset('front')")
    _wait_frames(page_3d)

    ta = page_3d.locator('[data-testid="editor3d-text-overlay"]')

    # 1. Host sets editingBoxId -> Escape -> host updates selectedBoxIds
    page_3d.evaluate("() => window.__harness3d.setUiState({ editingBoxId: 't1' })")
    ta.wait_for(state="visible")
    ta.fill("Discarded")
    page_3d.keyboard.press("Escape")
    ta.wait_for(state="detached")

    assert page_3d.evaluate("() => window.__harness3d.getUiState().editingBoxId") is None
    assert page_3d.evaluate("() => window.__harness3d.getDoc().boxes.t1.text") == "Original"

    page_3d.evaluate("() => window.__harness3d.setUiState({ selectedBoxIds: ['t1'] })")
    _wait_frames(page_3d)
    assert ta.count() == 0

    # 2. Even if a host does NOT clear editingBoxId on onEditText(boxId, null), subsequent render() stays closed
    page_3d.evaluate(
        """() => {
            const scene = window.__harness3d.scene;
            window.__origOnEditText = scene.callbacks.onEditText;
            scene.callbacks.onEditText = () => {};
            scene.render(window.__harness3d.getDoc(), { editingBoxId: 't1', selectedBoxIds: ['t1'] });
        }"""
    )
    ta.wait_for(state="visible")
    page_3d.keyboard.press("Escape")
    ta.wait_for(state="detached")

    page_3d.evaluate(
        """() => {
            window.__harness3d.scene.render(
                window.__harness3d.getDoc(),
                { editingBoxId: 't1', selectedBoxIds: ['t1'] }
            );
        }"""
    )
    _wait_frames(page_3d)
    assert ta.count() == 0

    # Restoring callback & clearing editingBoxId allows reopening cleanly
    page_3d.evaluate(
        """() => {
            const scene = window.__harness3d.scene;
            scene.callbacks.onEditText = window.__origOnEditText;
            window.__harness3d.setUiState({ editingBoxId: null });
            window.__harness3d.setUiState({ editingBoxId: 't1' });
        }"""
    )
    ta.wait_for(state="visible")
    page_3d.keyboard.press("Escape")
    ta.wait_for(state="detached")
