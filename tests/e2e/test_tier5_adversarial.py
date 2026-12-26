from __future__ import annotations

import math

import pytest
from playwright.sync_api import expect

from fixtures_data import make_box, make_connector, make_doc, pair_doc
from helpers import AppDriver, Selectors, assert_boxes_coplanar

pytestmark = pytest.mark.tier5


def _read_canvas_center_pixel(app: AppDriver) -> list[int]:
    return app.webgl_canvas().evaluate(
        """(c) => {
            const gl = c.getContext('webgl2') || c.getContext('webgl');
            const px = new Uint8Array(4);
            gl.readPixels(Math.floor(c.width / 2), Math.floor(c.height / 2), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
            return [px[0], px[1], px[2], px[3]];
        }"""
    )


def _find_color_bounds_css(app: AppDriver, mode: str = "red") -> dict[str, float]:
    """Scan WebGL canvas pixels (opaque-box) to find screen CSS bounding box of a strong red or blue shape."""
    return app.webgl_canvas().evaluate(
        """(c, colorMode) => {
            const gl = c.getContext('webgl2') || c.getContext('webgl');
            const rect = c.getBoundingClientRect();
            const w = c.width;
            const h = c.height;
            const buf = new Uint8Array(w * h * 4);
            gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, buf);
            let minX = w, maxX = -1, minY = h, maxY = -1;
            for (let py = 0; py < h; py++) {
                const ty = h - 1 - py;
                for (let px = 0; px < w; px++) {
                    const idx = (py * w + px) * 4;
                    const r = buf[idx], g = buf[idx + 1], b = buf[idx + 2];
                    const match = colorMode === 'blue'
                        ? (b >= 110 && (b - r) >= 60 && (b - g) >= 35)
                        : (r >= 160 && g <= 80 && b <= 80);
                    if (match) {
                        if (px < minX) minX = px;
                        if (px > maxX) maxX = px;
                        if (ty < minY) minY = ty;
                        if (ty > maxY) maxY = ty;
                    }
                }
            }
            if (maxX < minX) return null;
            const scaleX = rect.width / w;
            const scaleY = rect.height / h;
            return {
                left: rect.left + minX * scaleX,
                right: rect.left + maxX * scaleX,
                top: rect.top + minY * scaleY,
                bottom: rect.top + maxY * scaleY,
                width: (maxX - minX) * scaleX,
                height: (maxY - minY) * scaleY,
            };
        }""",
        mode,
    )


def _read_canvas_css_pixel(app: AppDriver, css_x: float, css_y: float) -> list[int]:
    return app.webgl_canvas().evaluate(
        """(c, [cx, cy]) => {
            const gl = c.getContext('webgl2') || c.getContext('webgl');
            const rect = c.getBoundingClientRect();
            const gx = Math.max(0, Math.min(c.width - 1, Math.round((cx - rect.left) * (c.width / rect.width))));
            const gy = Math.max(0, Math.min(c.height - 1, Math.round((rect.bottom - cy) * (c.height / rect.height))));
            const px = new Uint8Array(4);
            gl.readPixels(gx, gy, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
            return [px[0], px[1], px[2], px[3]];
        }""",
        [css_x, css_y],
    )


def test_t5_01_2d_plane_switch_before_3d_preserves_layout(app: AppDriver) -> None:
    """B1: Switching projection plane in 2D mode re-maps (u, v) cleanly and preserves R2 coplanar layout on 2D->3D."""
    doc_in = make_doc(
        [
            make_box("top", "Top Box", 0, 150, 0),
            make_box("bot", "Bottom Box", 0, -150, 0),
        ],
        [make_connector("c1", "top", "bot")],
        mode="2d",
        active_plane="xy",
        plane_offset=40.0,
    )
    app.import_doc(doc_in)

    app.select_plane("xz")
    top_rect = app.box_2d("top").bounding_box()
    bot_rect = app.box_2d("bot").bounding_box()
    assert top_rect is not None and bot_rect is not None
    assert abs(top_rect["y"] - bot_rect["y"]) > 100

    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert doc_3d["mode"] == "3d"
    assert doc_3d["activePlane"] == "xz"
    assert doc_3d["planeOffset"] == 40.0
    assert_boxes_coplanar(doc_3d, plane="xz", plane_offset=40.0)
    assert abs(doc_3d["boxes"]["top"]["z"] - doc_3d["boxes"]["bot"]["z"]) == 300
    assert set(doc_3d["connectors"].keys()) == {"c1"}


