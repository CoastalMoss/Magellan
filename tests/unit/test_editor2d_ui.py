"""Playwright unit & UI tests for Milestone M2 (2D Canvas Editor & App Shell)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, expect
import pytest


ALL_REQUIRED_TESTIDS = [
    "btn-mode-2d",
    "btn-mode-3d",
    "mode-indicator",
    "select-projection-plane",
    "tool-select",
    "tool-add-box",
    "tool-connect",
    "btn-delete",
    "btn-undo",
    "btn-redo",
    "btn-fit",
    "canvas-2d",
    "canvas-3d",
    "inspector-text",
    "inspector-x",
    "inspector-y",
    "inspector-z",
    "inspector-w",
    "inspector-h",
    "inspector-shape",
    "inspector-connector-label",
    "inspector-connector-style",
    "select-sample-map",
    "btn-load-sample",
    "btn-export-json",
    "input-import-json",
    "collision-modal",
    "collision-summary",
    "collision-list",
    "collision-dismiss",
]

ALL_SHAPES = [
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


@pytest.fixture
def app_page(browser: Browser, base_url: str):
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
    download = dl_info.value
    dl_path = download.path()
    assert dl_path is not None
    return json.loads(Path(dl_path).read_text(encoding="utf-8"))


def _import_json_file(page: Page, tmp_path: Path, content: str, name: str = "map.json") -> None:
    fpath = tmp_path / name
    fpath.write_text(content, encoding="utf-8")
    page.locator('[data-testid="input-import-json"]').set_input_files(str(fpath))
    _wait_frames(page, 3)


def _create_box_by_tool(page: Page, offset_x: float, offset_y: float) -> str:
    before = set(
        page.locator('[data-testid="canvas-2d"] [data-box-id]').evaluate_all(
            "(els) => els.map(e => e.getAttribute('data-box-id'))"
        )
    )
    page.locator('[data-testid="tool-add-box"]').click()
    cbox = page.locator('[data-testid="canvas-2d"]').bounding_box()
    assert cbox is not None
    page.mouse.click(cbox["x"] + offset_x, cbox["y"] + offset_y)
    _wait_frames(page, 2)
    after = set(
        page.locator('[data-testid="canvas-2d"] [data-box-id]').evaluate_all(
            "(els) => els.map(e => e.getAttribute('data-box-id'))"
        )
    )
    created = list(after - before)
    assert len(created) == 1
    return created[0]


def _get_connector_geom(page: Page, conn_id: str) -> dict[str, Any]:
    data = page.locator(f'[data-testid="canvas-2d"] [data-connector-id="{conn_id}"]').evaluate(
        """(el) => {
            const path = el.querySelector('path');
            if (!path) return null;
            const ctm = path.getScreenCTM();
            const toScreen = (pt) => ctm
                ? { x: pt.x * ctm.a + pt.y * ctm.c + ctm.e, y: pt.x * ctm.b + pt.y * ctm.d + ctm.f }
                : { x: pt.x, y: pt.y };
            const total = path.getTotalLength();
            const p1 = toScreen(path.getPointAtLength(0));
            const p2 = toScreen(path.getPointAtLength(total));
            return {
                x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
                d: path.getAttribute('d') || '',
                strokeDasharray: path.getAttribute('stroke-dasharray') || '',
                markerStart: path.getAttribute('marker-start') || '',
                markerEnd: path.getAttribute('marker-end') || '',
            };
        }"""
    )
    assert data is not None
    return data


def test_initial_load_and_all_testids_present(app_page) -> None:
    page, _ = app_page
    for tid in ALL_REQUIRED_TESTIDS:
        assert page.locator(f'[data-testid="{tid}"]').count() >= 1, f"Missing data-testid={tid}"

    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
    expect(page.locator('[data-testid="canvas-2d"]')).to_be_visible()
    expect(page.locator('[data-testid="canvas-3d"]')).to_be_hidden()
    expect(page.locator('[data-testid="collision-modal"]')).to_be_hidden()
    expect(page.locator('[data-testid="error-banner"]')).to_be_hidden()

    plane_vals = page.locator('[data-testid="select-projection-plane"] option').evaluate_all(
        "(opts) => opts.map(o => o.value)"
    )
    assert plane_vals == ["xy", "xz", "yz"]

    sample_vals = page.locator('[data-testid="select-sample-map"] option').evaluate_all(
        "(opts) => opts.map(o => o.value)"
    )
    assert len(sample_vals) == 9


def test_create_select_multiselect_delete_and_xss_safety(app_page) -> None:
    page, _ = app_page
    b1 = _create_box_by_tool(page, 320, 260)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 1

    # Double-click empty canvas creates second box
    cbox = page.locator('[data-testid="canvas-2d"]').bounding_box()
    assert cbox is not None
    page.locator('[data-testid="tool-select"]').click()
    page.mouse.dblclick(cbox["x"] + 620, cbox["y"] + 260)
    _wait_frames(page, 2)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 2

    doc = _export_doc(page)
    assert len(doc["boxes"]) == 2
    for box in doc["boxes"].values():
        assert box["z"] == 0

    # XSS safety via Inspector
    xss_payload = '<script>window.__xss=1</script><img src=x onerror="window.__xss=2"> "quotes" &'
    page.locator(f'[data-box-id="{b1}"]').click()
    txt = page.locator('[data-testid="inspector-text"]')
    txt.fill(xss_payload)
    txt.press("Tab")
    _wait_frames(page, 2)
    assert page.evaluate("() => window.__xss || 0") == 0
    expect(page.locator(f'[data-box-id="{b1}"]')).to_contain_text(xss_payload)

    # Multi-select with Shift+click and delete both via btn-delete
    b2 = [bid for bid in doc["boxes"] if bid != b1][0]
    page.locator(f'[data-box-id="{b2}"]').click(modifiers=["Shift"])
    _wait_frames(page, 1)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id].is-selected').count() == 2
    page.locator('[data-testid="btn-delete"]').click()
    _wait_frames(page, 2)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 0

    # Create one box and delete via Delete key when focus is not in an input
    b3 = _create_box_by_tool(page, 400, 300)
    page.locator(f'[data-box-id="{b3}"]').click()
    page.keyboard.press("Delete")
    _wait_frames(page, 2)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 0


def test_all_9_shapes_colors_and_inspector_clamping(app_page) -> None:
    page, _ = app_page
    box_id = _create_box_by_tool(page, 420, 300)
    box_loc = page.locator(f'[data-box-id="{box_id}"]')

    for shape in ALL_SHAPES:
        box_loc.click()
        page.locator('[data-testid="inspector-shape"]').select_option(shape)
        _wait_frames(page, 2)
        expect(box_loc).to_have_class(
            __import__("re").compile(rf".*\bis-shape-{shape}\b.*")
        )
        assert box_loc.locator("svg.box-node-svg").count() == 1

    # Update colors & font size
    page.locator('[data-testid="inspector-fill-color"]').fill("#fef08a")
    page.locator('[data-testid="inspector-fill-color"]').dispatch_event("change")
    page.locator('[data-testid="inspector-border-color"]').fill("#15803d")
    page.locator('[data-testid="inspector-border-color"]').dispatch_event("change")
    page.locator('[data-testid="inspector-text-color"]').fill("#b91c1c")
    page.locator('[data-testid="inspector-text-color"]').dispatch_event("change")
    fs = page.locator('[data-testid="inspector-font-size"]')
    fs.fill("18")
    fs.press("Tab")

    # Sub-minimum width & height clamping
    w_in = page.locator('[data-testid="inspector-w"]')
    w_in.fill("10")
    w_in.press("Tab")
    h_in = page.locator('[data-testid="inspector-h"]')
    h_in.fill("5")
    h_in.press("Tab")
    x_in = page.locator('[data-testid="inspector-x"]')
    x_in.fill("210")
    x_in.press("Tab")
    y_in = page.locator('[data-testid="inspector-y"]')
    y_in.fill("-95")
    y_in.press("Tab")
    _wait_frames(page, 2)

    doc = _export_doc(page)
    b = doc["boxes"][box_id]
    assert b["shape"] == "text"
    assert b["fillColor"].lower() == "#fef08a"
    assert b["borderColor"].lower() == "#15803d"
    assert b["textColor"].lower() == "#b91c1c"
    assert b["fontSize"] == 18
    assert b["width"] >= 40
    assert b["height"] >= 32
    assert b["x"] == 210
    assert b["y"] == -95


def test_drag_move_and_all_8_resize_handles_2d(app_page) -> None:
    page, _ = app_page
    box_id = _create_box_by_tool(page, 460, 320)
    box_loc = page.locator(f'[data-box-id="{box_id}"]')
    rect_before = box_loc.bounding_box()
    assert rect_before is not None

    # Drag box body
    sx = rect_before["x"] + rect_before["width"] / 2
    sy = rect_before["y"] + rect_before["height"] / 2
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx + 100, sy + 60, steps=8)
    page.mouse.up()
    _wait_frames(page, 2)

    rect_after = box_loc.bounding_box()
    assert rect_after is not None
    # With default 20px edge grid snapping enabled, box moves ~(+100, +60) and snaps top-left to 20px grid
    assert math.isclose(rect_after["x"] - rect_before["x"], 100.0, abs_tol=12.0)
    assert math.isclose(rect_after["y"] - rect_before["y"], 60.0, abs_tol=12.0)
    moved_box = _export_doc(page)["boxes"][box_id]
    assert math.isclose((moved_box["x"] - moved_box["width"] / 2) % 20, 0.0, abs_tol=1e-3) or math.isclose(
        (moved_box["x"] - moved_box["width"] / 2) % 20, 20.0, abs_tol=1e-3
    )

    # Verify all 8 resize handles exist and resize cleanly
    handles = ["nw", "n", "ne", "e", "se", "s", "sw", "w"]
    for h_dir in handles:
        expect(box_loc.locator(f'[data-resize-handle="{h_dir}"]')).to_be_visible()

    # Resize SE outward (+40, +30)
    se_box = box_loc.locator('[data-resize-handle="se"]').bounding_box()
    assert se_box is not None
    page.mouse.move(se_box["x"] + se_box["width"] / 2, se_box["y"] + se_box["height"] / 2)
    page.mouse.down()
    page.mouse.move(se_box["x"] + 40, se_box["y"] + 30, steps=6)
    page.mouse.up()
    _wait_frames(page, 2)
    doc = _export_doc(page)
    assert doc["boxes"][box_id]["width"] > 185
    assert doc["boxes"][box_id]["height"] > 90

    # Resize NW inward strongly -> clamps to >= 40x32
    nw_box = box_loc.locator('[data-resize-handle="nw"]').bounding_box()
    assert nw_box is not None
    page.mouse.move(nw_box["x"] + nw_box["width"] / 2, nw_box["y"] + nw_box["height"] / 2)
    page.mouse.down()
    page.mouse.move(nw_box["x"] + 300, nw_box["y"] + 300, steps=6)
    page.mouse.up()
    _wait_frames(page, 2)
    doc_clamped = _export_doc(page)
    assert doc_clamped["boxes"][box_id]["width"] >= 40
    assert doc_clamped["boxes"][box_id]["height"] >= 32


def test_inline_textarea_editing_commit_paths(app_page) -> None:
    page, _ = app_page
    box_id = _create_box_by_tool(page, 440, 320)
    box_loc = page.locator(f'[data-box-id="{box_id}"]')
    editor = page.locator('[data-testid="canvas-2d"] textarea.text-edit-overlay')

    # 1) Double-click + Enter commits
    box_loc.dblclick()
    expect(editor).to_be_visible()
    editor.fill("Architecture")
    editor.press("Enter")
    expect(editor).to_be_hidden()
    expect(box_loc).to_contain_text("Architecture")

    # 2) Enter key when single box selected opens editor + Shift+Enter newline + Ctrl+Enter commits
    box_loc.click()
    page.keyboard.press("Enter")
    expect(editor).to_be_visible()
    editor.fill("Line 1")
    editor.press("Shift+Enter")
    editor.type("Line 2")
    editor.press("Control+Enter")
    expect(editor).to_be_hidden()
    assert _export_doc(page)["boxes"][box_id]["text"] == "Line 1\nLine 2"

    # 3) Blur commit
    box_loc.dblclick()
    expect(editor).to_be_visible()
    editor.fill("Blur Commit")
    cbox = page.locator('[data-testid="canvas-2d"]').bounding_box()
    assert cbox is not None
    page.mouse.click(cbox["x"] + 40, cbox["y"] + 40)
    expect(editor).to_be_hidden()
    assert _export_doc(page)["boxes"][box_id]["text"] == "Blur Commit"

    # 4) Escape commits cleanly without DOM errors
    box_loc.dblclick()
    expect(editor).to_be_visible()
    editor.fill("Escape Commit")
    editor.press("Escape")
    expect(editor).to_be_hidden()
    assert _export_doc(page)["boxes"][box_id]["text"] == "Escape Commit"


def test_pan_wheel_zoom_and_fit_to_content(app_page, tmp_path: Path) -> None:
    page, _ = app_page
    box_id = _create_box_by_tool(page, 450, 320)
    box_loc = page.locator(f'[data-box-id="{box_id}"]')
    cbox = page.locator('[data-testid="canvas-2d"]').bounding_box()
    assert cbox is not None

    # 1) Pan via empty-canvas drag
    r0 = box_loc.bounding_box()
    assert r0 is not None
    page.mouse.move(cbox["x"] + 30, cbox["y"] + 30)
    page.mouse.down()
    page.mouse.move(cbox["x"] + 130, cbox["y"] + 110, steps=6)
    page.mouse.up()
    _wait_frames(page, 2)
    r1 = box_loc.bounding_box()
    assert r1 is not None
    assert math.isclose(r1["x"] - r0["x"], 100.0, abs_tol=2.0)

    # 2) Pan via Space + drag
    page.keyboard.down("Space")
    page.mouse.move(cbox["x"] + 60, cbox["y"] + 60)
    page.mouse.down()
    page.mouse.move(cbox["x"] + 110, cbox["y"] + 90, steps=6)
    page.mouse.up()
    page.keyboard.up("Space")
    _wait_frames(page, 2)
    r2 = box_loc.bounding_box()
    assert r2 is not None
    assert math.isclose(r2["x"] - r1["x"], 50.0, abs_tol=2.0)

    # 3) Pan via middle-mouse drag
    page.mouse.move(cbox["x"] + 60, cbox["y"] + 60)
    page.mouse.down(button="middle")
    page.mouse.move(cbox["x"] + 100, cbox["y"] + 100, steps=6)
    page.mouse.up(button="middle")
    _wait_frames(page, 2)
    r3 = box_loc.bounding_box()
    assert r3 is not None
    assert math.isclose(r3["x"] - r2["x"], 40.0, abs_tol=2.0)

    # 4) Wheel zoom-to-cursor scales screen bounding box without changing canonical width
    page.mouse.move(cbox["x"] + cbox["width"] / 2, cbox["y"] + cbox["height"] / 2)
    page.mouse.wheel(0, -300)
    _wait_frames(page, 2)
    r_zoom_in = box_loc.bounding_box()
    assert r_zoom_in is not None
    assert r_zoom_in["width"] > r3["width"]

    page.mouse.wheel(0, 600)
    _wait_frames(page, 2)
    r_zoom_out = box_loc.bounding_box()
    assert r_zoom_out is not None
    assert r_zoom_out["width"] < r_zoom_in["width"]
    assert _export_doc(page)["boxes"][box_id]["width"] == 160

    # 5) Fit to content with far-apart boxes
    far_doc = {
        "version": 1,
        "mode": "2d",
        "activePlane": "xy",
        "planeOffset": 0,
        "boxes": {
            "far1": {
                "id": "far1",
                "text": "SW",
                "x": -2200,
                "y": -1500,
                "z": 0,
                "width": 160,
                "height": 72,
                "depth": 16,
                "shape": "rounded",
                "fillColor": "#ffffff",
                "borderColor": "#1a1a1a",
                "textColor": "#1a1a1a",
                "fontSize": 14,
            },
            "far2": {
                "id": "far2",
                "text": "NE",
                "x": 2500,
                "y": 1800,
                "z": 0,
                "width": 160,
                "height": 72,
                "depth": 16,
                "shape": "rounded",
                "fillColor": "#ffffff",
                "borderColor": "#1a1a1a",
                "textColor": "#1a1a1a",
                "fontSize": 14,
            },
        },
        "connectors": {},
    }
    _import_json_file(page, tmp_path, json.dumps(far_doc), "far.json")
    page.locator('[data-testid="btn-fit"]').click()
    _wait_frames(page, 2)
    for bid in ("far1", "far2"):
        rb = page.locator(f'[data-box-id="{bid}"]').bounding_box()
        assert rb is not None
        cx = rb["x"] + rb["width"] / 2
        cy = rb["y"] + rb["height"] / 2
        assert cbox["x"] <= cx <= cbox["x"] + cbox["width"]
        assert cbox["y"] <= cy <= cbox["y"] + cbox["height"]


def test_connector_creation_live_reanchor_edit_and_cascade_delete(app_page) -> None:
    page, _ = app_page
    b1 = _create_box_by_tool(page, 260, 260)
    b2 = _create_box_by_tool(page, 620, 260)

    # Connect via click source -> target
    page.locator('[data-testid="tool-connect"]').click()
    page.locator(f'[data-box-id="{b1}"]').click()
    _wait_frames(page, 1)
    page.locator(f'[data-box-id="{b2}"]').click()
    _wait_frames(page, 2)

    conns = page.locator('[data-testid="canvas-2d"] [data-connector-id]')
    assert conns.count() == 1
    conn_id = conns.first.get_attribute("data-connector-id")
    assert conn_id is not None

    geom_before = _get_connector_geom(page, conn_id)
    assert all(math.isfinite(geom_before[k]) for k in ("x1", "y1", "x2", "y2"))

    # Live re-anchoring when dragging target box
    r_b2 = page.locator(f'[data-box-id="{b2}"]').bounding_box()
    assert r_b2 is not None
    page.locator('[data-testid="tool-select"]').click()
    page.mouse.move(r_b2["x"] + r_b2["width"] / 2, r_b2["y"] + r_b2["height"] / 2)
    page.mouse.down()
    page.mouse.move(r_b2["x"] + r_b2["width"] / 2 + 120, r_b2["y"] + r_b2["height"] / 2 + 90, steps=8)
    page.mouse.up()
    _wait_frames(page, 2)

    geom_moved = _get_connector_geom(page, conn_id)
    assert math.hypot(geom_moved["x2"] - geom_before["x2"], geom_moved["y2"] - geom_before["y2"]) > 60

    # Live re-anchoring when resizing source box
    page.locator(f'[data-box-id="{b1}"]').click()
    w_in = page.locator('[data-testid="inspector-w"]')
    w_in.fill("280")
    w_in.press("Tab")
    _wait_frames(page, 2)
    geom_resized = _get_connector_geom(page, conn_id)
    assert abs(geom_resized["x1"] - geom_moved["x1"]) > 20

    # Select connector & edit label + style + routing + arrow
    conns.first.click(force=True)
    _wait_frames(page, 1)
    lbl = page.locator('[data-testid="inspector-connector-label"]')
    lbl.fill("feeds into")
    lbl.press("Tab")
    page.locator('[data-testid="inspector-connector-style"]').select_option("dashed")
    page.locator('[data-testid="inspector-connector-routing"]').select_option("straight")
    page.locator('[data-testid="inspector-connector-arrow"]').select_option("both")
    _wait_frames(page, 2)

    geom_styled = _get_connector_geom(page, conn_id)
    assert geom_styled["strokeDasharray"] != ""
    assert geom_styled["markerStart"] != ""
    assert geom_styled["markerEnd"] != ""
    expect(page.locator('[data-testid="canvas-2d"]')).to_contain_text("feeds into")

    # Cascading delete when source box deleted
    page.locator(f'[data-box-id="{b1}"]').click()
    page.locator('[data-testid="btn-delete"]').click()
    _wait_frames(page, 2)
    assert page.locator('[data-testid="canvas-2d"] [data-connector-id]').count() == 0
    assert _export_doc(page)["connectors"] == {}

    # Drag-to-connect from source box to a newly created target box
    b3 = _create_box_by_tool(page, 300, 320)
    page.locator('[data-testid="tool-connect"]').click()
    rb2 = page.locator(f'[data-box-id="{b2}"]').bounding_box()
    rb3 = page.locator(f'[data-box-id="{b3}"]').bounding_box()
    assert rb2 is not None and rb3 is not None
    page.mouse.move(rb3["x"] + rb3["width"] / 2, rb3["y"] + rb3["height"] / 2)
    page.mouse.down()
    page.mouse.move(rb2["x"] + rb2["width"] / 2, rb2["y"] + rb2["height"] / 2, steps=8)
    page.mouse.up()
    _wait_frames(page, 2)
    assert page.locator('[data-testid="canvas-2d"] [data-connector-id]').count() == 1


def test_undo_redo_lifecycle_and_branch_truncation(app_page) -> None:
    page, _ = app_page
    b1 = _create_box_by_tool(page, 300, 260)
    b2 = _create_box_by_tool(page, 560, 260)

    page.locator(f'[data-box-id="{b1}"]').click()
    txt = page.locator('[data-testid="inspector-text"]')
    txt.fill("Alpha")
    txt.press("Tab")
    _wait_frames(page, 1)

    page.locator('[data-testid="tool-connect"]').click()
    page.locator(f'[data-box-id="{b1}"]').click()
    page.locator(f'[data-box-id="{b2}"]').click()
    _wait_frames(page, 2)
    assert page.locator('[data-testid="canvas-2d"] [data-connector-id]').count() == 1

    # Undo connector -> undo rename -> undo b2 -> undo b1
    for _ in range(4):
        page.locator('[data-testid="btn-undo"]').click()
        _wait_frames(page, 1)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 0
    assert page.locator('[data-testid="btn-undo"]').is_disabled()

    # Redo 2 steps -> b1 + b2 back
    page.locator('[data-testid="btn-redo"]').click()
    page.locator('[data-testid="btn-redo"]').click()
    _wait_frames(page, 1)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 2

    # Branch edit truncates redo tail
    _create_box_by_tool(page, 430, 420)
    assert page.locator('[data-testid="btn-redo"]').is_disabled()


def test_sample_map_picker_and_autosave_corrupt_recovery(app_page) -> None:
    page, _ = app_page
    page.locator('[data-testid="select-sample-map"]').select_option("themis-1-2d")
    page.locator('[data-testid="btn-load-sample"]').click()
    _wait_frames(page, 3)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 17
    assert page.locator('[data-testid="canvas-2d"] [data-connector-id]').count() == 20

    page.locator('[data-testid="select-sample-map"]').select_option("screenshot-2d")
    page.locator('[data-testid="btn-load-sample"]').click()
    _wait_frames(page, 3)
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 16
    assert page.locator('[data-testid="canvas-2d"] [data-connector-id]').count() == 20

    # Modify a box and reload -> autosaved state restored
    page.locator('[data-box-id="node_btcatex"]').click()
    txt = page.locator('[data-testid="inspector-text"]')
    txt.fill("BTCatex Modified")
    txt.press("Tab")
    _wait_frames(page, 2)

    page.reload(wait_until="load")
    page.wait_for_function("() => Boolean(window.__mappa3dApp)")
    _wait_frames(page, 2)
    expect(page.locator('[data-box-id="node_btcatex"]')).to_contain_text("BTCatex Modified")

    # Corrupt localStorage and reload -> recovers cleanly with 0 errors
    page.evaluate(
        """() => {
            window.localStorage.setItem('mappa3d_doc', '{broken-json');
        }"""
    )
    page.reload(wait_until="load")
    page.wait_for_function("() => Boolean(window.__mappa3dApp)")
    _wait_frames(page, 2)
    doc = _export_doc(page)
    assert doc["version"] == 2
    assert doc["mode"] == "2d"


def test_json_export_and_import_valid_malformed_and_repeat(app_page, tmp_path: Path) -> None:
    page, _ = app_page
    b1 = _create_box_by_tool(page, 320, 260)
    exported = _export_doc(page)
    assert exported["version"] == 2
    assert b1 in exported["boxes"]

    # Sub-minimum dimensions in structurally valid import are clamped cleanly
    submin_doc = {
        "version": 1,
        "mode": "2d",
        "activePlane": "xy",
        "planeOffset": 0,
        "boxes": {
            "small": {
                "id": "small",
                "text": "Clamped",
                "x": 0,
                "y": 0,
                "z": 0,
                "width": 15,
                "height": 10,
                "depth": 1,
                "shape": "rounded",
                "fillColor": "#ffffff",
                "borderColor": "#1a1a1a",
                "textColor": "#1a1a1a",
                "fontSize": 14,
            }
        },
        "connectors": {},
    }
    _import_json_file(page, tmp_path, json.dumps(submin_doc), "submin.json")
    expect(page.locator('[data-testid="error-banner"]')).to_be_hidden()
    clamped = _export_doc(page)
    assert clamped["boxes"]["small"]["width"] >= 40
    assert clamped["boxes"]["small"]["height"] >= 32
    assert clamped["boxes"]["small"]["depth"] >= 4

    # Malformed JSON -> error banner shown, previous state preserved
    _import_json_file(page, tmp_path, "{bad json", "bad.json")
    expect(page.locator('[data-testid="error-banner"]')).to_be_visible()
    assert set(_export_doc(page)["boxes"].keys()) == {"small"}

    # Invalid schema -> error banner shown, previous state preserved
    _import_json_file(page, tmp_path, json.dumps({"version": 99}), "bad_schema.json")
    expect(page.locator('[data-testid="error-banner"]')).to_be_visible()
    assert set(_export_doc(page)["boxes"].keys()) == {"small"}

    # Repeat import of valid file with same path still triggers change & clears banner
    valid_path = tmp_path / "repeat.json"
    valid_doc = dict(submin_doc)
    valid_doc["boxes"] = {
        "reloaded": {**submin_doc["boxes"]["small"], "id": "reloaded", "text": "Reloaded", "width": 160, "height": 72, "depth": 16}
    }
    valid_path.write_text(json.dumps(valid_doc), encoding="utf-8")
    page.locator('[data-testid="input-import-json"]').set_input_files(str(valid_path))
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="error-banner"]')).to_be_hidden()
    assert set(_export_doc(page)["boxes"].keys()) == {"reloaded"}


def test_mode_switch_hooks_2d_to_3d_and_collision_block(app_page) -> None:
    page, _ = app_page
    _create_box_by_tool(page, 300, 260)
    _create_box_by_tool(page, 560, 260)

    # 2D -> 3D coplanar conversion
    page.locator('[data-testid="btn-mode-3d"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    expect(page.locator('[data-testid="canvas-3d"]')).to_be_visible()
    expect(page.locator('[data-testid="canvas-2d"]')).to_be_hidden()
    doc_3d = _export_doc(page)
    assert doc_3d["mode"] == "3d"
    assert all(b["z"] == doc_3d["planeOffset"] for b in doc_3d["boxes"].values())

    # Load non-colliding 3D sample -> squash to 2D succeeds
    page.locator('[data-testid="select-sample-map"]').select_option("themis-2-3d-noncolliding")
    page.locator('[data-testid="btn-load-sample"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("2D")
    expect(page.locator('[data-testid="collision-modal"]')).to_be_hidden()

    # Load colliding 3D sample -> squash blocks & preserves 3D layout verbatim
    page.locator('[data-testid="select-sample-map"]').select_option("themis-2-3d-colliding")
    page.locator('[data-testid="btn-load-sample"]').click()
    _wait_frames(page, 2)
    before_3d = _export_doc(page)
    page.locator('[data-testid="btn-mode-2d"]').click()
    _wait_frames(page, 2)
    expect(page.locator('[data-testid="collision-modal"]')).to_be_visible()
    expect(page.locator('[data-testid="mode-indicator"]')).to_have_text("3D")
    expect(page.locator('[data-testid="collision-list"]')).to_contain_text("Sentence ID")
    expect(page.locator('[data-testid="collision-list"]')).to_contain_text("Check matching algorithm!")

    page.locator('[data-testid="collision-dismiss"]').click()
    expect(page.locator('[data-testid="collision-modal"]')).to_be_hidden()
    assert _export_doc(page) == before_3d

    # Projection plane change + undo back from 2D->3D
    page.locator('[data-testid="select-projection-plane"]').select_option("xz")
    _wait_frames(page, 2)
    assert _export_doc(page)["activePlane"] == "xz"


def test_inspector_cross_entity_selection_safety(app_page) -> None:
    page, _ = app_page
    box_a = _create_box_by_tool(page, 240, 220)
    box_b = _create_box_by_tool(page, 620, 220)
    box_c = _create_box_by_tool(page, 620, 460)

    # Set distinct initial box texts
    page.locator(f'[data-box-id="{box_a}"]').click()
    txt_in = page.locator('[data-testid="inspector-text"]')
    txt_in.fill("Original A")
    txt_in.press("Tab")
    page.locator(f'[data-box-id="{box_b}"]').click()
    txt_in.fill("Original B")
    txt_in.press("Tab")
    _wait_frames(page, 2)

    doc_init = _export_doc(page)
    orig_b_x = doc_init["boxes"][box_b]["x"]

    # Edit Box A's text without Tab/Enter, then click Box B directly on canvas
    page.locator(f'[data-box-id="{box_a}"]').click()
    txt_in.fill("Edited A Without Blur")
    page.locator(f'[data-box-id="{box_b}"]').click()
    _wait_frames(page, 2)

    expect(txt_in).to_have_value("Original B")
    doc_after_text = _export_doc(page)
    assert doc_after_text["boxes"][box_b]["text"] == "Original B"
    assert doc_after_text["boxes"][box_a]["text"] in ("Original A", "Edited A Without Blur")

    # Edit Box A's X without Tab/Enter, then click Box B directly on canvas
    page.locator(f'[data-box-id="{box_a}"]').click()
    x_in = page.locator('[data-testid="inspector-x"]')
    x_in.fill("-220")
    page.locator(f'[data-box-id="{box_b}"]').click()
    _wait_frames(page, 2)

    doc_after_x = _export_doc(page)
    assert doc_after_x["boxes"][box_b]["x"] == orig_b_x
    assert float(x_in.input_value()) == orig_b_x
    assert doc_after_x["boxes"][box_a]["x"] == -220

    # Set distinct width on box_a, then clear inspector-x and inspector-w to ""
    # and switch directly to box_b -> original x and width must stay intact
    w_in = page.locator('[data-testid="inspector-w"]')
    page.locator(f'[data-box-id="{box_a}"]').click()
    w_in.fill("220")
    w_in.press("Tab")
    _wait_frames(page, 2)
    orig_b_w = _export_doc(page)["boxes"][box_b]["width"]

    page.locator(f'[data-box-id="{box_a}"]').click()
    x_in.fill("")
    page.locator(f'[data-box-id="{box_b}"]').click()
    _wait_frames(page, 2)
    doc_empty_x = _export_doc(page)
    assert doc_empty_x["boxes"][box_a]["x"] == -220
    assert float(x_in.input_value()) == orig_b_x

    page.locator(f'[data-box-id="{box_a}"]').click()
    w_in.fill("")
    page.locator(f'[data-box-id="{box_b}"]').click()
    _wait_frames(page, 2)
    doc_empty_w = _export_doc(page)
    assert doc_empty_w["boxes"][box_a]["width"] == 220
    assert float(w_in.input_value()) == orig_b_w

    # Create two connectors: conn1 (A -> B) and conn2 (B -> C)
    page.locator('[data-testid="tool-connect"]').click()
    page.locator(f'[data-box-id="{box_a}"]').click()
    page.locator(f'[data-box-id="{box_b}"]').click()
    _wait_frames(page, 2)

    page.locator('[data-testid="tool-connect"]').click()
    page.locator(f'[data-box-id="{box_b}"]').click()
    page.locator(f'[data-box-id="{box_c}"]').click()
    _wait_frames(page, 2)

    doc_conns = _export_doc(page)
    conn_ids = list(doc_conns["connectors"].keys())
    assert len(conn_ids) == 2
    conn1 = next(cid for cid, c in doc_conns["connectors"].items() if c["sourceId"] == box_a)
    conn2 = next(cid for cid, c in doc_conns["connectors"].items() if c["sourceId"] == box_b)

    lbl_in = page.locator('[data-testid="inspector-connector-label"]')
    page.locator(f'[data-connector-id="{conn1}"]').click(force=True)
    lbl_in.fill("Label 1")
    lbl_in.press("Tab")
    page.locator(f'[data-connector-id="{conn2}"]').click(force=True)
    lbl_in.fill("Label 2")
    lbl_in.press("Tab")
    _wait_frames(page, 2)

    # Edit conn1 label without Tab/Enter, then click conn2 directly
    page.locator(f'[data-connector-id="{conn1}"]').click(force=True)
    lbl_in.fill("Edited Label 1")
    page.locator(f'[data-connector-id="{conn2}"]').click(force=True)
    _wait_frames(page, 2)

    expect(lbl_in).to_have_value("Label 2")
    doc_final = _export_doc(page)
    assert doc_final["connectors"][conn2]["label"] == "Label 2"
    assert doc_final["connectors"][conn1]["label"] in ("Label 1", "Edited Label 1")


def test_toolbar_focus_does_not_steal_enter_or_space_pan(app_page) -> None:
    page, _ = app_page
    editor = page.locator('[data-testid="canvas-2d"] textarea.text-edit-overlay')

    # Click tool-add-box (button gains focus), click canvas to create box, press Enter immediately
    box_id = _create_box_by_tool(page, 420, 300)
    box_loc = page.locator(f'[data-box-id="{box_id}"]')
    page.keyboard.press("Enter")
    expect(editor).to_be_visible()
    editor.fill("Created Then Entered")
    editor.press("Enter")
    expect(editor).to_be_hidden()
    expect(box_loc).to_contain_text("Created Then Entered")
    assert page.locator('[data-testid="canvas-2d"] [data-box-id]').count() == 1

    # Click btn-fit (button gains focus), click box on canvas, press Enter -> inline edit opens
    page.locator('[data-testid="btn-fit"]').click()
    box_loc.click()
    page.keyboard.press("Enter")
    expect(editor).to_be_visible()
    editor.fill("After Fit Enter")
    editor.press("Enter")
    expect(editor).to_be_hidden()
    expect(box_loc).to_contain_text("After Fit Enter")

    # Click btn-fit, click box on canvas, then Space+drag pans cleanly without re-triggering Fit
    page.locator('[data-testid="btn-fit"]').click()
    box_loc.click()
    _wait_frames(page, 2)
    r_before = box_loc.bounding_box()
    assert r_before is not None

    cbox = page.locator('[data-testid="canvas-2d"]').bounding_box()
    assert cbox is not None
    page.keyboard.down("Space")
    page.mouse.move(cbox["x"] + 80, cbox["y"] + 80)
    page.mouse.down()
    page.mouse.move(cbox["x"] + 150, cbox["y"] + 130, steps=6)
    page.mouse.up()
    page.keyboard.up("Space")
    _wait_frames(page, 2)

    r_after = box_loc.bounding_box()
    assert r_after is not None
    assert math.isclose(r_after["x"] - r_before["x"], 70.0, abs_tol=2.0)
    assert math.isclose(r_after["y"] - r_before["y"], 50.0, abs_tol=2.0)

    # Probe 3d regression: click btn-fit, then IMMEDIATELY (without clicking canvas)
    # hold Space and drag directly over the box -> viewport pans, box (x, y) stays intact
    doc_before_pan = _export_doc(page)
    orig_x = doc_before_pan["boxes"][box_id]["x"]
    orig_y = doc_before_pan["boxes"][box_id]["y"]

    page.locator('[data-testid="btn-fit"]').click()
    _wait_frames(page, 2)
    r_fit = box_loc.bounding_box()
    assert r_fit is not None
    bx = r_fit["x"] + r_fit["width"] / 2
    by = r_fit["y"] + r_fit["height"] / 2
    page.keyboard.down("Space")
    page.mouse.move(bx, by)
    page.mouse.down()
    page.mouse.move(bx + 80, by + 45, steps=6)
    page.mouse.up()
    page.keyboard.up("Space")
    _wait_frames(page, 2)

    r_fit_after = box_loc.bounding_box()
    assert r_fit_after is not None
    assert math.isclose(r_fit_after["x"] - r_fit["x"], 80.0, abs_tol=2.0)
    assert math.isclose(r_fit_after["y"] - r_fit["y"], 45.0, abs_tol=2.0)
    doc_after_fit_pan = _export_doc(page)
    assert doc_after_fit_pan["boxes"][box_id]["x"] == orig_x
    assert doc_after_fit_pan["boxes"][box_id]["y"] == orig_y

    # Click tool-select, then IMMEDIATELY hold Space and drag directly over the box
    page.locator('[data-testid="tool-select"]').click()
    _wait_frames(page, 1)
    r_sel = box_loc.bounding_box()
    assert r_sel is not None
    sx = r_sel["x"] + r_sel["width"] / 2
    sy = r_sel["y"] + r_sel["height"] / 2
    page.keyboard.down("Space")
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx - 60, sy + 35, steps=6)
    page.mouse.up()
    page.keyboard.up("Space")
    _wait_frames(page, 2)

    r_sel_after = box_loc.bounding_box()
    assert r_sel_after is not None
    assert math.isclose(r_sel_after["x"] - r_sel["x"], -60.0, abs_tol=2.0)
    assert math.isclose(r_sel_after["y"] - r_sel["y"], 35.0, abs_tol=2.0)
    doc_after_sel_pan = _export_doc(page)
    assert doc_after_sel_pan["boxes"][box_id]["x"] == orig_x
    assert doc_after_sel_pan["boxes"][box_id]["y"] == orig_y
