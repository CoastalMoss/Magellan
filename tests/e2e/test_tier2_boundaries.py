from __future__ import annotations

import math

import pytest
from playwright.sync_api import expect

from fixtures_data import (
    ALL_SHAPES,
    invalid_schema_payloads,
    malformed_json_payloads,
    make_box,
    make_connector,
    make_doc,
    multi_pair_colliding_doc,
    pair_doc,
    sample_screenshot_2d,
    sample_themis1_2d,
)
from helpers import (
    AppDriver,
    Selectors,
    assert_boxes_coplanar,
    assert_relative_layout_preserved,
    collision_pair_ids,
)

pytestmark = pytest.mark.tier2


# ---------------------------------------------------------------------------
# E1 Boundaries (T2-E1-01 .. T2-E1-06)
# ---------------------------------------------------------------------------


def test_t2_e1_01_size_and_depth_minimum_clamping(app: AppDriver) -> None:
    box_id = app.create_box_2d(400, 300)
    app.select_box_2d(box_id)
    app.set_inspector(w=10, h=5)
    doc = app.export_doc()
    assert doc["boxes"][box_id]["width"] >= 40
    assert doc["boxes"][box_id]["height"] >= 32
    assert doc["boxes"][box_id]["depth"] >= 4

    app.set_inspector(w=0, h=-5)
    doc2 = app.export_doc()
    assert doc2["boxes"][box_id]["width"] >= 40
    assert doc2["boxes"][box_id]["height"] >= 32
    assert doc2["boxes"][box_id]["depth"] >= 4


def test_t2_e1_02_cascading_delete_removes_all_attached_connectors(app: AppDriver) -> None:
    boxes = [
        make_box("a", "A", -250, 0),
        make_box("b", "Hub B", 0, 0),
        make_box("c", "C", 250, 120),
        make_box("d", "D", 250, -120),
    ]
    conns = [
        make_connector("c1", "a", "b"),
        make_connector("c2", "c", "b"),
        make_connector("c3", "b", "c"),
        make_connector("c4", "b", "d"),
        make_connector("c5", "c", "d"),
    ]
    app.import_doc(make_doc(boxes, conns, mode="2d"))
    app.select_box_2d("b")
    app.delete_selected()
    doc = app.export_doc()
    assert set(doc["boxes"].keys()) == {"a", "c", "d"}
    assert set(doc["connectors"].keys()) == {"c5"}


def test_t2_e1_03_whitespace_and_long_xss_multiline_text_2d(app: AppDriver) -> None:
    box_id = app.create_box_2d(400, 300)
    app.select_box_2d(box_id)
    app.set_inspector(text="   ")
    assert app.export_doc()["boxes"][box_id]["text"] == "   "

    payload = '<script>window.__xss=1</script> "quotes" & \n' + ("Mappa3D-" * 60)
    app.edit_box_text_2d(box_id, payload)
    assert app.page.evaluate("() => window.__xss || 0") == 0
    doc = app.export_doc()
    assert doc["boxes"][box_id]["text"] == payload


def test_t2_e1_04_negative_and_large_coordinates_2d(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("neg", "Neg", -5000, -3500),
            make_box("pos", "Pos", 12000, 9000),
        ],
        [],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.fit()
    doc_out = app.export_doc()
    assert doc_out["boxes"]["neg"]["x"] == -5000 and doc_out["boxes"]["neg"]["y"] == -3500
    assert doc_out["boxes"]["pos"]["x"] == 12000 and doc_out["boxes"]["pos"]["y"] == 9000