def test_t5_02_3d_depth_picking_connector_in_front_of_box(app: AppDriver) -> None:
    """B2: Foreground 3D connector passing in front of a background box is selectable by depth."""
    doc_in = make_doc(
        [
            make_box("box-back", "Background Box", 0, 0, -200, width=220, height=140),
            make_box("box-left", "Left", -260, 0, 200),
            make_box("box-right", "Right", 260, 0, 200),
        ],
        [make_connector("c-front", "box-left", "box-right", routing="straight")],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.click_camera_preset("front")
    app.select_tool(Selectors.TOOL_SELECT)

    cbox = app.webgl_canvas().bounding_box()
    assert cbox is not None
    cx = cbox["x"] + cbox["width"] / 2.0
    cy = cbox["y"] + cbox["height"] / 2.0

    # Click at canvas center and +25px X offset along foreground connector
    app.page.mouse.click(cx, cy)
    app.wait_frames(2)
    expect(app.by_testid(Selectors.INSPECTOR_CONN_LABEL)).to_be_enabled()

    app.page.mouse.click(cx + 25.0, cy)
    app.wait_frames(2)
    expect(app.by_testid(Selectors.INSPECTOR_CONN_LABEL)).to_be_enabled()

    app.set_connector_inspector(label="ForegroundLink")
    doc_out = app.export_doc()
    assert doc_out["connectors"]["c-front"]["label"] == "ForegroundLink"


def test_t5_03_3d_keyboard_guards_ctrl_backspace_and_button_enter(app: AppDriver) -> None:
    """B3: Enter on focused toolbar button does not open 3D overlay; Ctrl+Backspace/Delete do not delete."""
    doc_in = make_doc([make_box("b1", "Guard Box", 0, 0, 0)], [], mode="3d")
    app.import_doc(doc_in)
    app.page.locator('[data-box-id="b1"]').first.click()
    app.wait_frames(2)

    app.by_testid(Selectors.BTN_FIT).focus()
    app.page.keyboard.press("Enter")
    app.wait_frames(2)
    assert app.page.locator('[data-testid="editor3d-text-overlay"]').count() == 0

    app.by_testid(Selectors.CANVAS_3D).focus()
    app.page.keyboard.press("Control+Backspace")
    app.page.keyboard.press("Control+Delete")
    app.wait_frames(2)
    assert "b1" in app.export_doc()["boxes"]

    app.page.keyboard.press("Backspace")
    app.wait_frames(2)
    assert "b1" not in app.export_doc()["boxes"]

    app.page.keyboard.press("Control+z")
    app.wait_frames(2)
    assert "b1" in app.export_doc()["boxes"]

    app.page.keyboard.press("Control+Shift+Z")
    app.wait_frames(2)
    assert "b1" not in app.export_doc()["boxes"]


def test_t5_04_3d_huge_box_dimensions_render_without_blank_texture(app: AppDriver) -> None:
    """B5 & B4: Huge 50000x50000 box renders valid texture; 3D pentagon renders right-pointing banner silhouette."""
    huge_doc = make_doc(
        [
            make_box(
                "huge",
                "Huge",
                0,
                0,
                0,
                width=50000,
                height=50000,
                depth=16,
                fill_color="#ff0000",
                border_color="#000000",
            )
        ],
        [],
        mode="3d",
    )
    app.import_doc(huge_doc)
    app.assert_webgl_active()
    app.click_camera_preset("front")
    px = _read_canvas_center_pixel(app)
    assert px[0] >= 180 and px[1] <= 60 and px[2] <= 60, f"Expected red face for huge box, got {px}"

    # B4: Pentagon banner silhouette parity in 3D (right-pointing tip, flat left edge)
    pent_doc = make_doc(
        [
            make_box(
                "pent",
                "",
                0,
                0,
                0,
                width=200,
                height=120,
                depth=16,
                shape="pentagon",
                fill_color="#ff0000",
                border_color="#ff0000",
            )
        ],
        [],
        mode="3d",
    )
    app.import_doc(pent_doc)
    app.click_camera_preset("front")
    bounds = _find_color_bounds_css(app, mode="red")
    assert bounds is not None and bounds["width"] > 40 and bounds["height"] > 20

    mid_y = (bounds["top"] + bounds["bottom"]) / 2.0
    tl = _read_canvas_css_pixel(app, bounds["left"] + 6, bounds["top"] + 6)
    bl = _read_canvas_css_pixel(app, bounds["left"] + 6, bounds["bottom"] - 6)
    tip = _read_canvas_css_pixel(app, bounds["right"] - 6, mid_y)
    tr = _read_canvas_css_pixel(app, bounds["right"] - 6, bounds["top"] + 6)
    br = _read_canvas_css_pixel(app, bounds["right"] - 6, bounds["bottom"] - 6)

    assert tl[0] >= 180 and tl[1] <= 80, f"Top-left should be inside banner, got {tl}"
    assert bl[0] >= 180 and bl[1] <= 80, f"Bottom-left should be inside banner, got {bl}"
    assert tip[0] >= 180 and tip[1] <= 80, f"Right-middle tip should be inside banner, got {tip}"
    assert tr[0] >= 220 and tr[1] >= 220 and tr[2] >= 220, f"Top-right corner should be background outside banner, got {tr}"
    assert br[0] >= 220 and br[1] >= 220 and br[2] >= 220, f"Bottom-right corner should be background outside banner, got {br}"


def test_t5_05_text_shape_color_parity_and_inspector_styling_controls(app: AppDriver) -> None:
    """B6: shape='text' respects non-transparent fill/border in 2D and 3D; Inspector styling & clamping."""
    bid = app.create_box_2d(420, 300)
    app.select_box_2d(bid)

    app.by_testid(Selectors.INSPECTOR_SHAPE).select_option("text")
    app._commit_input("inspector-font-size", "4")
    app.wait_frames(1)
    assert app.export_doc()["boxes"][bid]["fontSize"] == 8

    app._commit_input("inspector-font-size", "120")
    app.wait_frames(1)
    assert app.export_doc()["boxes"][bid]["fontSize"] == 72

    fill_in = app.by_testid("inspector-fill-color")
    fill_in.fill("#ff0000")
    fill_in.dispatch_event("change")
    border_in = app.by_testid("inspector-border-color")
    border_in.fill("#0000ff")
    border_in.dispatch_event("change")
    text_in = app.by_testid("inspector-text-color")
    text_in.fill("#00aa00")
    text_in.dispatch_event("change")
    app.wait_frames(2)

    app.switch_to_3d()
    app.click_camera_preset("front")
    # Click empty corner to deselect so the Z-depth handle cone does not occlude box center
    cbox = app.webgl_canvas().bounding_box()
    assert cbox is not None
    app.page.mouse.click(cbox["x"] + 20.0, cbox["y"] + 20.0)
    app.wait_frames(2)
    px = _read_canvas_center_pixel(app)
    assert px[0] >= 160 and px[2] <= 80, f"Expected red-tinted center pixel for text box in 3D, got {px}"

    app.select_box_3d(bid, doc=app.export_doc())
    app.by_testid("inspector-fill-transparent").click()
    app.by_testid("inspector-border-transparent").click()
    app.wait_frames(2)

    exported = app.export_doc()
    assert exported["boxes"][bid]["fillColor"] == "transparent"
    assert exported["boxes"][bid]["borderColor"] == "transparent"
    assert exported["boxes"][bid]["textColor"].lower() == "#00aa00"


def test_t5_06_3d_drag_to_connect_and_self_loop_connector(app: AppDriver) -> None:
    """B7 part 1 & 3D self-loop: Drag-to-connect and click-click self-loop in 3D tool-connect."""
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=0, mode="3d")
    app.import_doc(doc_in)
    app.click_camera_preset("front")

    app.select_tool(Selectors.TOOL_CONNECT)
    ra = app.page.locator('[data-box-id="box-a"]').first.bounding_box()
    rb = app.page.locator('[data-box-id="box-b"]').first.bounding_box()
    assert ra is not None and rb is not None
    app.page.mouse.move(ra["x"] + ra["width"] / 2.0, ra["y"] + ra["height"] / 2.0)
    app.page.mouse.down()
    app.page.mouse.move(rb["x"] + rb["width"] / 2.0, rb["y"] + rb["height"] / 2.0, steps=10)
    app.page.mouse.up()
    app.wait_frames(2)
    assert len(app.export_doc()["connectors"]) == 1

    # Self-loop in 3D via click-click on box-a
    app.select_tool(Selectors.TOOL_CONNECT)
    app.page.locator('[data-box-id="box-a"]').first.click()
    app.wait_frames(1)
    app.page.locator('[data-box-id="box-a"]').first.click()
    app.wait_frames(2)

    doc_3d = app.export_doc()
    assert len(doc_3d["connectors"]) == 2
    assert any(c["sourceId"] == "box-a" and c["targetId"] == "box-a" for c in doc_3d["connectors"].values())

    app.switch_to_2d(expect_blocked=False)
    doc_2d = app.export_doc()
    assert len(doc_2d["connectors"]) == 2
    for cid in doc_2d["connectors"]:
        ep = app.get_connector_endpoints_2d(cid)
        assert ep is not None and all(math.isfinite(ep[k]) for k in ("x1", "y1", "x2", "y2"))


