from __future__ import annotations

import math

import pytest
from playwright.sync_api import expect

from fixtures_data import (
    ALL_PLANES,
    ALL_SHAPES,
    make_box,
    make_connector,
    make_doc,
    pair_doc,
)
from helpers import (
    AppDriver,
    Selectors,
    assert_boxes_coplanar,
    assert_relative_layout_preserved,
)

pytestmark = pytest.mark.tier1


# ---------------------------------------------------------------------------
# E1: 2D Box CRUD & Styling (T1-E1-01 .. T1-E1-06)
# ---------------------------------------------------------------------------


def test_t1_e1_01_create_box_2d(app: AppDriver) -> None:
    box_id = app.create_box_2d(400, 300)
    assert app.boxes_2d().count() == 1
    expect(app.box_2d(box_id)).to_be_visible()
    doc = app.export_doc()
    assert len(doc["boxes"]) == 1
    box = doc["boxes"][box_id]
    assert box["width"] >= 40 and box["height"] >= 32


def test_t1_e1_02_inline_edit_box_text_2d(app: AppDriver) -> None:
    box_id = app.create_box_2d(400, 300)
    app.edit_box_text_2d(box_id, "Architecture")
    expect(app.box_2d(box_id)).to_contain_text("Architecture")
    app.select_box_2d(box_id)
    assert app.by_testid(Selectors.INSPECTOR_TEXT).input_value() == "Architecture"
    doc = app.export_doc()
    assert doc["boxes"][box_id]["text"] == "Architecture"


def test_t1_e1_03_move_box_2d_drag_and_inspector(app: AppDriver) -> None:
    box_id = app.create_box_2d(360, 260)
    rect_before = app.box_2d(box_id).bounding_box()
    assert rect_before is not None

    app.drag_box_2d(box_id, 120, 80)
    rect_after = app.box_2d(box_id).bounding_box()
    assert rect_after is not None
    assert rect_after["x"] > rect_before["x"] + 60
    assert rect_after["y"] > rect_before["y"] + 40

    app.select_box_2d(box_id)
    app.set_inspector(x=250, y=-140)
    doc = app.export_doc()
    assert math.isclose(doc["boxes"][box_id]["x"], 250.0, abs_tol=1.0)
    assert math.isclose(doc["boxes"][box_id]["y"], -140.0, abs_tol=1.0)


def test_t1_e1_04_resize_box_2d_via_inspector(app: AppDriver) -> None:
    box_id = app.create_box_2d(400, 300)
    rect_before = app.box_2d(box_id).bounding_box()
    assert rect_before is not None
    app.select_box_2d(box_id)
    app.set_inspector(w=240, h=110)

    rect_after = app.box_2d(box_id).bounding_box()
    assert rect_after is not None
    assert rect_after["width"] > rect_before["width"]
    assert rect_after["height"] > rect_before["height"]

    doc = app.export_doc()
    assert math.isclose(doc["boxes"][box_id]["width"], 240.0, abs_tol=1e-3)
    assert math.isclose(doc["boxes"][box_id]["height"], 110.0, abs_tol=1e-3)


@pytest.mark.parametrize("shape", ALL_SHAPES)
def test_t1_e1_05_style_box_shape_2d(app: AppDriver, shape: str) -> None:
    box_id = app.create_box_2d(400, 300)
    app.select_box_2d(box_id)
    app.set_inspector(shape=shape)
    assert app.by_testid(Selectors.INSPECTOR_SHAPE).input_value() == shape
    doc = app.export_doc()
    assert doc["boxes"][box_id]["shape"] == shape


def test_t1_e1_06_delete_box_2d(app: AppDriver) -> None:
    box_id = app.create_box_2d(400, 300)
    app.select_box_2d(box_id)
    app.delete_selected()
    assert app.boxes_2d().count() == 0
    doc = app.export_doc()
    assert doc["boxes"] == {}


# ---------------------------------------------------------------------------
# E2: 2D Connectors & Attachment (T1-E2-01 .. T1-E2-05)
# ---------------------------------------------------------------------------


