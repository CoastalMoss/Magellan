"""End-to-end Playwright tests for Miro/Canva-style grid snapping and smart guides (2D & 3D)."""

from __future__ import annotations

import math

import pytest
from playwright.sync_api import expect

from fixtures_data import make_box, make_doc
from helpers import AppDriver, Selectors

pytestmark = pytest.mark.tier1


def _wait_frames(page, count: int = 2) -> None:
    page.evaluate(
        """(n) => new Promise((resolve) => {
            let i = 0;
            const step = () => {
                i += 1;
                if (i >= n) resolve();
                else requestAnimationFrame(step);
            };
            requestAnimationFrame(step);
        })""",
        count,
    )


def test_snap_toolbar_toggles_persistence_and_undo_isolation(app: AppDriver) -> None:
    page = app.page
    btn_grid = page.locator('[data-testid="toggle-snap-grid"]')
    btn_guides = page.locator('[data-testid="toggle-smart-guides"]')
    sel_size = page.locator('[data-testid="select-grid-size"]')

    expect(btn_grid).to_have_attribute("aria-pressed", "true")
    expect(btn_guides).to_have_attribute("aria-pressed", "true")
    expect(sel_size).to_have_value("20")

    # Toggling snap settings updates v2 document & persists, WITHOUT enabling Undo
    btn_grid.click()
    btn_guides.click()
    sel_size.select_option("40")
    _wait_frames(page, 2)

    expect(btn_grid).to_have_attribute("aria-pressed", "false")
    expect(btn_guides).to_have_attribute("aria-pressed", "false")
    expect(app.by_testid(Selectors.BTN_UNDO)).to_be_disabled()

    doc = app.export_doc(validate=True)
    assert doc["version"] == 2
    assert doc["snap"] == {"grid": False, "guides": False, "gridSize": 40}

    # Reload preserves v2 snap settings
    app.reload()
    expect(btn_grid).to_have_attribute("aria-pressed", "false")
    expect(btn_guides).to_have_attribute("aria-pressed", "false")
    expect(sel_size).to_have_value("40")

    # Create a box, turn Grid ON, then Undo -> box creation undoes while snap.grid stays ON
    app.create_box_2d(400, 300)
    assert app.boxes_2d().count() == 1
    btn_grid.click()
    _wait_frames(page, 1)
    expect(btn_grid).to_have_attribute("aria-pressed", "true")

    app.undo()
    assert app.boxes_2d().count() == 0
    expect(btn_grid).to_have_attribute("aria-pressed", "true")
    assert app.export_doc()["snap"]["grid"] is True