def test_t5_07_inline_text_edit_2d_wheel_mode_switch_and_3d_overlay(app: AppDriver) -> None:
    """B8 part 1 & 3D TextEditOverlay3D: Wheel over 2D overlay does not zoom canvas; mode switch commits; 3D multiline/escape/click-away."""
    long_text = "\n".join(f"Line {i}" for i in range(1, 9))
    doc_in = make_doc([make_box("b1", long_text, 0, 0, 0, width=180, height=84)], [], mode="2d")
    app.import_doc(doc_in)

    box_loc = app.box_2d("b1")
    rect_before = box_loc.bounding_box()
    assert rect_before is not None

    box_loc.dblclick()
    ta_2d = app.by_testid(Selectors.CANVAS_2D).locator("textarea.text-edit-overlay")
    expect(ta_2d).to_be_visible()
    ta_rect = ta_2d.bounding_box()
    assert ta_rect is not None

    app.page.mouse.move(ta_rect["x"] + ta_rect["width"] / 2.0, ta_rect["y"] + ta_rect["height"] / 2.0)
    app.page.mouse.wheel(0, -300)
    app.wait_frames(2)

    rect_after_wheel = box_loc.bounding_box()
    assert rect_after_wheel is not None
    assert abs(rect_after_wheel["width"] - rect_before["width"]) < 1.0

    ta_2d.fill("EditedBeforeSwitch")
    app.by_testid(Selectors.BTN_MODE_3D).click()
    app.page.wait_for_function(
        """(sel) => {
            const el = document.querySelector(sel);
            return el && el.innerText.toLowerCase().includes('3d');
        }""",
        arg=f'[data-testid="{Selectors.MODE_INDICATOR}"]',
    )
    app.wait_frames(3)
    assert app.mode() == "3d"
    assert app.export_doc()["boxes"]["b1"]["text"] == "EditedBeforeSwitch"

    # 3D inline overlay: Enter -> Shift+Enter -> Escape cancels -> Enter -> click-away commits
    app.page.locator('[data-box-id="b1"]').first.click()
    app.wait_frames(1)
    app.by_testid(Selectors.CANVAS_3D).focus()
    app.page.keyboard.press("Enter")
    ta_3d = app.by_testid("editor3d-text-overlay")
    expect(ta_3d).to_be_visible()
    ta_3d.fill("Line1")
    app.page.keyboard.press("Shift+Enter")
    app.page.keyboard.type("Line2")
    app.page.keyboard.press("Escape")
    expect(ta_3d).to_have_count(0)
    assert app.export_doc()["boxes"]["b1"]["text"] == "EditedBeforeSwitch"

    app.by_testid(Selectors.CANVAS_3D).focus()
    app.page.keyboard.press("Enter")
    expect(ta_3d).to_be_visible()
    ta_3d.fill("3D\nCommitted")
    cbox = app.webgl_canvas().bounding_box()
    assert cbox is not None
    app.page.mouse.click(cbox["x"] + 20.0, cbox["y"] + 20.0)
    expect(ta_3d).to_have_count(0)
    assert app.export_doc()["boxes"]["b1"]["text"] == "3D\nCommitted"