def test_t1_e2_01_create_connector_2d(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d", connected=False))
    app.fit()
    conn_id = app.connect_boxes_2d("box-a", "box-b")
    assert app.connectors_2d().count() == 1
    doc = app.export_doc()
    assert len(doc["connectors"]) == 1
    conn = next(iter(doc["connectors"].values()))
    assert conn["sourceId"] == "box-a" and conn["targetId"] == "box-b"
    if conn_id:
        assert conn["id"] == conn_id


def test_t1_e2_02_edit_connector_label_and_style_2d(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d", connected=True))
    app.fit()
    app.select_connector_2d("conn-ab")
    app.set_connector_inspector(label="depends on", style="dashed")
    expect(app.by_testid(Selectors.CANVAS_2D)).to_contain_text("depends on")
    doc = app.export_doc()
    conn = doc["connectors"]["conn-ab"]
    assert conn["label"] == "depends on"
    assert conn["style"] == "dashed"


def test_t1_e2_03_connector_routing_and_arrow_modes(app: AppDriver) -> None:
    boxes = [
        make_box("a", "A", -250, 100),
        make_box("b", "B", 250, 100),
        make_box("c", "C", -250, -140),
        make_box("d", "D", 250, -140),
    ]
    conns = [
        make_connector("c-ortho-end", "a", "b", routing="orthogonal", arrow="end", style="solid"),
        make_connector("c-straight-both", "c", "d", routing="straight", arrow="both", style="dotted"),
        make_connector("c-none", "a", "c", routing="straight", arrow="none", style="dashed"),
    ]
    app.import_doc(make_doc(boxes, conns, mode="2d"))
    app.fit()
    for cid in ("c-ortho-end", "c-straight-both", "c-none"):
        ep = app.get_connector_endpoints_2d(cid)
        assert ep is not None, f"Missing SVG geometry for {cid}"
        assert all(math.isfinite(ep[k]) for k in ("x1", "y1", "x2", "y2"))
    doc = app.export_doc()
    assert doc["connectors"]["c-ortho-end"]["routing"] == "orthogonal"
    assert doc["connectors"]["c-straight-both"]["arrow"] == "both"
    assert doc["connectors"]["c-none"]["arrow"] == "none"


def test_t1_e2_04_dynamic_reanchoring_on_box_move_2d(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d", connected=True))
    app.fit()
    ep_before = app.get_connector_endpoints_2d("conn-ab")
    assert ep_before is not None

    app.drag_box_2d("box-b", 150, 100)
    ep_after = app.get_connector_endpoints_2d("conn-ab")
    box_b_rect = app.box_2d("box-b").bounding_box()
    assert ep_after is not None and box_b_rect is not None

    # End point must have shifted significantly and still touch box B's expanded bounding box
    dist_moved = math.hypot(ep_after["x2"] - ep_before["x2"], ep_after["y2"] - ep_before["y2"])
    assert dist_moved > 50.0
    assert box_b_rect["x"] - 12 <= ep_after["x2"] <= box_b_rect["x"] + box_b_rect["width"] + 12
    assert box_b_rect["y"] - 12 <= ep_after["y2"] <= box_b_rect["y"] + box_b_rect["height"] + 12


def test_t1_e2_05_dynamic_reanchoring_on_box_resize_2d(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=240, by=0, bz=0, mode="2d", connected=True))
    app.fit()
    ep_before = app.get_connector_endpoints_2d("conn-ab")
    assert ep_before is not None

    app.select_box_2d("box-a")
    app.set_inspector(w=300, h=140)
    ep_after = app.get_connector_endpoints_2d("conn-ab")
    box_a_rect = app.box_2d("box-a").bounding_box()
    assert ep_after is not None and box_a_rect is not None

    assert abs(ep_after["x1"] - ep_before["x1"]) > 10.0 or abs(ep_after["y1"] - ep_before["y1"]) > 10.0
    assert box_a_rect["x"] - 12 <= ep_after["x1"] <= box_a_rect["x"] + box_a_rect["width"] + 12


# ---------------------------------------------------------------------------
# E3: 2D Canvas Navigation (T1-E3-01 .. T1-E3-05)
# ---------------------------------------------------------------------------


def test_t1_e3_01_viewport_pan_2d(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-150, ay=0, az=0, bx=150, by=0, bz=0, mode="2d"))
    app.fit()
    doc_before = app.export_doc()
    rect_before = app.box_2d("box-a").bounding_box()
    assert rect_before is not None

    app.pan_2d(150, 100)
    rect_after = app.box_2d("box-a").bounding_box()
    assert rect_after is not None
    assert math.hypot(rect_after["x"] - rect_before["x"], rect_after["y"] - rect_before["y"]) > 20.0

    doc_after = app.export_doc()
    assert doc_after["boxes"]["box-a"]["x"] == doc_before["boxes"]["box-a"]["x"]
    assert doc_after["boxes"]["box-a"]["y"] == doc_before["boxes"]["box-a"]["y"]


def test_t1_e3_02_viewport_zoom_in_2d(app: AppDriver) -> None:
    app.import_doc(make_doc([make_box("box-a", "Zoom", 0, 0, width=160, height=72)], [], mode="2d"))
    app.fit()
    rect_before = app.box_2d("box-a").bounding_box()
    assert rect_before is not None
    app.zoom_2d(-240, steps=3)
    rect_after = app.box_2d("box-a").bounding_box()
    assert rect_after is not None
    assert rect_after["width"] > rect_before["width"]
    doc = app.export_doc()
    assert math.isclose(doc["boxes"]["box-a"]["width"], 160.0, abs_tol=1e-4)


def test_t1_e3_03_viewport_zoom_out_2d(app: AppDriver) -> None:
    app.import_doc(make_doc([make_box("box-a", "ZoomOut", 0, 0, width=160, height=72)], [], mode="2d"))
    app.fit()
    rect_before = app.box_2d("box-a").bounding_box()
    assert rect_before is not None
    app.zoom_2d(240, steps=3)
    rect_after = app.box_2d("box-a").bounding_box()
    assert rect_after is not None
    assert rect_after["width"] < rect_before["width"]
    doc = app.export_doc()
    assert math.isclose(doc["boxes"]["box-a"]["width"], 160.0, abs_tol=1e-4)


def test_t1_e3_04_fit_to_content_2d(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("far-1", "Far NE", 2500, 1800),
            make_box("far-2", "Far SW", -2200, -1500),
        ],
        [],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.fit()
    cbox = app.by_testid(Selectors.CANVAS_2D).bounding_box()
    assert cbox is not None
    for bid in ("far-1", "far-2"):
        r = app.box_2d(bid).bounding_box()
        assert r is not None
        cx = r["x"] + r["width"] / 2.0
        cy = r["y"] + r["height"] / 2.0
        assert cbox["x"] <= cx <= cbox["x"] + cbox["width"]
        assert cbox["y"] <= cy <= cbox["y"] + cbox["height"]


def test_t1_e3_05_tool_toggle_select_vs_add_box_2d(app: AppDriver) -> None:
    app.create_box_2d(400, 300)
    assert app.boxes_2d().count() == 1
    app.select_tool(Selectors.TOOL_SELECT)
    cbox = app.by_testid(Selectors.CANVAS_2D).bounding_box()
    assert cbox is not None
    app.page.mouse.click(cbox["x"] + 220, cbox["y"] + 220)
    app.wait_frames(2)
    assert app.boxes_2d().count() == 1


# ---------------------------------------------------------------------------
# E4: 3D Scene & Navigation (T1-E4-01 .. T1-E4-05)
# ---------------------------------------------------------------------------


def test_t1_e4_01_3d_webgl_initialization(app: AppDriver) -> None:
    app.switch_to_3d()
    assert app.mode() == "3d"
    info = app.assert_webgl_active()
    assert info["width"] > 0 and info["height"] > 0


def test_t1_e4_02_3d_camera_orbit(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=160, mode="3d"))
    app.switch_to_3d()
    before_doc = app.export_doc()
    img_before = app.canvas_3d_png()
    app.orbit_3d(140, 60)
    img_after = app.canvas_3d_png()
    assert img_before != img_after, "Orbiting 3D camera should change rendered frame"
    assert app.export_doc()["boxes"] == before_doc["boxes"]