def test_t2_e1_05_delete_with_empty_selection_noop(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d"))
    app.select_tool(Selectors.TOOL_SELECT)
    expect(app.by_testid(Selectors.BTN_DELETE)).to_be_disabled()
    app.page.keyboard.press("Delete")
    app.wait_frames(2)
    assert app.boxes_2d().count() == 2
    assert len(app.export_doc()["boxes"]) == 2


def test_t2_e1_06_rapid_create_edit_delete_10_boxes(app: AppDriver) -> None:
    created: list[str] = []
    for idx in range(10):
        col = idx % 5
        row = idx // 5
        bid = app.create_box_2d(180 + col * 180, 180 + row * 160)
        created.append(bid)
    for bid in created[:5]:
        app.select_box_2d(bid)
        app.set_inspector(text=f"Kept-{bid[-4:]}")
    for bid in created[5:]:
        app.select_box_2d(bid)
        app.delete_selected()
    doc = app.export_doc()
    assert len(doc["boxes"]) == 5
    assert app.boxes_2d().count() == 5


# ---------------------------------------------------------------------------
# E2 Boundaries (T2-E2-01 .. T2-E2-05)
# ---------------------------------------------------------------------------


def test_t2_e2_01_self_loop_connector_graceful_handling(app: AppDriver) -> None:
    app.import_doc(make_doc([make_box("a", "Self", 0, 0)], [], mode="2d"))
    app.fit()
    app.connect_boxes_2d("a", "a")
    doc = app.export_doc()
    # Either rejected cleanly (0 connectors) or rendered without NaN SVG coords
    if doc["connectors"]:
        cid = next(iter(doc["connectors"].keys()))
        ep = app.get_connector_endpoints_2d(cid)
        assert ep is not None and all(math.isfinite(ep[k]) for k in ("x1", "y1", "x2", "y2"))


def test_t2_e2_02_overlapping_2d_boxes_with_connector(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=0, ay=0, az=0, bx=40, by=20, bz=0, mode="2d", connected=True))
    app.fit()
    ep = app.get_connector_endpoints_2d("conn-ab")
    assert ep is not None
    assert all(math.isfinite(ep[k]) for k in ("x1", "y1", "x2", "y2"))


def test_t2_e2_03_multiple_parallel_connectors_between_same_pair(app: AppDriver) -> None:
    doc_in = make_doc(
        [make_box("a", "A", -220, 0), make_box("b", "B", 220, 0)],
        [
            make_connector("c1", "a", "b", label="forward-1"),
            make_connector("c2", "a", "b", label="forward-2", style="dashed"),
            make_connector("c3", "b", "a", label="reverse", style="dotted"),
        ],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.fit()
    assert app.connectors_2d().count() == 3
    app.drag_box_2d("b", 80, 90)
    assert app.connectors_2d().count() == 3
    assert len(app.export_doc()["connectors"]) == 3


def test_t2_e2_04_connector_between_coincident_center_boxes(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=0, ay=0, az=0, bx=0, by=0, bz=0, mode="2d", connected=True))
    app.fit()
    ep = app.get_connector_endpoints_2d("conn-ab")
    assert ep is not None
    assert "nan" not in ep["d"].lower()
    assert all(math.isfinite(ep[k]) for k in ("x1", "y1", "x2", "y2"))


