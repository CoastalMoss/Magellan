from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures_data import (
    load_workspace_sample_or_fallback,
    make_box,
    make_connector,
    make_doc,
    multi_layer_arch_doc,
    sample_screenshot_2d,
    sample_themis1_2d,
    sample_themis1_3d_noncolliding,
    sample_themis2_2d_noncolliding,
    sample_themis2_3d_colliding,
    two_pair_colliding_doc,
)
from helpers import (
    AppDriver,
    Selectors,
    assert_boxes_coplanar,
    assert_relative_layout_preserved,
    collision_pair_ids,
)

pytestmark = pytest.mark.tier4


def test_t4_01_sample_screenshot_ml_nlp_pipeline_2d_3d_stagger_2d(app: AppDriver) -> None:
    """T4-01: Sample maps/Screenshot 2026-11-27 192700.png 2D -> 3D coplanar -> Z-stagger -> 2D squash."""
    doc_in = load_workspace_sample_or_fallback("screenshot-2d.json", sample_screenshot_2d)
    assert collision_pair_ids(doc_in, "xy") == set(), "Screenshot 2D layout must be non-overlapping"
    app.import_doc(doc_in)
    assert app.mode() == "2d"
    assert app.boxes_2d().count() == len(doc_in["boxes"])
    assert app.connectors_2d().count() == len(doc_in["connectors"])

    doc_2d_before = app.export_doc()
    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert_boxes_coplanar(doc_3d, plane="xy", plane_offset=doc_3d["planeOffset"])
    assert_relative_layout_preserved(doc_2d_before, doc_3d, plane="xy")

    # Elevate circle nodes into a 3D layer at z=120 while keeping XY footprints disjoint
    circle_ids = [bid for bid, b in doc_3d["boxes"].items() if b.get("shape") == "circle"]
    if not circle_ids:
        circle_ids = list(doc_3d["boxes"].keys())[:2]
    for circle_id in circle_ids[:2]:
        app.select_box_3d(circle_id, doc=doc_3d)
        app.set_inspector(z=120)

    app.switch_to_2d(expect_blocked=False)
    doc_2d_after = app.export_doc()
    assert_boxes_coplanar(doc_2d_after, plane="xy", plane_offset=doc_2d_after["planeOffset"])
    assert len(doc_2d_after["connectors"]) == len(doc_in["connectors"])


def test_t4_02_sample_themis1_multilayer_3d_to_2d_squash(app: AppDriver) -> None:
    """T4-02: Sample maps/Themis 1.jpg 2D -> 3D staggered Z layers -> 2D squash."""
    doc_2d_in = load_workspace_sample_or_fallback("themis-1-2d.json", sample_themis1_2d)
    app.import_doc(doc_2d_in)
    app.switch_to_3d()
    assert_boxes_coplanar(app.export_doc(), plane="xy")

    doc_3d_in = load_workspace_sample_or_fallback("themis-1-3d-noncolliding.json", sample_themis1_3d_noncolliding)
    assert collision_pair_ids(doc_3d_in, "xy") == set()
    app.import_doc(doc_3d_in)
    assert app.mode() == "3d"
    app.assert_webgl_active()

    app.switch_to_2d(expect_blocked=False)
    doc_out = app.export_doc()
    assert doc_out["mode"] == "2d"
    assert_boxes_coplanar(doc_out, plane="xy", plane_offset=doc_out["planeOffset"])
    assert len(doc_out["connectors"]) == len(doc_3d_in["connectors"])


def test_t4_03_sample_themis2_colliding_sticky_note_blocks_3d_to_2d(app: AppDriver) -> None:
    """T4-03: Sample maps/Themis 2.jpg colliding variant (yellow sticky note over Sentence ID)."""
    doc_in = load_workspace_sample_or_fallback("themis-2-3d-colliding.json", sample_themis2_3d_colliding)
    expected_pairs = collision_pair_ids(doc_in, "xy")
    assert len(expected_pairs) >= 1, "Expected sticky note / Sentence ID collision in Themis 2 3D variant"

    app.import_doc(doc_in)
    assert app.mode() == "3d"
    snapshot_before = app.export_doc()

    app.switch_to_2d(expect_blocked=True)
    details_norm = " ".join(app.collision_list_text().split())
    assert "Check matching algorithm!" in details_norm
    assert "Sentence ID" in details_norm

    app.dismiss_collision_modal()
    assert app.mode() == "3d"
    snapshot_after = app.export_doc()
    assert snapshot_after == snapshot_before


def test_t4_04_sample_themis2_noncolliding_baseline_and_interactive_resolution(app: AppDriver) -> None:
    """T4-04: Sample maps/Themis 2.jpg non-colliding baseline & interactive overlap resolution."""
    baseline = load_workspace_sample_or_fallback("themis-2-2d.json", sample_themis2_2d_noncolliding)
    app.import_doc(baseline)
    app.switch_to_3d()
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"

    # Now load the colliding 3D variant, observe block, move sticky note clear of Sentence ID, and pass!
    colliding = load_workspace_sample_or_fallback("themis-2-3d-colliding.json", sample_themis2_3d_colliding)
    app.import_doc(colliding)
    app.switch_to_2d(expect_blocked=True)
    app.dismiss_collision_modal()

    sticky_id = next(
        bid
        for bid, b in colliding["boxes"].items()
        if "Check matching algorithm" in " ".join(b.get("text", "").split())
    )
    app.select_box_3d(sticky_id, doc=colliding)
    app.set_inspector(x=-640, y=40)

    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    doc_out = app.export_doc()
    assert_boxes_coplanar(doc_out, plane="xy", plane_offset=doc_out["planeOffset"])
    assert len(doc_out["connectors"]) == len(colliding["connectors"])