def test_t1_e4_03_3d_camera_zoom_and_pan(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=160, mode="3d"))
    app.switch_to_3d()
    before_doc = app.export_doc()
    app.zoom_3d(-240, steps=2)
    app.pan_3d(80, 50)
    app.assert_webgl_active()
    assert app.export_doc()["boxes"] == before_doc["boxes"]


def test_t1_e4_04_3d_camera_presets(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=40, az=0, bx=180, by=-40, bz=200, mode="3d"))
    app.switch_to_3d()
    before_doc = app.export_doc()
    screenshots: dict[str, bytes] = {}
    for preset in ("front", "top", "iso"):
        assert app.click_camera_preset(preset), f"Camera preset {preset!r} control not found"
        app.assert_webgl_active()
        screenshots[preset] = app.canvas_3d_png()
    assert len({screenshots["front"], screenshots["top"], screenshots["iso"]}) >= 2, (
        "Expected camera presets (front/top/iso) to change 3D rendered angle"
    )
    assert app.export_doc()["boxes"] == before_doc["boxes"]


def test_t1_e4_05_3d_fit_to_content(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("b1", "Layer 0", -1200, -800, -400),
            make_box("b2", "Layer 2", 1200, 800, 400),
        ],
        [make_connector("c1", "b1", "b2")],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.fit()
    app.assert_webgl_active()
    assert app.export_doc()["boxes"]["b2"]["z"] == 400