@pytest.mark.allow_console_errors
def test_t2_e2_05_orphaned_connector_in_imported_json(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d"))
    bad_doc = make_doc(
        [make_box("a", "A", 0, 0)],
        [make_connector("orphan", "a", "missing-id")],
        mode="2d",
    )
    app.import_doc(bad_doc)
    assert not app.errors["pageerror"]
    # Either sanitized (orphan dropped) or rejected (previous doc kept)
    doc = app.export_doc(validate=False)
    for c in doc.get("connectors", {}).values():
        assert c["sourceId"] in doc["boxes"] and c["targetId"] in doc["boxes"]


# ---------------------------------------------------------------------------
# E3 Boundaries (T2-E3-01 .. T2-E3-05)
# ---------------------------------------------------------------------------


def test_t2_e3_01_extreme_zoom_clamping_2d(app: AppDriver) -> None:
    app.import_doc(make_doc([make_box("a", "Clamp", 0, 0)], [], mode="2d"))
    app.fit()
    app.zoom_2d(-250, steps=20)
    r_max = app.box_2d("a").bounding_box()
    assert r_max is not None and math.isfinite(r_max["width"]) and r_max["width"] > 0

    app.zoom_2d(250, steps=40)
    r_min = app.box_2d("a").bounding_box()
    assert r_min is not None and math.isfinite(r_min["width"]) and r_min["width"] > 0


def test_t2_e3_02_fit_empty_2d_canvas_noop(app: AppDriver) -> None:
    app.fit()
    assert app.boxes_2d().count() == 0
    assert app.mode() == "2d"


def test_t2_e3_03_fit_single_minimum_size_box_far_coords(app: AppDriver) -> None:
    app.import_doc(make_doc([make_box("min", "M", 9999, -9999, width=40, height=32)], [], mode="2d"))
    app.fit()
    cbox = app.by_testid(Selectors.CANVAS_2D).bounding_box()
    r = app.box_2d("min").bounding_box()
    assert cbox is not None and r is not None
    cx = r["x"] + r["width"] / 2.0
    cy = r["y"] + r["height"] / 2.0
    assert cbox["x"] <= cx <= cbox["x"] + cbox["width"]
    assert cbox["y"] <= cy <= cbox["y"] + cbox["height"]


def test_t2_e3_04_pan_zoom_preserves_box_creation_accuracy(app: AppDriver) -> None:
    app.import_doc(make_doc([make_box("anchor", "Anchor", 0, 0)], [], mode="2d"))
    app.pan_2d(180, 120)
    app.zoom_2d(-200, steps=2)
    bid = app.create_box_2d(420, 320)
    r = app.box_2d(bid).bounding_box()
    cbox = app.by_testid(Selectors.CANVAS_2D).bounding_box()
    assert r is not None and cbox is not None
    click_x, click_y = cbox["x"] + 420, cbox["y"] + 320
    assert abs((r["x"] + r["width"] / 2.0) - click_x) < r["width"] + 40
    assert abs((r["y"] + r["height"] / 2.0) - click_y) < r["height"] + 40


def test_t2_e3_05_window_resize_reflows_2d_viewport(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d", connected=True))
    app.page.set_viewport_size({"width": 800, "height": 600})
    app.fit()
    cbox_small = app.by_testid(Selectors.CANVAS_2D).bounding_box()
    assert cbox_small is not None and cbox_small["width"] > 200 and cbox_small["height"] > 200
    app.page.set_viewport_size({"width": 1440, "height": 900})
    app.wait_frames(2)


# ---------------------------------------------------------------------------
# E4 Boundaries (T2-E4-01 .. T2-E4-05)
# ---------------------------------------------------------------------------


def test_t2_e4_01_fit_empty_3d_canvas_noop(app: AppDriver) -> None:
    app.switch_to_3d()
    app.fit()
    app.assert_webgl_active()


def test_t2_e4_02_rapid_orbit_and_zoom_stress_3d(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=180, mode="3d", connected=True))
    for i in range(10):
        app.orbit_3d(40 if i % 2 == 0 else -40, 25)
        app.zoom_3d(-120 if i % 2 == 0 else 120, steps=1)
    app.assert_webgl_active()


def test_t2_e4_03_repeated_2d_3d_mode_toggling_10_cycles(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-220, ay=0, az=0, bx=220, by=0, bz=0, mode="2d", connected=True)
    app.import_doc(doc_in)
    for _ in range(5):
        app.switch_to_3d()
        app.switch_to_2d(expect_blocked=False)
    doc_out = app.export_doc()
    assert doc_out["mode"] == "2d"
    assert set(doc_out["boxes"].keys()) == {"box-a", "box-b"}
    assert set(doc_out["connectors"].keys()) == {"conn-ab"}


def test_t2_e4_04_3d_viewport_resize(app: AppDriver) -> None:
    app.import_doc(pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=120, mode="3d"))
    app.page.set_viewport_size({"width": 900, "height": 650})
    app.wait_frames(3)
    info = app.assert_webgl_active()
    assert info["width"] > 0 and info["height"] > 0
    app.page.set_viewport_size({"width": 1440, "height": 900})


def test_t2_e4_05_extreme_z_depth_spread_3d(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("near", "Near", -200, 0, z=-4000),
            make_box("far", "Far", 200, 0, z=4000),
        ],
        [make_connector("c1", "near", "far")],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.fit()
    app.assert_webgl_active()
    doc_out = app.export_doc()
    assert doc_out["boxes"]["near"]["z"] == -4000
    assert doc_out["boxes"]["far"]["z"] == 4000


# ---------------------------------------------------------------------------
# E5 Boundaries (T2-E5-01 .. T2-E5-06)
# ---------------------------------------------------------------------------


