"""Unit tests for Schema v2 snap settings, v1->v2 migration, and src/core/snapping.js."""

from __future__ import annotations

import math

from conftest import eval_js


def test_schema_v2_defaults_and_v1_migration(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const fresh = m.createDocument();
        const custom = m.createDocument({ snap: { grid: false, gridSize: 40 } });
        const updated = m.updateSnapSettings(fresh, { grid: false, guides: true, gridSize: 10 });

        const legacyV1 = {
            version: 1,
            mode: '2d',
            activePlane: 'xy',
            planeOffset: 0,
            boxes: {
                b1: {
                    id: 'b1', text: 'Legacy', x: 10, y: 20, z: 0,
                    width: 120, height: 60, depth: 16, shape: 'rounded',
                    fillColor: '#ffffff', borderColor: '#1a1a1a', textColor: '#1a1a1a', fontSize: 14,
                },
            },
            connectors: {},
        };
        const migrated = m.importDocument(legacyV1);
        const exported = JSON.parse(m.exportDocument(migrated));

        const badCases = [
            () => m.importDocument({ ...fresh, version: 3 }),
            () => m.importDocument({ ...fresh, snap: undefined }),
            () => m.importDocument({ ...fresh, snap: { grid: 'yes', guides: true, gridSize: 20 } }),
            () => m.importDocument({ ...fresh, snap: { grid: true, guides: true, gridSize: 0 } }),
            () => m.importDocument({ ...fresh, snap: { grid: true, guides: true, gridSize: -10 } }),
            () => m.importDocument({ version: 1, mode: '2d' }),
        ];
        const badErrors = badCases.map((fn) => {
            try { fn(); return 'NO_THROW'; } catch (e) { return e.message; }
        });

        return {
            schemaVersion: m.SCHEMA_VERSION,
            freshVersion: fresh.version,
            freshSnap: fresh.snap,
            customSnap: custom.snap,
            updatedSnap: updated.snap,
            freshStillGrid: fresh.snap.grid,
            migratedVersion: migrated.version,
            migratedSnap: migrated.snap,
            exportedVersion: exported.version,
            badErrors,
        };
        """,
    )
    assert res["schemaVersion"] == 2
    assert res["freshVersion"] == 2
    assert res["freshSnap"] == {"grid": True, "guides": True, "gridSize": 20}
    assert res["customSnap"] == {"grid": False, "guides": True, "gridSize": 40}
    assert res["updatedSnap"] == {"grid": False, "guides": True, "gridSize": 10}
    assert res["freshStillGrid"] is True
    assert res["migratedVersion"] == 2
    assert res["migratedSnap"] == {"grid": True, "guides": True, "gridSize": 20}
    assert res["exportedVersion"] == 2
    assert "NO_THROW" not in res["badErrors"]


def test_grid_snapping_edge_aligned_and_bypass(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const s = await import('/src/core/snapping.js');
        // Box width 160, height 72 -> top-left at (13, 27) -> center (93, 63)
        const raw = s.makeRect('m', 93, 63, 160, 72);
        const snap20 = s.snapMoveRect(raw, [], { snapGrid: true, snapGuides: true, gridSize: 20 });
        const snap40 = s.snapMoveRect(raw, [], { snapGrid: true, snapGuides: true, gridSize: 40 });
        const bypassed = s.snapMoveRect(raw, [], { snapGrid: true, snapGuides: true, gridSize: 20, bypass: true });
        return { snap20, snap40, bypassed };
        """,
    )
    # Grid 20: top-left (13, 27) -> (20, 20)
    assert res["snap20"]["rect"]["minU"] == 20
    assert res["snap20"]["rect"]["minV"] == 20
    assert res["snap20"]["du"] == 7
    assert res["snap20"]["dv"] == -7
    assert res["snap20"]["guides"] == []

    # Grid 40: top-left (13, 27) -> (0, 40)
    assert res["snap40"]["rect"]["minU"] == 0
    assert res["snap40"]["rect"]["minV"] == 40

    # Bypass leaves raw untouched
    assert res["bypassed"]["du"] == 0
    assert res["bypassed"]["dv"] == 0
    assert res["bypassed"]["rect"]["minU"] == 13
    assert res["bypassed"]["rect"]["minV"] == 27