# ---------------------------------------------------------------------------
# E5: 3D Box CRUD & Spatial Editing (T1-E5-01 .. T1-E5-06)
# ---------------------------------------------------------------------------


def test_t1_e5_01_create_box_3d(app: AppDriver) -> None:
    app.switch_to_3d()
    app.create_box_3d(420, 320)
    doc = app.export_doc()
    assert doc["mode"] == "3d"
    assert len(doc["boxes"]) == 1


def test_t1_e5_02_select_3d_box_and_inspect_coords(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "DepthNode", x=120, y=-40, z=120)], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("n1", doc=doc_in)
    assert app.by_testid(Selectors.INSPECTOR_TEXT).input_value() == "DepthNode"
    assert math.isclose(float(app.by_testid(Selectors.INSPECTOR_X).input_value()), 120.0, abs_tol=1.0)
    assert math.isclose(float(app.by_testid(Selectors.INSPECTOR_Y).input_value()), -40.0, abs_tol=1.0)
    assert math.isclose(float(app.by_testid(Selectors.INSPECTOR_Z).input_value()), 120.0, abs_tol=1.0)


def test_t1_e5_03_edit_box_text_in_3d(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "Initial", x=0, y=0, z=60)], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("n1", doc=doc_in)
    app.set_inspector(text="Layer 3D")
    doc_out = app.export_doc()
    assert doc_out["boxes"]["n1"]["text"] == "Layer 3D"


def test_t1_e5_04_move_box_in_3d_via_inspector(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "Move3D", x=0, y=0, z=0)], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("n1", doc=doc_in)
    app.set_inspector(x=200, y=-100, z=180)
    doc_out = app.export_doc()
    b = doc_out["boxes"]["n1"]
    assert math.isclose(b["x"], 200.0, abs_tol=1.0)
    assert math.isclose(b["y"], -100.0, abs_tol=1.0)
    assert math.isclose(b["z"], 180.0, abs_tol=1.0)


def test_t1_e5_05_move_box_in_3d_via_canvas_drag(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "Drag3D", x=0, y=0, z=40)], [], mode="3d")
    app.import_doc(doc_in)
    app.drag_box_3d("n1", 110, -70, doc=doc_in)
    doc_out = app.export_doc()
    b = doc_out["boxes"]["n1"]
    assert math.hypot(b["x"] - 0.0, b["y"] - 0.0) > 10.0, f"Expected 3D box drag to move (x,y), got {b}"


def test_t1_e5_06_resize_and_delete_box_3d(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "ResizeDel", x=0, y=0, z=50)], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("n1", doc=doc_in)
    app.set_inspector(w=220, h=96)
    doc_resized = app.export_doc()
    assert math.isclose(doc_resized["boxes"]["n1"]["width"], 220.0, abs_tol=1e-3)
    assert math.isclose(doc_resized["boxes"]["n1"]["height"], 96.0, abs_tol=1e-3)

    app.delete_selected()
    doc_deleted = app.export_doc()
    assert doc_deleted["boxes"] == {}