def test_t2_e5_01_3d_size_and_depth_clamping(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "Clamp3D", 0, 0, z=20, width=100, height=60, depth=16)], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("n1", doc=doc_in)
    app.set_inspector(w=5, h=5)
    doc_out = app.export_doc()
    b = doc_out["boxes"]["n1"]
    assert b["width"] >= 40 and b["height"] >= 32 and b["depth"] >= 4
    assert not app.errors["console"] and not app.errors["pageerror"]

    # Sub-minimum depth JSON import must either be rejected (preserving valid doc_out) or clamped >= 4
    bad_depth_doc = make_doc([make_box("n1", "BadDepth", 0, 0, z=20, width=100, height=60, depth=0.5)], [], mode="3d")
    app.import_doc(bad_depth_doc, filename="bad_depth_3d.json")
    assert not app.errors["pageerror"]
    app.errors["console"].clear()
    doc_after_bad = app.export_doc()
    assert "n1" in doc_after_bad["boxes"]
    assert doc_after_bad["boxes"]["n1"]["depth"] >= 4
    assert doc_after_bad["boxes"]["n1"]["width"] >= 40
    assert doc_after_bad["boxes"]["n1"]["height"] >= 32


def test_t2_e5_02_3d_special_characters_and_newlines_text(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "Init", 0, 0, z=40)], [], mode="3d")
    app.import_doc(doc_in)
    special_multiline = 'Line 1\nLine 2 "quoted" & €'
    app.select_box_3d("n1", doc=doc_in)
    tag = app.by_testid(Selectors.INSPECTOR_TEXT).evaluate("el => el.tagName.toLowerCase()")
    if tag == "textarea":
        app.set_inspector(text=special_multiline)
        app.assert_webgl_active()
        assert app.export_doc()["boxes"]["n1"]["text"] == special_multiline
    else:
        single_line = 'Line 1 / Line 2 "quoted" & €'
        app.set_inspector(text=single_line)
        app.assert_webgl_active()
        assert app.export_doc()["boxes"]["n1"]["text"] == single_line

        multiline_doc = make_doc([make_box("n1", special_multiline, 0, 0, z=40)], [], mode="3d")
        app.import_doc(multiline_doc, filename="multiline_3d.json")
        app.assert_webgl_active()
        assert app.export_doc()["boxes"]["n1"]["text"] == special_multiline


def test_t2_e5_03_3d_cascading_delete_removes_connectors(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("hub", "Hub", 0, 0, z=100),
            make_box("a", "A", -240, 120, z=0),
            make_box("b", "B", 240, 120, z=0),
            make_box("c", "C", 0, -220, z=200),
        ],
        [
            make_connector("c1", "hub", "a"),
            make_connector("c2", "b", "hub"),
            make_connector("c3", "hub", "c"),
            make_connector("c4", "a", "b"),
        ],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.select_box_3d("hub", doc=doc_in)
    app.delete_selected()
    doc_out = app.export_doc()
    assert set(doc_out["boxes"].keys()) == {"a", "b", "c"}
    assert set(doc_out["connectors"].keys()) == {"c4"}