def test_t5_08_2d_multiselect_drag_escape_cancel_resize_and_connectors(app: AppDriver) -> None:
    """B8 part 2 & 2D interactions: multi-box drag, Shift-deselect, Escape-drag cancel, corner resize, connector shortcuts, dblclick & middle-pan."""
    doc_in = make_doc(
        [
            make_box("box-a", "A", -200, 0, 0),
            make_box("box-b", "B", 200, 0, 0),
        ],
        [make_connector("c1", "box-a", "box-b", routing="orthogonal", arrow="end")],
        mode="2d",
    )
    app.import_doc(doc_in)

    # Escape cancels active 2D drag and restores original coordinates without pushing history
    rb_init = app.box_2d("box-b").bounding_box()
    assert rb_init is not None
    app.page.mouse.move(rb_init["x"] + rb_init["width"] / 2.0, rb_init["y"] + rb_init["height"] / 2.0)
    app.page.mouse.down()
    app.page.mouse.move(rb_init["x"] + rb_init["width"] / 2.0 + 90.0, rb_init["y"] + rb_init["height"] / 2.0 + 50.0, steps=6)
    app.page.keyboard.press("Escape")
    app.page.mouse.up()
    app.wait_frames(2)
    doc_after_esc = app.export_doc()
    assert doc_after_esc["boxes"]["box-b"]["x"] == 200 and doc_after_esc["boxes"]["box-b"]["y"] == 0
    expect(app.by_testid(Selectors.BTN_UNDO)).to_be_disabled()

    # Multi-select + multi-box drag
    app.box_2d("box-a").click()
    app.box_2d("box-b").click(modifiers=["Shift"])
    app.wait_frames(1)
    rb = app.box_2d("box-b").bounding_box()
    assert rb is not None
    app.page.mouse.move(rb["x"] + rb["width"] / 2.0, rb["y"] + rb["height"] / 2.0)
    app.page.mouse.down()
    app.page.mouse.move(rb["x"] + rb["width"] / 2.0 + 100.0, rb["y"] + rb["height"] / 2.0 + 60.0, steps=8)
    app.page.mouse.up()
    app.wait_frames(2)

    moved = app.export_doc()
    dx_a = moved["boxes"]["box-a"]["x"] - (-200)
    dx_b = moved["boxes"]["box-b"]["x"] - 200
    dy_a = moved["boxes"]["box-a"]["y"] - 0
    dy_b = moved["boxes"]["box-b"]["y"] - 0
    assert abs(dx_a) > 20 and math.isclose(dx_a, dx_b, abs_tol=1.5)
    assert abs(dy_a) > 10 and math.isclose(dy_a, dy_b, abs_tol=1.5)

    # Shift+click box-a to deselect; resize box-b via SE and NW handles
    app.box_2d("box-a").click(modifiers=["Shift"])
    app.wait_frames(1)
    se = app.box_2d("box-b").locator('[data-resize-handle="se"]').bounding_box()
    assert se is not None
    app.page.mouse.move(se["x"] + se["width"] / 2.0, se["y"] + se["height"] / 2.0)
    app.page.mouse.down()
    app.page.mouse.move(se["x"] + 50.0, se["y"] + 40.0, steps=6)
    app.page.mouse.up()
    app.wait_frames(2)
    resized = app.export_doc()
    assert resized["boxes"]["box-b"]["width"] > 180 and resized["boxes"]["box-b"]["height"] > 85

    nw = app.box_2d("box-b").locator('[data-resize-handle="nw"]').bounding_box()
    assert nw is not None
    app.page.mouse.move(nw["x"] + nw["width"] / 2.0, nw["y"] + nw["height"] / 2.0)
    app.page.mouse.down()
    app.page.mouse.move(nw["x"] + 400.0, nw["y"] + 400.0, steps=6)
    app.page.mouse.up()
    app.wait_frames(2)
    clamped = app.export_doc()
    assert clamped["boxes"]["box-b"]["width"] >= 40 and clamped["boxes"]["box-b"]["height"] >= 32

    # Connector inspector styling + Delete key + Ctrl+Z restore
    app.select_connector_2d("c1")
    app.by_testid("inspector-connector-routing").select_option("straight")
    app.by_testid("inspector-connector-arrow").select_option("both")
    conn_color = app.by_testid("inspector-connector-color")
    conn_color.fill("#dc2626")
    conn_color.dispatch_event("change")
    app.wait_frames(2)
    ep = app.get_connector_endpoints_2d("c1")
    assert ep is not None and ep["markerStart"] != "" and ep["markerEnd"] != ""

    app.by_testid(Selectors.CANVAS_2D).focus()
    app.page.keyboard.press("Delete")
    app.wait_frames(2)
    assert app.export_doc()["connectors"] == {}
    app.page.keyboard.press("Control+z")
    app.wait_frames(2)
    assert "c1" in app.export_doc()["connectors"]

    # Double-click empty canvas creates new box; middle-mouse drag pans without moving JSON coords
    cbox = app.by_testid(Selectors.CANVAS_2D).bounding_box()
    assert cbox is not None
    before_count = len(app.export_doc()["boxes"])
    app.page.mouse.dblclick(cbox["x"] + 40.0, cbox["y"] + 40.0)
    app.wait_frames(2)
    doc_before_pan = app.export_doc()
    assert len(doc_before_pan["boxes"]) == before_count + 1

    b_rect_0 = app.box_2d("box-a").bounding_box()
    assert b_rect_0 is not None
    app.page.mouse.move(cbox["x"] + 50.0, cbox["y"] + 50.0)
    app.page.mouse.down(button="middle")
    app.page.mouse.move(cbox["x"] + 130.0, cbox["y"] + 110.0, steps=6)
    app.page.mouse.up(button="middle")
    app.wait_frames(2)
    b_rect_1 = app.box_2d("box-a").bounding_box()
    assert b_rect_1 is not None and abs(b_rect_1["x"] - b_rect_0["x"]) > 40
    assert app.export_doc() == doc_before_pan