# ---------------------------------------------------------------------------
# E6: 3D Connectors & Attachment (T1-E6-01 .. T1-E6-05)
# ---------------------------------------------------------------------------


def test_t1_e6_01_create_connector_in_3d(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=150, mode="3d", connected=False)
    app.import_doc(doc_in)
    app.connect_boxes_3d("box-a", "box-b", doc=doc_in)
    doc_out = app.export_doc()
    assert len(doc_out["connectors"]) == 1
    conn = next(iter(doc_out["connectors"].values()))
    assert {conn["sourceId"], conn["targetId"]} == {"box-a", "box-b"}


def test_t1_e6_02_edit_3d_connector_label_and_style(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=100, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.select_connector_3d("conn-ab", doc=doc_in)
    app.set_connector_inspector(label="3D link", style="dotted")
    doc_out = app.export_doc()
    assert doc_out["connectors"]["conn-ab"]["label"] == "3D link"
    assert doc_out["connectors"]["conn-ab"]["style"] == "dotted"


def test_t1_e6_03_3d_connector_stays_linked_after_xy_z_move(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=0, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.select_box_3d("box-a", doc=doc_in)
    app.set_inspector(x=0, z=250)
    app.assert_webgl_active()
    doc_out = app.export_doc()
    assert doc_out["boxes"]["box-a"]["z"] == 250
    assert doc_out["connectors"]["conn-ab"]["sourceId"] == "box-a"
    assert doc_out["connectors"]["conn-ab"]["targetId"] == "box-b"


def test_t1_e6_04_delete_3d_connector_directly(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=80, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.select_connector_3d("conn-ab", doc=doc_in)
    app.delete_selected()
    doc_out = app.export_doc()
    assert doc_out["connectors"] == {}
    assert set(doc_out["boxes"].keys()) == {"box-a", "box-b"}


def test_t1_e6_05_multilayer_3d_connectors_across_z(app: AppDriver) -> None:
    boxes = [
        make_box("z0", "Z0", -240, 0, 0),
        make_box("z1", "Z1", -80, 120, 100),
        make_box("z2", "Z2", 80, -120, 200),
        make_box("z3", "Z3", 240, 0, 300),
    ]
    conns = [
        make_connector("c01", "z0", "z1"),
        make_connector("c12", "z1", "z2"),
        make_connector("c23", "z2", "z3"),
    ]
    app.import_doc(make_doc(boxes, conns, mode="3d"))
    app.assert_webgl_active()
    doc_out = app.export_doc()
    assert len(doc_out["connectors"]) == 3


# ---------------------------------------------------------------------------
# E7: 2D -> 3D Coplanar Conversion R2 (T1-E7-01 .. T1-E7-05)
# ---------------------------------------------------------------------------


def test_t1_e7_01_convert_2d_to_3d_default_xy_coplanar(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("a", "A", -200, 100),
            make_box("b", "B", 0, -50),
            make_box("c", "C", 220, 120),
        ],
        [make_connector("c1", "a", "b"), make_connector("c2", "b", "c")],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.switch_to_3d()
    doc_out = app.export_doc()
    assert doc_out["mode"] == "3d"
    assert_boxes_coplanar(doc_out, plane="xy", plane_offset=0.0)


def test_t1_e7_02_convert_2d_to_3d_preserves_relative_layout(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("a", "A", -240, 120, width=180, height=80),
            make_box("b", "B", 120, -60, width=200, height=90),
            make_box("c", "C", 340, 200, width=140, height=72),
        ],
        [make_connector("c1", "a", "b")],
        mode="2d",
    )
    app.import_doc(doc_in)
    doc_2d = app.export_doc()
    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert_boxes_coplanar(doc_3d, plane="xy")
    assert_relative_layout_preserved(doc_2d, doc_3d, plane="xy")


def test_t1_e7_03_convert_2d_to_3d_preserves_connectors_and_styles(app: AppDriver) -> None:
    doc_in = make_doc(
        [make_box("a", "A", -200, 0), make_box("b", "B", 200, 0)],
        [make_connector("c1", "a", "b", label="flows", style="dashed", routing="straight", arrow="both")],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert doc_3d["connectors"] == doc_in["connectors"]


@pytest.mark.parametrize("plane", ALL_PLANES)
def test_t1_e7_04_convert_2d_to_3d_on_plane(app: AppDriver, plane: str) -> None:
    doc_in = pair_doc(ax=-180, ay=80, az=0, bx=180, by=-80, bz=0, mode="2d", plane=plane, connected=True)
    app.import_doc(doc_in)
    app.select_plane(plane)
    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert doc_3d["activePlane"] == plane
    assert_boxes_coplanar(doc_3d, plane=plane, plane_offset=doc_3d["planeOffset"])


def test_t1_e7_05_convert_live_authored_2d_map_to_3d(app: AppDriver) -> None:
    b1 = app.create_box_2d(260, 260)
    b2 = app.create_box_2d(560, 340)
    app.connect_boxes_2d(b1, b2)
    doc_2d = app.export_doc()
    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert doc_3d["mode"] == "3d"
    assert_boxes_coplanar(doc_3d, plane="xy")
    assert_relative_layout_preserved(doc_2d, doc_3d, plane="xy")


# ---------------------------------------------------------------------------
# E8: 3D -> 2D Non-Colliding Squash R3 Pass (T1-E8-01 .. T1-E8-05)
# ---------------------------------------------------------------------------


def test_t1_e8_01_squash_noncolliding_3d_xy(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("a", "A", -240, 120, z=0),
            make_box("b", "B", 0, -100, z=100),
            make_box("c", "C", 240, 120, z=-150),
        ],
        [],
        mode="3d",
        active_plane="xy",
    )
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=False)
    assert not app.collision_modal_visible()
    assert app.mode() == "2d"
    doc_out = app.export_doc()
    assert doc_out["mode"] == "2d"
    assert_boxes_coplanar(doc_out, plane="xy", plane_offset=doc_out["planeOffset"])


def test_t1_e8_02_squash_preserves_connectors(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-200, ay=50, az=-80, bx=200, by=-50, bz=160, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=False)
    assert app.connectors_2d().count() == 1
    doc_out = app.export_doc()
    assert doc_out["connectors"] == doc_in["connectors"]


def test_t1_e8_03_squash_preserves_text_shapes_sizes_colors(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("a", "DiamondNode", -220, 0, z=100, width=200, height=96, shape="diamond", fill_color="#fef08a"),
            make_box("b", "CylinderNode", 220, 0, z=-100, width=180, height=88, shape="cylinder", fill_color="#e9d5ff"),
        ],
        [],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=False)
    expect(app.box_2d("a")).to_contain_text("DiamondNode")
    expect(app.box_2d("b")).to_contain_text("CylinderNode")
    doc_out = app.export_doc()
    assert doc_out["boxes"]["a"]["shape"] == "diamond"
    assert doc_out["boxes"]["b"]["shape"] == "cylinder"
    assert doc_out["boxes"]["a"]["width"] == 200 and doc_out["boxes"]["a"]["height"] == 96
    assert doc_out["boxes"]["a"]["fillColor"].lower() == "#fef08a"