def test_smart_alignment_priority_over_grid_and_multi_match(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const s = await import('/src/core/snapping.js');
        // Off-grid target A with left edge at 13, top edge at 100
        const targetA = s.makeRectFromEdges('a', 13, 113, 100, 160);
        // Off-grid target B also with left edge at 13, top edge at 220
        const targetB = s.makeRectFromEdges('b', 13, 113, 220, 280);
        // Moving box near left=17 (within threshold 7 of 13), top=347 (no v-guide -> falls back to grid 20 -> 340)
        const moving = s.makeRectFromEdges('m', 17, 117, 347, 407);
        const res = s.snapMoveRect(moving, [targetA, targetB], {
            snapGrid: true,
            snapGuides: true,
            gridSize: 20,
            threshold: 7,
        });
        return res;
        """,
    )
    # X snaps to off-grid alignment 13 (NOT grid 20), Y falls back to grid 340
    assert res["rect"]["minU"] == 13
    assert res["rect"]["minV"] == 340
    u_guides = [g for g in res["guides"] if g["kind"] == "alignment" and g["axis"] == "u"]
    assert len(u_guides) >= 1
    left_guide = [g for g in u_guides if g["value"] == 13][0]
    assert set(left_guide["targetIds"]) == {"a", "b"}
    assert left_guide["start"] == 100
    assert left_guide["end"] == 400


def test_equal_spacing_centering_and_sequence_extension(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const s = await import('/src/core/snapping.js');
        // Pattern A: Centering between L [0..100] and R [280..380] with moving width 100 -> equal gap = 40 -> moving [140..240]
        const L = s.makeRectFromEdges('L', 0, 100, 0, 60);
        const R = s.makeRectFromEdges('R', 280, 380, 0, 60);
        const nearMid = s.makeRectFromEdges('M', 143, 243, 0, 60);
        const centerRes = s.snapMoveRect(nearMid, [L, R], {
            snapGrid: true,
            snapGuides: true,
            gridSize: 20,
            threshold: 7,
        });

        // Pattern B: Extending sequence A [0..100], B [135..235] (gap=35) -> M near [273..373] snaps to [270..370] (gap=35!)
        const A = s.makeRectFromEdges('A', 0, 100, 0, 60);
        const B = s.makeRectFromEdges('B', 135, 235, 0, 60);
        const nearExt = s.makeRectFromEdges('M', 273, 373, 0, 60);
        const extRes = s.snapMoveRect(nearExt, [A, B], {
            snapGrid: true,
            snapGuides: true,
            gridSize: 20,
            threshold: 7,
        });

        // Non-overlapping row box should NOT trigger horizontal spacing
        const farBelow = s.makeRectFromEdges('M', 273, 373, 500, 560);
        const farRes = s.snapMoveRect(farBelow, [A, B], {
            snapGrid: false,
            snapGuides: true,
            gridSize: 20,
            threshold: 7,
        });

        return { centerRes, extRes, farRes };
        """,
    )
    assert res["centerRes"]["rect"]["minU"] == 140
    center_sp = [g for g in res["centerRes"]["guides"] if g["kind"] == "spacing" and g["axis"] == "u"]
    assert len(center_sp) == 1
    assert math.isclose(center_sp[0]["gap"], 40.0, abs_tol=1e-3)
    assert len(center_sp[0]["segments"]) == 2

    # Off-grid gap 35 beats grid 20!
    assert res["extRes"]["rect"]["minU"] == 270
    ext_sp = [g for g in res["extRes"]["guides"] if g["kind"] == "spacing" and g["axis"] == "u"]
    assert len(ext_sp) == 1
    assert math.isclose(ext_sp[0]["gap"], 35.0, abs_tol=1e-3)
    assert len(ext_sp[0]["segments"]) == 2

    # No spacing guide when perpendicular spans do not overlap
    far_sp = [g for g in res["farRes"]["guides"] if g["kind"] == "spacing"]
    assert far_sp == []