def test_2d_grid_snapping_grid_size_and_alt_bypass(app: AppDriver) -> None:
    page = app.page
    doc_in = make_doc(
        [make_box("b1", "Solo", x=100, y=0, z=0, width=160, height=80)],
        [],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.fit()

    # Zoom to 1.0 so screen px == world px for deterministic drag assertions
    page.evaluate("() => { /* fit already sets clean zoom */ }")
    box_loc = app.box_2d("b1")
    rect0 = box_loc.bounding_box()
    assert rect0 is not None

    # Drag by an off-grid offset (+27, +13) with 20px grid ON -> top-left edge lands on 20px grid
    cx = rect0["x"] + rect0["width"] / 2
    cy = rect0["y"] + rect0["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 27, cy + 13, steps=8)
    page.mouse.up()
    _wait_frames(page, 2)

    b1 = app.export_doc()["boxes"]["b1"]
    left_edge = b1["x"] - b1["width"] / 2
    top_edge = -b1["y"] - b1["height"] / 2
    assert math.isclose(left_edge % 20, 0.0, abs_tol=1e-3) or math.isclose(left_edge % 20, 20.0, abs_tol=1e-3)
    assert math.isclose(top_edge % 20, 0.0, abs_tol=1e-3) or math.isclose(top_edge % 20, 20.0, abs_tol=1e-3)

    # Switch to 40px grid and drag -> top-left lands on 40px multiple
    page.locator('[data-testid="select-grid-size"]').select_option("40")
    _wait_frames(page, 1)
    rect1 = box_loc.bounding_box()
    assert rect1 is not None
    cx = rect1["x"] + rect1["width"] / 2
    cy = rect1["y"] + rect1["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 55, cy + 25, steps=8)
    page.mouse.up()
    _wait_frames(page, 2)

    b1_40 = app.export_doc()["boxes"]["b1"]
    left40 = b1_40["x"] - b1_40["width"] / 2
    assert math.isclose(left40 % 40, 0.0, abs_tol=1e-3) or math.isclose(left40 % 40, 40.0, abs_tol=1e-3)

    # Hold Alt while dragging -> bypasses 40px grid snapping cleanly
    rect2 = box_loc.bounding_box()
    assert rect2 is not None
    cx = rect2["x"] + rect2["width"] / 2
    cy = rect2["y"] + rect2["height"] / 2
    page.keyboard.down("Alt")
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 17, cy + 13, steps=8)
    page.mouse.up()
    page.keyboard.up("Alt")
    _wait_frames(page, 2)

    b1_alt = app.export_doc()["boxes"]["b1"]
    left_alt = b1_alt["x"] - b1_alt["width"] / 2
    rem40 = abs(left_alt % 40)
    assert 2.0 < rem40 < 38.0, f"Expected off-grid landing with Alt bypass, got left={left_alt}"


def test_2d_smart_alignment_guides_and_priority_over_grid(app: AppDriver) -> None:
    page = app.page
    # Peer A sits off-grid: left edge = 13 (x=93, width=160), top = 0 (y=-40, height=80)
    # Moving box B starts at left=40, top=140 (x=120, y=-180)
    doc_in = make_doc(
        [
            make_box("a", "Peer A", x=93, y=-40, z=0, width=160, height=80),
            make_box("b", "Mover B", x=120, y=-180, z=0, width=160, height=80),
        ],
        [],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.fit()

    box_a = app.box_2d("a").bounding_box()
    box_b = app.box_2d("b").bounding_box()
    assert box_a is not None and box_b is not None

    # Drag box B horizontally so its left edge lands ~2px away from A's off-grid left edge
    start_x = box_b["x"] + box_b["width"] / 2
    start_y = box_b["y"] + box_b["height"] / 2
    target_dx = (box_a["x"] - box_b["x"]) + 2.0

    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + target_dx, start_y, steps=10)
    _wait_frames(page, 2)

    # While dragging, alignment guide line MUST be rendered in the 2D guides SVG overlay
    guides = page.locator('[data-testid="canvas2d-guides"] [data-guide-kind="alignment"]')
    assert guides.count() >= 1, "Expected live alignment guide during 2D drag"

    page.mouse.up()
    _wait_frames(page, 2)

    # Guides clear immediately after mouseup
    assert page.locator('[data-testid="canvas2d-guides"] [data-guide-kind]').count() == 0

    # Smart guide beat 20px grid: B's left edge snapped to A's off-grid 13!
    b_after = app.export_doc()["boxes"]["b"]
    b_left = b_after["x"] - b_after["width"] / 2
    assert math.isclose(b_left, 13.0, abs_tol=1e-2)


def test_2d_equal_spacing_guides_and_distance_badge(app: AppDriver) -> None:
    page = app.page
    # L: x in [-200..-100], R: x in [80..180], M (width=100) starts below and drags into the middle
    # Exact equal-spacing position for M is x in [-60..40] (center -10), creating two 40px gaps!
    doc_in = make_doc(
        [
            make_box("L", "Left", x=-150, y=0, z=0, width=100, height=60),
            make_box("R", "Right", x=130, y=0, z=0, width=100, height=60),
            make_box("M", "Mid", x=15, y=0, z=0, width=100, height=60),
        ],
        [],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.fit()

    l_rect = app.box_2d("L").bounding_box()
    r_rect = app.box_2d("R").bounding_box()
    m_rect = app.box_2d("M").bounding_box()
    assert l_rect is not None and r_rect is not None and m_rect is not None

    mid_screen_x = (l_rect["x"] + l_rect["width"] + r_rect["x"]) / 2
    start_x = m_rect["x"] + m_rect["width"] / 2
    start_y = m_rect["y"] + m_rect["height"] / 2

    # Drag M to ~2px off the exact midpoint
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(mid_screen_x + 2.0, start_y, steps=10)
    _wait_frames(page, 2)

    spacing = page.locator('[data-testid="canvas2d-guides"] [data-guide-kind="spacing"]')
    assert spacing.count() >= 1, "Expected equal-spacing guide during drag"
    expect(spacing.first).to_contain_text("40 px")

    page.mouse.up()
    _wait_frames(page, 2)

    assert page.locator('[data-testid="canvas2d-guides"] [data-guide-kind]').count() == 0
    m_after = app.export_doc()["boxes"]["M"]
    assert math.isclose(m_after["x"], -10.0, abs_tol=1e-2)


def test_2d_resize_handle_snaps_to_peer_edge_and_shows_guide(app: AppDriver) -> None:
    page = app.page
    # Peer P has right edge at 213 (x=133, width=160); Mover M has left=0, right=160 (x=80, width=160)
    doc_in = make_doc(
        [
            make_box("p", "Peer P", x=133, y=-140, z=0, width=160, height=80),
            make_box("m", "Resize M", x=80, y=0, z=0, width=160, height=80),
        ],
        [],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.fit()

    app.select_box_2d("m")
    p_rect = app.box_2d("p").bounding_box()
    m_e_handle = app.box_2d("m").locator('[data-resize-handle="e"]').bounding_box()
    assert p_rect is not None and m_e_handle is not None

    start_x = m_e_handle["x"] + m_e_handle["width"] / 2
    start_y = m_e_handle["y"] + m_e_handle["height"] / 2
    target_x = p_rect["x"] + p_rect["width"] + 2.0

    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(target_x, start_y, steps=10)
    _wait_frames(page, 2)

    guides = page.locator('[data-testid="canvas2d-guides"] [data-guide-kind="alignment"]')
    assert guides.count() >= 1, "Expected alignment guide during 2D edge resize"

    page.mouse.up()
    _wait_frames(page, 2)

    assert page.locator('[data-testid="canvas2d-guides"] [data-guide-kind]').count() == 0
    m_after = app.export_doc()["boxes"]["m"]
    m_right = m_after["x"] + m_after["width"] / 2
    m_left = m_after["x"] - m_after["width"] / 2
    assert math.isclose(m_right, 213.0, abs_tol=1e-2)
    assert math.isclose(m_left, 0.0, abs_tol=1e-2)


def test_3d_cross_depth_alignment_guides_and_depth_snapping(app: AppDriver) -> None:
    page = app.page
    # Symmetric layout around x=0 so x=0 projects to viewport center at all Z depths (no perspective parallax).
    # Box A at (0, 140, z=0); Box B at (80, -60, z=120); Box C at (-80, -60, z=120)
    doc_in = make_doc(
        [
            make_box("a", "Front A", x=0, y=140, z=0, width=160, height=80),
            make_box("b", "Back B", x=80, y=-60, z=120, width=160, height=80),
            make_box("c", "Back C", x=-80, y=-60, z=120, width=160, height=80),
        ],
        [],
        mode="3d",
    )
    app.import_doc(doc_in)
    page.locator('[data-testid="btn-camera-front"]').click()
    _wait_frames(page, 4)

    a_hit = page.locator('[data-testid="canvas-3d"] [data-box-id="a"]').bounding_box()
    b_hit = page.locator('[data-testid="canvas-3d"] [data-box-id="b"]').bounding_box()
    assert a_hit is not None and b_hit is not None

    # Drag B horizontally toward A's center X (0) across different Z depth layers!
    start_x = b_hit["x"] + b_hit["width"] / 2
    start_y = b_hit["y"] + b_hit["height"] / 2
    target_x = a_hit["x"] + a_hit["width"] / 2 + 2.0

    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(target_x, start_y, steps=12)
    _wait_frames(page, 3)

    active_count = int(page.locator('[data-testid="canvas-3d"]').get_attribute("data-active-guides-count") or "0")
    assert active_count >= 1, f"Expected active 3D guide lines mid-drag, got count={active_count}"

    page.mouse.up()
    _wait_frames(page, 3)

    assert page.locator('[data-testid="canvas-3d"]').get_attribute("data-active-guides-count") == "0"
    b_after = app.export_doc()["boxes"]["b"]
    # Snapped cleanly to A's X=0 across different Z depth (still z=120)!
    assert math.isclose(b_after["x"], 0.0, abs_tol=1.5)
    assert math.isclose(b_after["z"], 120.0, abs_tol=1e-2)