def test_t1_e8_04_squash_noncolliding_on_xz_plane(app: AppDriver) -> None:
    # Overlapping on XY (identical x, y) but separated by 200 along Z -> disjoint on XZ
    doc_in = make_doc(
        [
            make_box("a", "Front", 0, 0, z=0, width=160, height=72),
            make_box("b", "Back", 0, 10, z=200, width=160, height=72),
        ],
        [],
        mode="3d",
        active_plane="xz",
    )
    app.import_doc(doc_in)
    app.select_plane("xz")
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    doc_out = app.export_doc()
    assert_boxes_coplanar(doc_out, plane="xz", plane_offset=doc_out["planeOffset"])


def test_t1_e8_05_squash_noncolliding_on_yz_plane(app: AppDriver) -> None:
    # Identical X, separated in Z (240 > width 160) -> disjoint on YZ
    doc_in = make_doc(
        [
            make_box("a", "Left", 0, 0, z=0, width=160, height=72),
            make_box("b", "Right", 0, 0, z=240, width=160, height=72),
        ],
        [],
        mode="3d",
        active_plane="yz",
    )
    app.import_doc(doc_in)
    app.select_plane("yz")
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    doc_out = app.export_doc()
    assert_boxes_coplanar(doc_out, plane="yz", plane_offset=doc_out["planeOffset"])