def test_t5_09_3d_z_depth_shift_drag_and_top_xz_resize(app: AppDriver) -> None:
    """B7 part 2 & 3D Z-depth Shift+drag: Shift+drag in Front & Iso views; corner resize in Top XZ view."""
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=0, mode="3d")
    app.import_doc(doc_in)

    # 1) Shift+drag box-a in Front XY view
    app.click_camera_preset("front")
    ra = app.page.locator('[data-box-id="box-a"]').first.bounding_box()
    assert ra is not None
    app.page.keyboard.down("Shift")
    try:
        app.page.mouse.move(ra["x"] + ra["width"] / 2.0, ra["y"] + ra["height"] / 2.0)
        app.page.mouse.down()
        app.page.mouse.move(ra["x"] + ra["width"] / 2.0, ra["y"] + ra["height"] / 2.0 - 90.0, steps=10)
        app.page.mouse.up()
    finally:
        app.page.keyboard.up("Shift")
    app.wait_frames(2)
    d1 = app.export_doc()
    assert abs(d1["boxes"]["box-a"]["z"]) > 20
    assert d1["boxes"]["box-a"]["x"] == -200 and d1["boxes"]["box-a"]["y"] == 0

    # 2) Shift+drag box-b in Iso 3D view
    app.click_camera_preset("iso")
    rb = app.page.locator('[data-box-id="box-b"]').first.bounding_box()
    assert rb is not None
    app.page.keyboard.down("Shift")
    try:
        app.page.mouse.move(rb["x"] + rb["width"] / 2.0, rb["y"] + rb["height"] / 2.0)
        app.page.mouse.down()
        app.page.mouse.move(rb["x"] + rb["width"] / 2.0 + 70.0, rb["y"] + rb["height"] / 2.0 - 40.0, steps=10)
        app.page.mouse.up()
    finally:
        app.page.keyboard.up("Shift")
    app.wait_frames(2)
    d2 = app.export_doc()
    assert abs(d2["boxes"]["box-b"]["z"]) > 10
    assert d2["boxes"]["box-b"]["x"] == 200 and d2["boxes"]["box-b"]["y"] == 0

    # 3) B7 part 2: Corner resize handle in Top XZ view (btn-camera-top)
    single_doc = make_doc(
        [
            make_box(
                "topbox",
                "Top Resize",
                0,
                0,
                0,
                width=160,
                height=72,
                depth=60,
                fill_color="#2563eb",
                border_color="#1e40af",
            )
        ],
        [],
        mode="3d",
    )
    app.import_doc(single_doc)
    app.click_camera_preset("top")
    box_bounds = _find_color_bounds_css(app, mode="blue")
    assert box_bounds is not None and box_bounds["width"] > 30

    app.page.locator('[data-box-id="topbox"]').first.click()
    app.wait_frames(2)

    corner_x = box_bounds["right"]
    corner_y = box_bounds["top"]
    app.page.mouse.move(corner_x, corner_y)
    app.page.mouse.down()
    app.page.mouse.move(corner_x + 70.0, corner_y - 40.0, steps=10)
    app.page.mouse.up()
    app.wait_frames(2)

    resized = app.export_doc()["boxes"]["topbox"]
    assert resized["width"] > 175, f"Expected Top XZ resize to increase width, got {resized}"
    assert resized["depth"] > 70, f"Expected Top XZ resize to increase depth, got {resized}"
    assert resized["x"] == 0 and resized["y"] == 0 and resized["z"] == 0


