from __future__ import annotations

import math

import pytest
from playwright.sync_api import expect

from fixtures_data import (
    make_box,
    make_connector,
    make_doc,
    pair_doc,
    sample_themis1_2d,
)
from helpers import (
    AppDriver,
    Selectors,
    assert_boxes_coplanar,
)

pytestmark = pytest.mark.tier3


def test_t3_01_2d_move_to_3d_move_xy_z_to_2d_squash(app: AppDriver) -> None:
    """T3-01: 2D Move -> 2D->3D -> 3D Move (XY+Z) -> 3D->2D Squash with connector linkage."""
    b1 = app.create_box_2d(240, 260)
    b2 = app.create_box_2d(540, 260)
    app.connect_boxes_2d(b1, b2)
    app.drag_box_2d(b2, 80, 60)

    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert_boxes_coplanar(doc_3d, plane="xy")
    assert len(doc_3d["connectors"]) == 1

    app.select_box_3d(b2, doc=doc_3d)
    app.set_inspector(x=320, y=-120, z=180)
    assert app.export_doc()["boxes"][b2]["z"] == 180

    app.switch_to_2d(expect_blocked=False)
    doc_2d = app.export_doc()
    assert_boxes_coplanar(doc_2d, plane="xy", plane_offset=doc_2d["planeOffset"])
    assert len(doc_2d["connectors"]) == 1
    cid = next(iter(doc_2d["connectors"].keys()))
    ep = app.get_connector_endpoints_2d(cid)
    assert ep is not None and all(math.isfinite(ep[k]) for k in ("x1", "y1", "x2", "y2"))


def test_t3_02_colliding_3d_blocked_resolve_via_inspector_retry_squash(app: AppDriver) -> None:
    """T3-02: Colliding 3D -> Blocked -> Resolve via Inspector -> Retry Squash."""
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=40, by=10, bz=160, mode="3d", connected=True)
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()

    app.select_box_3d("box-b", doc=doc_in)
    app.set_inspector(x=240)
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    assert_boxes_coplanar(app.export_doc(), plane="xy")


def test_t3_03_colliding_3d_blocked_resolve_via_canvas_drag_retry_squash(app: AppDriver) -> None:
    """T3-03: Colliding 3D -> Blocked -> Resolve via 3D Canvas Drag -> Retry Squash."""
    doc_in = pair_doc(ax=-40, ay=0, az=0, bx=20, by=0, bz=160, mode="3d")
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()

    app.drag_box_3d("box-b", 260, -320, doc=doc_in)
    after = app.export_doc()
    assert abs(after["boxes"]["box-b"]["x"] - doc_in["boxes"]["box-b"]["x"]) > 40
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"


def test_t3_04_undo_redo_across_2d_3d_mode_switches(app: AppDriver) -> None:
    """T3-04: Undo/Redo across 2D <-> 3D mode switches."""
    doc_in = pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=0, mode="2d")
    app.import_doc(doc_in)
    app.select_box_2d("box-a")
    app.set_inspector(text="Edited2D")
    app.switch_to_3d()
    app.select_box_3d("box-b", doc=doc_in)
    app.set_inspector(z=220)
    app.switch_to_2d(expect_blocked=False)

    app.undo()
    assert app.mode() == "3d"
    assert app.export_doc()["boxes"]["box-b"]["z"] == 220
    app.undo()
    assert app.export_doc()["boxes"]["box-b"]["z"] == 0
    app.undo()
    assert app.mode() == "2d"

    app.redo()
    app.redo()
    app.redo()
    assert app.mode() == "2d"
    assert app.export_doc()["boxes"]["box-a"]["text"] == "Edited2D"


def test_t3_05_undo_untouched_after_blocked_squash(app: AppDriver) -> None:
    """T3-05: Undo/Redo untouched after blocked squash."""
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=30, by=10, bz=0, mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("box-b", doc=doc_in)
    app.set_inspector(z=210)
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()
    app.undo()
    assert app.export_doc()["boxes"]["box-b"]["z"] == 0


def test_t3_06_inline_edit_and_resize_across_mode_transitions(app: AppDriver) -> None:
    """T3-06: Inline text edit & resize after mode transitions."""
    bid = app.create_box_2d(400, 300)
    app.edit_box_text_2d(bid, "Stage 2D")
    app.select_box_2d(bid)
    app.set_inspector(w=210, h=90)

    app.switch_to_3d()
    doc_3d = app.export_doc()
    app.select_box_3d(bid, doc=doc_3d)
    app.set_inspector(text="Stage 3D", w=260, h=110)

    app.switch_to_2d(expect_blocked=False)
    expect(app.box_2d(bid)).to_contain_text("Stage 3D")
    doc_2d = app.export_doc()
    assert doc_2d["boxes"][bid]["width"] == 260
    assert doc_2d["boxes"][bid]["height"] == 110