# ---------------------------------------------------------------------------
# E9: 3D -> 2D Colliding Block R3 Fail (T1-E9-01 .. T1-E9-06)
# ---------------------------------------------------------------------------


def test_t1_e9_01_block_colliding_3d_to_2d_xy(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=0, ay=0, az=0, bx=40, by=10, bz=200, mode="3d"))
    app.switch_to_2d(expect_blocked=True)
    assert app.collision_modal_visible()
    assert app.mode() == "3d"


def test_t1_e9_02_collision_modal_lists_box_labels(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=0, ay=0, az=0, bx=40, by=10, bz=200, mode="3d"))
    app.switch_to_2d(expect_blocked=True)
    summary = app.collision_summary()
    details = app.collision_list_text()
    assert len(summary.strip()) > 0
    assert "Box A" in details and "Box B" in details


def test_t1_e9_03_preserve_3d_layout_verbatim_on_block(app: AppDriver) -> None:
    doc_in = pair_doc(ax=15, ay=-25, az=0, bx=55, by=-10, bz=220, mode="3d", connected=True)
    app.import_doc(doc_in)
    before = app.export_doc()
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()
    after = app.export_doc()
    assert after == before


def test_t1_e9_04_dismiss_collision_modal_returns_to_3d(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=0, ay=0, az=0, bx=30, by=0, bz=180, mode="3d"))
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()
    assert not app.collision_modal_visible()
    assert app.mode() == "3d"
    app.assert_webgl_active()


def test_t1_e9_05_colliding_boxes_highlight_and_scene_healthy(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=0, ay=0, az=0, bx=30, by=0, bz=180, mode="3d"))
    before_png = app.canvas_3d_png()
    app.switch_to_2d(expect_blocked=True)
    app.assert_webgl_active()
    after_png = app.canvas_3d_png()
    assert len(before_png) > 0 and len(after_png) > 0
    assert after_png != before_png, "Expected 3D canvas screenshot to reflect collision highlight on block"
    app.dismiss_collision_modal()
    app.assert_webgl_active()


def test_t1_e9_06_noncolliding_third_box_excluded_from_collision_report(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("a", "OverlapAlpha", 0, 0, z=0),
            make_box("b", "OverlapBeta", 40, 10, z=160),
            make_box("c", "SafeGamma", 600, 400, z=80),
        ],
        [],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=True)
    details = app.collision_list_text()
    assert "OverlapAlpha" in details and "OverlapBeta" in details
    assert "SafeGamma" not in details


# ---------------------------------------------------------------------------
# E10: Persistence, JSON IO & Sample Maps (T1-E10-01 .. T1-E10-05)
# ---------------------------------------------------------------------------


def test_t1_e10_01_export_json_v1_schema(app: AppDriver) -> None:
    b1 = app.create_box_2d(260, 280)
    b2 = app.create_box_2d(540, 280)
    app.connect_boxes_2d(b1, b2)
    doc = app.export_doc(validate=True)
    assert doc["version"] == 1
    assert len(doc["boxes"]) == 2
    assert len(doc["connectors"]) == 1


def test_t1_e10_02_import_valid_json_v1(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=0, mode="2d", connected=True)
    app.import_doc(doc_in)
    assert app.mode() == "2d"
    assert app.boxes_2d().count() == 2
    assert app.connectors_2d().count() == 1


def test_t1_e10_03_localstorage_autosave_survives_reload(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-180, ay=40, az=0, bx=180, by=-40, bz=0, mode="2d", connected=True)
    app.import_doc(doc_in)
    app.reload()
    assert app.boxes_2d().count() == 2
    assert app.connectors_2d().count() == 1
    doc_out = app.export_doc()
    assert set(doc_out["boxes"].keys()) == {"box-a", "box-b"}