def test_t5_10a_collision_modal_escape_backdrop_and_quota_resilience(app: AppDriver) -> None:
    """CollisionModal Escape/backdrop dismiss + localStorage QuotaExceededError resilience (strict zero console errors)."""
    colliding = pair_doc(ax=0, ay=0, az=0, bx=40, by=10, bz=160, mode="3d")
    app.import_doc(colliding)

    app.switch_to_2d(expect_blocked=True)
    app.page.keyboard.press("Escape")
    expect(app.by_testid(Selectors.COLLISION_MODAL)).to_be_hidden()
    assert app.mode() == "3d"

    app.switch_to_2d(expect_blocked=True)
    app.by_testid(Selectors.COLLISION_MODAL).click(position={"x": 10, "y": 10})
    expect(app.by_testid(Selectors.COLLISION_MODAL)).to_be_hidden()
    assert app.export_doc() == colliding

    # Simulate localStorage QuotaExceededError on subsequent writes
    app.page.evaluate(
        """() => {
            Storage.prototype.setItem = function() {
                throw new DOMException('Quota exceeded', 'QuotaExceededError');
            };
        }"""
    )
    app.select_box_3d("box-b", doc=colliding)
    app.set_inspector(x=320)
    assert app.export_doc()["boxes"]["box-b"]["x"] == 320