def test_t3_07_projection_plane_switching_xy_xz_yz(app: AppDriver) -> None:
    """T3-07: Projection plane switching (xy blocked -> xz pass -> undo -> yz pass)."""
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=0, by=0, bz=200, w=160, h=72, mode="3d")
    app.import_doc(doc_in)

    app.select_plane("xy")
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()

    app.select_plane("xz")
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"

    app.undo()
    assert app.mode() == "3d"

    app.select_plane("yz")
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"


def test_t3_08_sample_load_modify_export_reload_import_roundtrip(app: AppDriver) -> None:
    """T3-08: Sample map load + modification + JSON export/import roundtrip."""
    app.import_doc(sample_themis1_2d())
    app.switch_to_3d()
    doc_3d = app.export_doc()
    app.select_box_3d("node_bistro_terms", doc=doc_3d)
    app.set_inspector(z=190)
    exported = app.export_doc()
    assert exported["boxes"]["node_bistro_terms"]["z"] == 190

    app.goto(clear_storage=True)
    app.import_doc(exported, filename="themis1_modified.json")
    assert app.mode() == "3d"
    reloaded = app.export_doc()
    assert reloaded["boxes"]["node_bistro_terms"]["z"] == 190
    assert reloaded["connectors"] == exported["connectors"]


def test_t3_09_2d_connector_to_3d_edit_to_2d_squash(app: AppDriver) -> None:
    """T3-09: 2D connector creation -> 2D->3D -> 3D style/label edit -> 3D->2D."""
    app.import_doc(pair_doc(ax=-200, ay=0, az=0, bx=200, by=0, bz=0, mode="2d", connected=False))
    app.fit()
    cid = app.connect_boxes_2d("box-a", "box-b") or next(iter(app.export_doc()["connectors"].keys()))
    app.switch_to_3d()
    doc_3d = app.export_doc()
    app.select_connector_3d(cid, doc=doc_3d)
    app.set_connector_inspector(label="cross-mode", style="dotted")

    app.switch_to_2d(expect_blocked=False)
    expect(app.by_testid(Selectors.CANVAS_2D)).to_contain_text("cross-mode")
    doc_2d = app.export_doc()
    assert doc_2d["connectors"][cid]["style"] == "dotted"
    assert doc_2d["connectors"][cid]["label"] == "cross-mode"


def test_t3_10_cascading_delete_3d_squash_and_undo_back(app: AppDriver) -> None:
    """T3-10: Cascading delete in 3D -> 3D->2D squash -> Undo back to 3D."""
    doc_in = make_doc(
        [
            make_box("a", "A", -240, 0, z=0),
            make_box("b", "B", 0, 0, z=100),
            make_box("c", "C", 240, 0, z=200),
        ],
        [make_connector("c1", "a", "b"), make_connector("c2", "b", "c")],
        mode="3d",
    )
    app.import_doc(doc_in)
    app.select_box_3d("b", doc=doc_in)
    app.delete_selected()
    assert len(app.export_doc()["connectors"]) == 0

    app.switch_to_2d(expect_blocked=False)
    app.undo()  # undo squash
    app.undo()  # undo delete
    restored = app.export_doc()
    assert restored["mode"] == "3d"
    assert set(restored["boxes"].keys()) == {"a", "b", "c"}
    assert set(restored["connectors"].keys()) == {"c1", "c2"}


def test_t3_11_2d_pan_zoom_to_3d_fit_preset_back_to_2d_fit(app: AppDriver) -> None:
    """T3-11: 2D pan/zoom + 2D->3D + 3D btn-fit + camera preset + 2D btn-fit."""
    app.import_doc(pair_doc(ax=-300, ay=-150, az=0, bx=300, by=150, bz=0, mode="2d", connected=True))
    app.pan_2d(200, 120)
    app.zoom_2d(-200, steps=2)
    app.switch_to_3d()
    app.fit()
    assert app.click_camera_preset("iso"), "Camera preset 'iso' control not found"
    app.assert_webgl_active()
    app.switch_to_2d(expect_blocked=False)
    app.fit()
    cbox = app.by_testid(Selectors.CANVAS_2D).bounding_box()
    assert cbox is not None
    for bid in ("box-a", "box-b"):
        r = app.box_2d(bid).bounding_box()
        assert r is not None
        assert cbox["x"] <= r["x"] + r["width"] / 2.0 <= cbox["x"] + cbox["width"]


def test_t3_12_colliding_3d_resolve_by_shrinking_size_retry_squash(app: AppDriver) -> None:
    """T3-12: Colliding 3D -> Resolve by shrinking box size -> Retry Squash."""
    # dx=140, default w=160 -> overlapX=20 -> blocked. Shrinking both w=120 -> 60+60=120 < 140 -> passes!
    doc_in = pair_doc(ax=0, ay=0, az=0, bx=140, by=0, bz=140, w=160, h=72, mode="3d")
    app.import_doc(doc_in)
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()

    for bid in ("box-a", "box-b"):
        app.select_box_3d(bid, doc=doc_in)
        app.set_inspector(w=120)
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"