def test_t2_e5_04_3d_inspector_negative_zero_positive_z(app: AppDriver) -> None:
    doc_in = make_doc([make_box("n1", "ZBox", 0, 0, z=10)], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("n1", doc=doc_in)
    for z_val in (-500, 0, 500):
        app.set_inspector(z=z_val)
        assert app.export_doc()["boxes"]["n1"]["z"] == z_val


def test_t2_e5_05_multiple_boxes_coincident_xyz_in_3d(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("dup-1", "First", 0, 0, z=0),
            make_box("dup-2", "Second", 0, 0, z=0),
        ],
        [],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.assert_webgl_active()
    doc_out = app.export_doc()
    assert set(doc_out["boxes"].keys()) == {"dup-1", "dup-2"}


@pytest.mark.parametrize("shape", ALL_SHAPES)
def test_t2_e5_06_edit_3d_box_across_all_shapes(app: AppDriver, shape: str) -> None:
    doc_in = make_doc([make_box("s1", "Shape3D", 0, 0, z=40)], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("s1", doc=doc_in)
    app.set_inspector(shape=shape)
    app.assert_webgl_active()
    assert app.export_doc()["boxes"]["s1"]["shape"] == shape


# ---------------------------------------------------------------------------
# E6 Boundaries (T2-E6-01 .. T2-E6-05)
# ---------------------------------------------------------------------------


def test_t2_e6_01_pure_z_axis_3d_connector(app: AppDriver) -> None:
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=0, by=0, bz=200, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.assert_webgl_active()
    assert len(app.export_doc()["connectors"]) == 1


def test_t2_e6_02_coincident_xyz_3d_connector_zero_distance_guard(app: AppDriver) -> None:
    doc_in = pair_doc(ax=100, ay=100, az=50, bx=100, by=100, bz=50, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.assert_webgl_active()
    assert len(app.export_doc()["connectors"]) == 1


def test_t2_e6_03_3d_connector_empty_vs_long_label(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-220, ay=0, az=0, bx=220, by=0, bz=120, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.select_connector_3d("conn-ab", doc=doc_in)
    app.set_connector_inspector(label="")
    assert app.export_doc()["connectors"]["conn-ab"]["label"] == ""
    long_label = "L" * 120
    app.set_connector_inspector(label=long_label)
    app.assert_webgl_active()
    assert app.export_doc()["connectors"]["conn-ab"]["label"] == long_label


def test_t2_e6_04_3d_connector_large_diagonal_orthogonal_and_straight(app: AppDriver) -> None:
    doc_in = make_doc(
        [make_box("a", "A", -1000, -750, -400), make_box("b", "B", 1000, 750, 400)],
        [
            make_connector("c-orth", "a", "b", routing="orthogonal"),
            make_connector("c-str", "b", "a", routing="straight"),
        ],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.assert_webgl_active()
    assert len(app.export_doc()["connectors"]) == 2


def test_t2_e6_05_delete_target_box_of_3d_connector(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-220, ay=0, az=0, bx=220, by=0, bz=100, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.select_box_3d("box-b", doc=doc_in)
    app.delete_selected()
    app.assert_webgl_active()
    doc_out = app.export_doc()
    assert set(doc_out["boxes"].keys()) == {"box-a"}
    assert doc_out["connectors"] == {}


# ---------------------------------------------------------------------------
# E7 Boundaries (T2-E7-01 .. T2-E7-05)
# ---------------------------------------------------------------------------


def test_t2_e7_01_empty_2d_map_to_3d(app: AppDriver) -> None:
    app.switch_to_3d()
    doc = app.export_doc()
    assert doc["mode"] == "3d"
    assert doc["boxes"] == {}


def test_t2_e7_02_single_box_2d_to_3d(app: AppDriver) -> None:
    doc_in = make_doc([make_box("solo", "Solo", -320, 440)], [], mode="2d")
    app.import_doc(doc_in)
    app.switch_to_3d()
    doc_out = app.export_doc()
    assert_boxes_coplanar(doc_out, plane="xy", plane_offset=doc_out["planeOffset"])
    assert doc_out["boxes"]["solo"]["x"] == -320
    assert doc_out["boxes"]["solo"]["y"] == 440


def test_t2_e7_03_overlapping_2d_boxes_allowed_in_2d_to_3d(app: AppDriver) -> None:
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=20, by=10, bz=0, mode="2d")
    app.import_doc(doc_in)
    app.switch_to_3d()
    doc_out = app.export_doc()
    assert doc_out["mode"] == "3d"
    assert_boxes_coplanar(doc_out, plane="xy")


def test_t2_e7_04_2d_to_3d_nonzero_plane_offset(app: AppDriver) -> None:
    doc_in = make_doc(
        [make_box("a", "A", -180, 0, z=0), make_box("b", "B", 180, 0, z=0)],
        [],
        mode="2d",
        active_plane="xy",
        plane_offset=120.0,
    )
    app.import_doc(doc_in)
    app.switch_to_3d()
    doc_out = app.export_doc()
    assert_boxes_coplanar(doc_out, plane="xy", plane_offset=120.0)


@pytest.mark.parametrize("plane", ["xy", "xz", "yz"])
def test_t2_e7_05_2d_to_3d_negative_large_coords_all_planes(app: AppDriver, plane: str) -> None:
    doc_in = make_doc(
        [
            make_box("a", "A", -4000, 3000, 0),
            make_box("b", "B", 4000, -3000, 0),
        ],
        [make_connector("c1", "a", "b")],
        mode="2d",
        active_plane=plane,
    )
    app.import_doc(doc_in)
    doc_before = app.export_doc()
    app.select_plane(plane)
    app.switch_to_3d()
    doc_after = app.export_doc()
    assert_boxes_coplanar(doc_after, plane=plane, plane_offset=doc_after["planeOffset"])
    assert_relative_layout_preserved(doc_before, doc_after, plane=plane)


# ---------------------------------------------------------------------------
# E8 Boundaries (T2-E8-01 .. T2-E8-06)
# ---------------------------------------------------------------------------


def test_t2_e8_01_empty_3d_map_to_2d(app: AppDriver) -> None:
    app.switch_to_3d()
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    assert app.export_doc()["boxes"] == {}


def test_t2_e8_02_flush_edge_touching_x_passes(app: AppDriver) -> None:
    # dx == (160 + 160)/2 = 160 -> overlapX == 0 <= 1e-6 -> passes
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=160, by=0, bz=150, w=160, h=72, mode="3d")
    assert collision_pair_ids(doc_in, "xy") == set()
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"


def test_t2_e8_03_flush_edge_touching_y_passes(app: AppDriver) -> None:
    # dy == (72 + 72)/2 = 72 -> overlapY == 0 <= 1e-6 -> passes
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=0, by=72, bz=150, w=160, h=72, mode="3d")
    assert collision_pair_ids(doc_in, "xy") == set()
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"


def test_t2_e8_04_sub_epsilon_overlap_passes(app: AppDriver) -> None:
    # overlapX == 5e-7 <= 1e-6 -> passes
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=160 - 5e-7, by=0, bz=150, w=160, h=72, mode="3d")
    assert collision_pair_ids(doc_in, "xy") == set()
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"


@pytest.mark.parametrize("plane", ["xz", "yz"])
def test_t2_e8_05_coincident_xy_separated_in_z_passes_on_xz_yz(app: AppDriver, plane: str) -> None:
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=0, by=0, bz=200, w=160, h=72, mode="3d", plane=plane)
    assert collision_pair_ids(doc_in, plane) == set()
    app.import_doc(doc_in)
    app.select_plane(plane)
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    doc_out = app.export_doc()
    assert_boxes_coplanar(doc_out, plane=plane, plane_offset=doc_out["planeOffset"])


def test_t2_e8_06_negative_large_coords_3d_to_2d_squash(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-5000, ay=-3000, az=-500, bx=5000, by=3000, bz=500, mode="3d")
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=False)
    doc_out = app.export_doc()
    assert_boxes_coplanar(doc_out, plane="xy", plane_offset=doc_out["planeOffset"])
    assert doc_out["boxes"]["box-a"]["x"] == -5000 and doc_out["boxes"]["box-a"]["y"] == -3000
    assert doc_out["boxes"]["box-b"]["x"] == 5000 and doc_out["boxes"]["box-b"]["y"] == 3000