@pytest.mark.allow_console_errors
def test_t5_10b_invalid_json_import_error_banner_dismiss(app: AppDriver) -> None:
    """Invalid JSON import surfaces dismissible error banner cleanly without pageerror."""
    app.import_raw_text("{not valid json")
    banner = app.by_testid("error-banner")
    expect(banner).to_be_visible()
    app.by_testid("error-banner-dismiss").click()
    expect(banner).to_be_hidden()


def test_t5_11_remaining_builtin_samples_picker_and_escape_connect_cancel(app: AppDriver) -> None:
    """Load remaining 4 built-in 3D samples via picker and test Escape cancelling tool-connect."""
    for sample_id in ("screenshot-3d-noncolliding", "themis-2-3d-noncolliding"):
        app.load_sample(sample_id)
        assert app.mode() == "3d"
        app.switch_to_2d(expect_blocked=False)
        assert app.mode() == "2d"

    for sample_id in ("screenshot-3d-colliding", "themis-1-3d-colliding"):
        app.load_sample(sample_id)
        assert app.mode() == "3d"
        app.switch_to_2d(expect_blocked=True)
        app.dismiss_collision_modal()

    app.load_sample("themis-2-3d-noncolliding")
    doc_3d = app.export_doc()
    conn_count_before = len(doc_3d["connectors"])
    ids = list(doc_3d["boxes"].keys())
    assert len(ids) >= 2

    app.select_tool(Selectors.TOOL_CONNECT)
    app.page.locator(f'[data-box-id="{ids[0]}"]').first.click()
    app.wait_frames(1)
    app.page.keyboard.press("Escape")
    app.wait_frames(1)

    expect(app.by_testid(Selectors.TOOL_SELECT)).to_have_class(__import__("re").compile(r".*\bis-active\b.*"))
    app.page.locator(f'[data-box-id="{ids[1]}"]').first.click()
    app.wait_frames(2)
    assert len(app.export_doc()["connectors"]) == conn_count_before