def test_t3_13_nonzero_plane_offset_2d_to_3d_add_box_and_squash(app: AppDriver) -> None:
    """T3-13: Non-zero planeOffset 2D->3D + add box in 3D + squash."""
    doc_in = make_doc([make_box("a", "A", -220, 0, z=0)], [], mode="2d", active_plane="xy", plane_offset=50.0)
    app.import_doc(doc_in)
    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert_boxes_coplanar(doc_3d, plane="xy", plane_offset=50.0)

    app.create_box_3d(520, 320)
    doc_after_create = app.export_doc()
    new_id = next(bid for bid in doc_after_create["boxes"] if bid != "a")
    app.select_box_3d(new_id, doc=doc_after_create)
    app.set_inspector(x=240, y=0, z=200)
    app.switch_to_2d(expect_blocked=False)
    doc_2d = app.export_doc()
    assert_boxes_coplanar(doc_2d, plane="xy", plane_offset=doc_2d["planeOffset"])


def test_t3_14_localstorage_persistence_across_2d_to_3d_reload(app: AppDriver) -> None:
    """T3-14: localStorage persistence across 2D->3D transition + reload."""
    bid = app.create_box_2d(400, 300)
    app.edit_box_text_2d(bid, "Persist3D")
    app.switch_to_3d()
    doc_3d = app.export_doc()
    app.select_box_3d(bid, doc=doc_3d)
    app.set_inspector(z=175)

    app.reload()
    assert app.mode() == "3d"
    restored = app.export_doc()
    assert restored["boxes"][bid]["text"] == "Persist3D"
    assert restored["boxes"][bid]["z"] == 175


def test_t3_15_3d_shape_change_move_and_orbit(app: AppDriver) -> None:
    """T3-15: 3D shape change + 3D move + camera orbit."""
    doc_in = make_doc([make_box("n1", "Morph3D", 0, 0, z=40, shape="rounded")], [], mode="3d")
    app.import_doc(doc_in)
    app.select_box_3d("n1", doc=doc_in)
    app.set_inspector(shape="diamond", x=100, z=140)
    app.orbit_3d(90, 45)
    app.set_inspector(shape="cylinder")
    app.assert_webgl_active()
    doc_out = app.export_doc()
    assert doc_out["boxes"]["n1"]["shape"] == "cylinder"
    assert doc_out["boxes"]["n1"]["x"] == 100 and doc_out["boxes"]["n1"]["z"] == 140


def test_t3_16_multi_connector_reanchoring_across_2d_3d_2d_resize(app: AppDriver) -> None:
    """T3-16: Multi-connector re-anchoring across 2D->3D->2D with hub box resize."""
    boxes = [
        make_box("hub", "Hub", 0, 0, width=140, height=64),
        make_box("n", "N", 0, 220),
        make_box("s", "S", 0, -220),
        make_box("e", "E", 280, 0),
        make_box("w", "W", -280, 0),
    ]
    conns = [
        make_connector("cn", "hub", "n"),
        make_connector("cs", "hub", "s"),
        make_connector("ce", "hub", "e"),
        make_connector("cw", "hub", "w"),
    ]
    app.import_doc(make_doc(boxes, conns, mode="2d"))
    app.switch_to_3d()
    doc_3d = app.export_doc()
    app.select_box_3d("hub", doc=doc_3d)
    app.set_inspector(w=220, h=110)

    app.switch_to_2d(expect_blocked=False)
    app.fit()
    hub_rect = app.box_2d("hub").bounding_box()
    assert hub_rect is not None
    for cid in ("cn", "cs", "ce", "cw"):
        ep = app.get_connector_endpoints_2d(cid)
        assert ep is not None
        assert hub_rect["x"] - 14 <= ep["x1"] <= hub_rect["x"] + hub_rect["width"] + 14
        assert hub_rect["y"] - 14 <= ep["y1"] <= hub_rect["y"] + hub_rect["height"] + 14


def test_t3_17_tool_state_resilience_across_mode_switch(app: AppDriver) -> None:
    """T3-17: Select/Add/Connect tool state resilience across mode switch."""
    app.import_doc(pair_doc(ax=-180, ay=0, az=0, bx=180, by=0, bz=0, mode="2d"))
    app.select_tool(Selectors.TOOL_CONNECT)
    app.box_2d("box-a").click()  # Start partial connection without target
    app.switch_to_3d()
    app.switch_to_2d(expect_blocked=False)
    # Must still allow creating a clean connection afterwards with no stuck pending link
    app.connect_boxes_2d("box-a", "box-b")
    assert len(app.export_doc()["connectors"]) == 1


def test_t3_18_colliding_json_import_blocked_export_unchanged_fix_via_reimport(app: AppDriver) -> None:
    """T3-18: Colliding JSON import in 3D -> Blocked -> Export unchanged -> Fix via JSON re-import."""
    colliding = pair_doc(ax=0, ay=0, az=0, bx=50, by=10, bz=160, mode="3d", connected=True)
    app.import_doc(colliding)
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()
    assert app.export_doc() == colliding

    fixed = pair_doc(ax=-220, ay=0, az=0, bx=220, by=0, bz=160, mode="3d", connected=True)
    app.import_doc(fixed, filename="fixed_3d.json")
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    assert len(app.export_doc()["connectors"]) == 1