# ---------------------------------------------------------------------------
# E9 Boundaries (T2-E9-01 .. T2-E9-06)
# ---------------------------------------------------------------------------


def test_t2_e9_01_1px_overlap_blocks_conversion(app: AppDriver) -> None:
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=159, by=0, bz=150, w=160, h=72, mode="3d")
    assert collision_pair_ids(doc_in, "xy") == {("box-a", "box-b")}
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()
    assert app.export_doc() == doc_in


def test_t2_e9_02_just_above_epsilon_overlap_blocks_conversion(app: AppDriver) -> None:
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=159.999, by=0, bz=150, w=160, h=72, mode="3d")
    assert collision_pair_ids(doc_in, "xy") == {("box-a", "box-b")}
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=True)


def test_t2_e9_03_coincident_xy_different_z_blocks_xy_squash(app: AppDriver) -> None:
    doc_in = pair_doc(ax=100, ay=100, az=0, bx=100, by=100, bz=250, mode="3d")
    app.import_doc(doc_in)
    before = app.export_doc()
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()
    assert app.export_doc() == before


def test_t2_e9_04_multiple_simultaneous_colliding_pairs_all_reported(app: AppDriver) -> None:
    doc_in = multi_pair_colliding_doc()
    assert len(collision_pair_ids(doc_in, "xy")) == 3
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=True)
    details = app.collision_list_text()
    for name in ("Alpha", "Beta", "Gamma"):
        assert name in details
    # Expect at least 3 collision lines/items (A-B, B-C, A-C)
    item_count = app.by_testid(Selectors.COLLISION_LIST).locator("li, tr, [data-collision-item]").count()
    if item_count > 0:
        assert item_count >= 3
    else:
        assert len([line for line in details.splitlines() if line.strip()]) >= 3