@pytest.mark.parametrize(
    ("aliases", "min_boxes"),
    [
        (["screenshot-2d", "screenshot"], 14),
        (["themis-1-2d", "themis 1 (2d)", "themis-1"], 14),
        (["themis-2-2d", "themis 2 (2d)", "themis-2"], 12),
    ],
)
def test_t1_e10_04_load_2d_builtin_sample_maps(app: AppDriver, aliases: list[str], min_boxes: int) -> None:
    app.load_sample(aliases)
    assert app.mode() == "2d"
    doc = app.export_doc()
    assert len(doc["boxes"]) >= min_boxes
    assert len(doc["connectors"]) >= 10


@pytest.mark.parametrize(
    "aliases",
    [
        ["themis-1-3d-noncolliding", "themis 1 3d", "noncolliding"],
        ["themis-2-3d-colliding", "themis 2 3d", "colliding"],
    ],
)
def test_t1_e10_05_load_3d_builtin_sample_maps(app: AppDriver, aliases: list[str]) -> None:
    app.load_sample(aliases)
    assert app.mode() == "3d"
    doc = app.export_doc()
    z_values = {round(float(b["z"]), 3) for b in doc["boxes"].values()}
    assert len(z_values) >= 2, f"Expected multi-Z coordinates in 3D sample, got {z_values}"


# ---------------------------------------------------------------------------
# E11: Undo / Redo & Mode Integrity (T1-E11-01 .. T1-E11-05)
# ---------------------------------------------------------------------------


def test_t1_e11_01_undo_redo_box_creation_2d(app: AppDriver) -> None:
    app.create_box_2d(400, 300)
    assert app.boxes_2d().count() == 1
    app.undo()
    assert app.boxes_2d().count() == 0
    app.redo()
    assert app.boxes_2d().count() == 1


def test_t1_e11_02_undo_redo_edit_and_move_2d(app: AppDriver) -> None:
    box_id = app.create_box_2d(360, 260)
    x_initial = app.export_doc()["boxes"][box_id]["x"]
    target_x = 320.0 if abs(x_initial - 320.0) > 20.0 else 480.0

    app.edit_box_text_2d(box_id, "Renamed")
    app.select_box_2d(box_id)
    app.set_inspector(x=target_x)

    app.undo()
    doc_u1 = app.export_doc()
    assert not math.isclose(doc_u1["boxes"][box_id]["x"], target_x, abs_tol=1.0)
    assert doc_u1["boxes"][box_id]["text"] == "Renamed"
    app.undo()
    doc_u2 = app.export_doc()
    assert doc_u2["boxes"][box_id]["text"] != "Renamed"

    app.redo()
    app.redo()
    doc_r2 = app.export_doc()
    assert doc_r2["boxes"][box_id]["text"] == "Renamed"
    assert math.isclose(doc_r2["boxes"][box_id]["x"], target_x, abs_tol=1.0)


def test_t1_e11_03_undo_redo_in_3d_mode(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "ZEdit", x=0, y=0, z=40)], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("n1", doc=doc_in)
    app.set_inspector(z=240)
    assert app.export_doc()["boxes"]["n1"]["z"] == 240
    app.undo()
    assert app.export_doc()["boxes"]["n1"]["z"] == 40
    app.redo()
    assert app.export_doc()["boxes"]["n1"]["z"] == 240


def test_t1_e11_04_undo_redo_2d_to_3d_conversion(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d"))
    app.switch_to_3d()
    assert app.mode() == "3d"
    app.undo()
    assert app.mode() == "2d"
    app.redo()
    assert app.mode() == "3d"


def test_t1_e11_05_undo_successful_3d_to_2d_squash(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-200, ay=0, az=20, bx=200, by=0, bz=180, mode="3d"))
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    app.undo()
    assert app.mode() == "3d"
    doc = app.export_doc()
    assert doc["boxes"]["box-a"]["z"] == 20
    assert doc["boxes"]["box-b"]["z"] == 180