def test_t5_12_3d_grazing_angle_plane_drag_in_top_xz_and_front_xz(app: AppDriver) -> None:
    """B11: Grazing-angle 3D plane-drag moves smoothly along visible in-plane axes without freezing or diverging."""
    # 1) Active plane 'xy' viewed edge-on from Top XZ preset (btn-camera-top)
    doc_xy = make_doc(
        [
            make_box("b1", "Box 1", -200, 0, 0),
            make_box("b2", "Box 2", 200, 0, 200),
        ],
        [],
        mode="3d",
        active_plane="xy",
    )
    app.import_doc(doc_xy)
    app.click_camera_preset("top")
    app.select_tool(Selectors.TOOL_SELECT)

    r1 = app.page.locator('[data-box-id="b1"]').first.bounding_box()
    assert r1 is not None
    sx1 = r1["x"] + r1["width"] / 2.0
    sy1 = r1["y"] + r1["height"] / 2.0
    app.page.mouse.move(sx1, sy1)
    app.page.mouse.down()
    app.page.mouse.move(sx1 + 60.0, sy1 + 40.0, steps=10)
    app.page.mouse.up()
    app.wait_frames(2)

    out_xy = app.export_doc()
    b1_xy = out_xy["boxes"]["b1"]
    assert b1_xy["x"] > -190, f"Expected b1 to move right (+X) in Top XZ, got {b1_xy}"
    assert abs(b1_xy["y"]) < 50, f"Expected no divergent Y jump in Top XZ, got {b1_xy}"
    assert b1_xy["z"] == 0, f"Expected normal axis z=0 preserved on xy plane, got {b1_xy}"

    # 2) Active plane 'xz' viewed edge-on from Front XY preset (btn-camera-front)
    doc_xz = make_doc(
        [
            make_box("b1", "Box 1", -200, 0, 0),
            make_box("b2", "Box 2", 200, 0, 200),
        ],
        [],
        mode="3d",
        active_plane="xz",
    )
    app.import_doc(doc_xz)
    app.click_camera_preset("front")
    app.select_tool(Selectors.TOOL_SELECT)

    r2 = app.page.locator('[data-box-id="b1"]').first.bounding_box()
    assert r2 is not None
    sx2 = r2["x"] + r2["width"] / 2.0
    sy2 = r2["y"] + r2["height"] / 2.0
    app.page.mouse.move(sx2, sy2)
    app.page.mouse.down()
    app.page.mouse.move(sx2 + 60.0, sy2, steps=10)
    app.page.mouse.up()
    app.wait_frames(2)

    out_xz = app.export_doc()
    b1_xz = out_xz["boxes"]["b1"]
    assert b1_xz["x"] > -190, f"Expected b1 to move right (+X) in Front XY on xz plane, got {b1_xz}"
    assert b1_xz["y"] == 0, f"Expected normal axis y=0 preserved on xz plane, got {b1_xz}"
    assert math.isfinite(b1_xz["z"])


def test_t5_13_inline_text_overlay_closes_without_overwrite_on_same_id_import(app: AppDriver) -> None:
    """B12: Same-ID JSON import closes open 2D/3D inline text overlay without overwriting imported text."""
    # 1) 2D inline overlay closed on same-ID JSON import
    app.import_doc(make_doc([make_box("b1", "BeforeImport", 0, 0, 0)], [], mode="2d"))
    app.box_2d("b1").dblclick()
    ta_2d = app.by_testid(Selectors.CANVAS_2D).locator("textarea.text-edit-overlay")
    expect(ta_2d).to_be_visible()
    ta_2d.fill("DirtyUncommitted")

    app.import_doc(make_doc([make_box("b1", "ImportedFresh", 0, 0, 0)], [], mode="2d"))
    assert app.by_testid(Selectors.CANVAS_2D).locator("textarea.text-edit-overlay:visible").count() == 0
    expect(ta_2d).to_be_hidden()

    c2d = app.by_testid(Selectors.CANVAS_2D).bounding_box()
    assert c2d is not None
    app.page.mouse.click(c2d["x"] + 25.0, c2d["y"] + 25.0)
    app.wait_frames(2)
    assert app.export_doc()["boxes"]["b1"]["text"] == "ImportedFresh"

    # 2) 3D inline overlay closed on same-ID JSON import
    app.import_doc(make_doc([make_box("b1", "Before3D", 0, 0, 0)], [], mode="3d"))
    app.page.locator('[data-box-id="b1"]').first.dblclick()
    ta_3d = app.by_testid("editor3d-text-overlay")
    expect(ta_3d).to_be_visible()
    ta_3d.fill("Dirty3D")

    app.import_doc(make_doc([make_box("b1", "Imported3D", 0, 0, 0)], [], mode="3d"))
    expect(ta_3d).to_have_count(0)

    c3d = app.webgl_canvas().bounding_box()
    assert c3d is not None
    app.page.mouse.click(c3d["x"] + 20.0, c3d["y"] + 20.0)
    app.wait_frames(2)
    assert app.export_doc()["boxes"]["b1"]["text"] == "Imported3D"