def test_t2_e9_05_collision_uses_resized_box_dimensions(app: AppDriver) -> None:
    # dx=200 is non-overlapping at default width=160, but collides when resized to w=250
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=200, by=0, bz=140, w=160, h=72, mode="3d")
    app.import_doc(doc_in)
    for bid in ("box-a", "box-b"):
        app.select_box_3d(bid, doc=doc_in)
        app.set_inspector(w=250)
    app.switch_to_2d(expect_blocked=True)


@pytest.mark.parametrize("plane", ["xz", "yz"])
def test_t2_e9_06_plane_specific_collision_xz_and_yz(app: AppDriver, plane: str) -> None:
    if plane == "xz":
        # Separated in Y (non-colliding in XY), overlapping in (X, Z)
        doc_in = pair_doc(ax=0, ay=0, az=0, bx=40, by=300, bz=20, w=160, h=72, mode="3d", plane="xz")
    else:
        # Separated in X (non-colliding in XY), overlapping in (Z, Y)
        doc_in = pair_doc(ax=0, ay=0, az=0, bx=400, by=20, bz=40, w=160, h=72, mode="3d", plane="yz")
    assert collision_pair_ids(doc_in, plane) == {("box-a", "box-b")}
    app.import_doc(doc_in)
    before = app.export_doc()
    app.select_plane(plane)
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()
    assert app.export_doc() == before


# ---------------------------------------------------------------------------
# E10 Boundaries (T2-E10-01 .. T2-E10-05)
# ---------------------------------------------------------------------------


@pytest.mark.allow_console_errors
@pytest.mark.parametrize("bad_raw", malformed_json_payloads())
def test_t2_e10_01_malformed_json_rejected_gracefully(app: AppDriver, bad_raw: str) -> None:
    baseline = pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d")
    app.import_doc(baseline)
    app.import_raw_text(bad_raw)
    assert not app.errors["pageerror"], f"Uncaught pageerror on malformed JSON: {app.errors['pageerror']}"
    assert app.export_doc()["boxes"] == baseline["boxes"]


@pytest.mark.allow_console_errors
@pytest.mark.parametrize("bad_doc", invalid_schema_payloads())
def test_t2_e10_02_invalid_schema_version_or_missing_fields_rejected(app: AppDriver, bad_doc: dict) -> None:
    baseline = pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d")
    app.import_doc(baseline)
    app.import_doc(bad_doc, filename="invalid_schema.json")
    assert not app.errors["pageerror"]
    assert app.export_doc()["boxes"] == baseline["boxes"]


@pytest.mark.allow_console_errors
def test_t2_e10_03_corrupt_localstorage_boots_cleanly(app: AppDriver) -> None:
    app.page.evaluate(
        """() => {
            for (let i = 0; i < window.localStorage.length; i++) {
                const k = window.localStorage.key(i);
                window.localStorage.setItem(k, '{corrupt-json');
            }
            window.localStorage.setItem('mappa3d_doc', '{corrupt-json');
            window.localStorage.setItem('mappa3d_state', 'not-json');
        }"""
    )
    app.reload()
    assert not app.errors["pageerror"]
    assert app.mode() in ("2d", "3d")
    doc = app.export_doc()
    assert doc["version"] == 2


def test_t2_e10_04_json_roundtrip_idempotency(app: AppDriver) -> None:
    doc_in = sample_themis1_2d()
    doc_in["mode"] = "3d"
    doc_in["boxes"]["node_bistro_terms"]["z"] = 120
    app.import_doc(doc_in)
    export_1 = app.export_doc()
    app.import_doc(export_1, filename="roundtrip.json")
    export_2 = app.export_doc()
    assert export_2 == export_1


def test_t2_e10_05_switching_samples_replaces_state_cleanly(app: AppDriver) -> None:
    s1 = sample_screenshot_2d()
    s2 = sample_themis1_2d()
    app.import_doc(s1)
    assert len(app.export_doc()["boxes"]) == len(s1["boxes"])
    app.import_doc(s2)
    doc_2 = app.export_doc()
    assert set(doc_2["boxes"].keys()) == set(s2["boxes"].keys())
    assert set(doc_2["connectors"].keys()) == set(s2["connectors"].keys())