def test_t4_05_multilayer_3d_architecture_xy_blocked_vs_xz_pass(app: AppDriver) -> None:
    """T4-05: Multi-layer 3D architecture stack (XY blocked vs XZ squash pass)."""
    arch = multi_layer_arch_doc()
    assert len(collision_pair_ids(arch, "xy")) >= 3
    assert collision_pair_ids(arch, "xz") == set()

    app.import_doc(arch)
    app.select_plane("xy")
    app.switch_to_2d(expect_blocked=True)
    details = app.collision_list_text()
    assert "Web Client" in details and "API Gateway" in details
    app.dismiss_collision_modal()

    app.select_plane("xz")
    app.switch_to_2d(expect_blocked=False)
    doc_out = app.export_doc()
    assert doc_out["mode"] == "2d"
    assert_boxes_coplanar(doc_out, plane="xz", plane_offset=doc_out["planeOffset"])
    assert len(doc_out["connectors"]) == 3


def test_t4_06_from_scratch_miro_authoring_export_and_localstorage_journey(app: AppDriver) -> None:
    """T4-06: From-scratch Miro authoring, mixed shapes, 3D edit, reload & squash."""
    coords = [(200, 180), (460, 180), (720, 180), (330, 380), (590, 380)]
    shapes = ["rounded", "diamond", "circle", "sticky", "cylinder"]
    ids: list[str] = []
    for (ox, oy), shp in zip(coords, shapes):
        bid = app.create_box_2d(ox, oy)
        app.select_box_2d(bid)
        app.set_inspector(text=f"Node-{shp}", shape=shp)
        ids.append(bid)

    for i in range(4):
        app.connect_boxes_2d(ids[i], ids[i + 1])

    app.switch_to_3d()
    doc_3d = app.export_doc()
    assert_boxes_coplanar(doc_3d, plane="xy")
    assert len(doc_3d["connectors"]) == 4

    app.select_box_3d(ids[2], doc=doc_3d)
    app.set_inspector(z=150)

    app.reload()
    assert app.mode() == "3d"
    reloaded = app.export_doc()
    assert len(reloaded["boxes"]) == 5
    assert reloaded["boxes"][ids[2]]["z"] == 150

    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"
    assert len(app.export_doc()["connectors"]) == 4


def test_t4_07_multipair_3d_brainstorming_staged_resolution_and_undo(app: AppDriver) -> None:
    """T4-07: Staged resolution of 2 colliding pairs (A-B then C-D) + undo back to 3D."""
    doc_in = two_pair_colliding_doc()
    assert collision_pair_ids(doc_in, "xy") == {("box-a", "box-b"), ("box-c", "box-d")}
    app.import_doc(doc_in)

    # Attempt 1: both pairs reported
    app.switch_to_2d(expect_blocked=True)
    details_1 = app.collision_list_text()
    for name in ("Node A", "Node B", "Node C", "Node D"):
        assert name in details_1
    app.dismiss_collision_modal()

    # Resolve only A-B
    app.select_box_3d("box-a", doc=doc_in)
    app.set_inspector(x=-380)
    app.switch_to_2d(expect_blocked=True)
    details_2 = app.collision_list_text()
    assert "Node C" in details_2 and "Node D" in details_2
    assert "Node A" not in details_2
    app.dismiss_collision_modal()

    # Resolve C-D
    app.select_box_3d("box-d", doc=app.export_doc())
    app.set_inspector(x=460)
    app.switch_to_2d(expect_blocked=False)
    assert app.mode() == "2d"

    # Undo squash restores 3D Z depths
    app.undo()
    assert app.mode() == "3d"
    doc_restored = app.export_doc()
    assert doc_restored["boxes"]["box-b"]["z"] == 140
    assert doc_restored["boxes"]["box-d"]["z"] == 160


def test_t4_08_cross_plane_architectural_review_presets_and_json_parity(app: AppDriver) -> None:
    """T4-08: Cross-plane architectural review, camera presets & JSON roundtrip parity."""
    doc_in = make_doc(
        [
            make_box("ui", "UI Layer", -250, 120, z=0, shape="rounded"),
            make_box("api", "API Layer", 0, 0, z=160, shape="hexagon"),
            make_box("db", "Storage", 250, -120, z=320, shape="cylinder"),
        ],
        [
            make_connector("c1", "ui", "api", label="REST"),
            make_connector("c2", "api", "db", label="ORM", style="dashed"),
        ],
        mode="3d",
    )
    app.import_doc(doc_in)
    for preset in ("front", "top", "iso"):
        assert app.click_camera_preset(preset), f"Camera preset {preset!r} control not found"
        app.assert_webgl_active()
    app.fit()

    for plane in ("xy", "xz", "yz"):
        app.select_plane(plane)
        app.assert_webgl_active()

    exported = app.export_doc()
    app.import_doc(exported, filename="arch_review.json")
    assert app.export_doc() == exported