def test_resize_snapping_alignment_grid_and_min_clamp(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const s = await import('/src/core/snapping.js');
        const peer = s.makeRectFromEdges('p', 0, 213, 120, 180);
        // Dragging right edge near 216 -> snaps to peer's right edge 213; bottom edge near 67 -> grid 60
        const r1 = s.snapResizeRect(
            { minU: 0, maxU: 216, minV: 0, maxV: 67 },
            { minU: false, maxU: true, minV: false, maxV: true },
            [peer],
            { id: 'm', snapGrid: true, snapGuides: true, gridSize: 20, threshold: 7 }
        );
        // Minimum width clamp respected even when grid would shrink below minWidth
        const rMin = s.snapResizeRect(
            { minU: 0, maxU: 42, minV: 0, maxV: 35 },
            { minU: false, maxU: true, minV: false, maxV: true },
            [],
            { id: 'm', minWidth: 40, minHeight: 32, snapGrid: true, snapGuides: false, gridSize: 40 }
        );
        return { r1, rMin };
        """,
    )
    assert res["r1"]["maxU"] == 213
    assert res["r1"]["maxV"] == 60
    assert res["r1"]["minU"] == 0
    assert res["r1"]["minV"] == 0
    assert any(g["kind"] == "alignment" and g["axis"] == "u" and g["value"] == 213 for g in res["r1"]["guides"])
    assert res["rMin"]["width"] >= 40
    assert res["rMin"]["height"] >= 32


def test_depth_1d_snapping_and_3d_plane_rects(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const s = await import('/src/core/snapping.js');
        const peers = [
            { id: 'a', center: 0, size: 16 },
            { id: 'b', center: 100, size: 16 },
        ];
        // Snap near existing depth 100
        const aligned = s.snapDepth1D(104, 16, peers, { snapGrid: true, snapGuides: true, gridSize: 20, threshold: 7 });
        // Snap to equal depth-layer centering between 0 and 100 -> 50
        const centered = s.snapDepth1D(53, 16, peers, { snapGrid: true, snapGuides: true, gridSize: 20, threshold: 7 });
        // Snap to equal depth-layer extension (200)
        const spaced = s.snapDepth1D(196, 16, peers, { snapGrid: false, snapGuides: true, gridSize: 20, threshold: 7 });
        // Grid fallback when far from peers and equal-spacing midpoints (33 -> 40)
        const gridded = s.snapDepth1D(33, 16, peers, { snapGrid: true, snapGuides: true, gridSize: 20, threshold: 7 });
        // 3D rect projection across all 3 planes
        const box = { id: 'x', x: 10, y: 20, z: 30, width: 100, height: 60, depth: 16 };
        return {
            aligned,
            centered,
            spaced,
            gridded,
            xy: s.getBoxRect3D(box, 'xy'),
            xz: s.getBoxRect3D(box, 'xz'),
            yz: s.getBoxRect3D(box, 'yz'),
        };
        """,
    )
    assert res["aligned"]["value"] == 100
    assert len(res["aligned"]["guides"]) == 1
    assert res["aligned"]["guides"][0]["targetIds"] == ["b"]
    assert res["centered"]["value"] == 50
    assert res["spaced"]["value"] == 200
    assert res["gridded"]["value"] == 40
    assert res["xy"]["width"] == 100 and res["xy"]["height"] == 60
    assert res["xz"]["width"] == 100 and res["xz"]["height"] == 16
    assert res["yz"]["width"] == 16 and res["yz"]["height"] == 60