# ---------------------------------------------------------------------------
# E11 Boundaries (T2-E11-01 .. T2-E11-05)
# ---------------------------------------------------------------------------


def test_t2_e11_01_undo_on_empty_and_redo_cleared_by_new_edit(app: AppDriver) -> None:
    expect(app.by_testid(Selectors.BTN_UNDO)).to_be_disabled()
    app.page.keyboard.press("Control+z")
    app.wait_frames(2)
    assert app.boxes_2d().count() == 0
    b1 = app.create_box_2d(300, 300)
    app.undo()
    assert app.boxes_2d().count() == 0
    b2 = app.create_box_2d(480, 320)
    expect(app.by_testid(Selectors.BTN_REDO)).to_be_disabled()
    app.page.keyboard.press("Control+y")
    app.wait_frames(2)
    assert app.boxes_2d().count() == 1
    doc = app.export_doc()
    assert set(doc["boxes"].keys()) == {b2}
    assert b1 != b2 or len(doc["boxes"]) == 1


def test_t2_e11_02_blocked_3d_to_2d_leaves_undo_stack_untouched(app: AppDriver) -> None:
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=40, by=10, bz=0, mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("box-b", doc=doc_in)
    app.set_inspector(z=150)
    assert app.export_doc()["boxes"]["box-b"]["z"] == 150

    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()
    app.undo()
    assert app.export_doc()["boxes"]["box-b"]["z"] == 0


def test_t2_e11_03_repeated_blocked_squashes_do_not_corrupt_history(app: AppDriver) -> None:
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=40, by=10, bz=0, mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("box-b", doc=doc_in)
    app.set_inspector(z=180)
    for _ in range(3):
        app.switch_to_2d(expect_blocked=True)
        app.dismiss_collision_modal()
    app.undo()
    assert app.export_doc()["boxes"]["box-b"]["z"] == 0


def test_t2_e11_04_undo_redo_cascading_delete_restores_box_and_connectors(app: AppDriver) -> None:
    doc_in = make_doc(
        [
            make_box("a", "A", -240, 0),
            make_box("b", "B", 0, 0),
            make_box("c", "C", 240, 100),
            make_box("d", "D", 240, -100),
        ],
        [
            make_connector("c1", "a", "b"),
            make_connector("c2", "b", "c"),
            make_connector("c3", "b", "d"),
        ],
        mode="2d",
    )
    app.import_doc(doc_in)
    app.select_box_2d("b")
    app.delete_selected()
    assert len(app.export_doc()["connectors"]) == 0

    app.undo()
    restored = app.export_doc()
    assert set(restored["boxes"].keys()) == {"a", "b", "c", "d"}
    assert set(restored["connectors"].keys()) == {"c1", "c2", "c3"}

    app.redo()
    redone = app.export_doc()
    assert "b" not in redone["boxes"]
    assert redone["connectors"] == {}


def test_t2_e11_05_history_across_multistep_2d_3d_chain(app: AppDriver) -> None:
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=0, mode="2d", connected=True)
    app.import_doc(doc_in)
    # Step 1: edit text in 2D
    app.select_box_2d("box-a")
    app.set_inspector(text="Step1")
    # Step 2: 2D -> 3D
    app.switch_to_3d()
    # Step 3: edit Z in 3D
    app.select_box_3d("box-b", doc=doc_in)
    app.set_inspector(z=160)
    # Step 4: 3D -> 2D squash
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"

    app.undo()  # reverts squash -> 3d, box-b z=160
    assert app.mode() == "3d"
    assert app.export_doc()["boxes"]["box-b"]["z"] == 160

    app.undo()  # reverts z -> 0
    assert app.export_doc()["boxes"]["box-b"]["z"] == 0

    app.undo()  # reverts 2D->3D -> 2d
    assert app.mode() == "2d"

    app.undo()  # reverts text
    assert app.export_doc()["boxes"]["box-a"]["text"] == "Box A"

    for _ in range(4):
        app.redo()
    final_doc = app.export_doc()
    assert final_doc["mode"] == "2d"
    assert final_doc["boxes"]["box-a"]["text"] == "Step1"
