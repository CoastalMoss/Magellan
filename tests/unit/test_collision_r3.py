"""Unit tests for F5 / R3: 3D->2D Projection & AABB Collision Check (src/core/collision.js)."""

from __future__ import annotations

from conftest import eval_js


def test_touching_edges_allowed_and_1px_overlap_blocked(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const col = await import('/src/core/collision.js');

        // Two 100x60 boxes touching flush at x=50 (centers 0 and 100) at different Z depths
        let touchDoc = m.createDocument({ mode: '3d' });
        touchDoc = m.createBox(touchDoc, { id: 'a', text: 'A', x: 0, y: 0, z: 0, width: 100, height: 60 });
        touchDoc = m.createBox(touchDoc, { id: 'b', text: 'B', x: 100, y: 0, z: 120, width: 100, height: 60 });

        const touchSquash = col.attemptSquash3DTo2D(touchDoc, { plane: 'xy' });
        const minGapBlocked = col.attemptSquash3DTo2D(touchDoc, { plane: 'xy', minGap: 4 });

        // Move B 1px closer => 1px horizontal overlap
        const overlapDoc = m.updateBox(touchDoc, 'b', { x: 99 });
        const overlapSnap = JSON.stringify(overlapDoc);
        const overlapSquash = col.attemptSquash3DTo2D(overlapDoc, { plane: 'xy' });

        return {
            touchOk: touchSquash.ok,
            touchMode: touchSquash.document?.mode,
            touchBz: touchSquash.document?.boxes.b.z,
            minGapOk: minGapBlocked.ok,
            minGapCount: minGapBlocked.collisions.length,
            overlapOk: overlapSquash.ok,
            overlapHasDoc: overlapSquash.document !== undefined,
            overlapCollisions: overlapSquash.collisions,
            docUnmodified: JSON.stringify(overlapDoc) === overlapSnap,
        };
        """,
    )
    assert res["touchOk"] is True
    assert res["touchMode"] == "2d"
    assert res["touchBz"] == 0

    assert res["minGapOk"] is False
    assert res["minGapCount"] == 1

    assert res["overlapOk"] is False
    assert res["overlapHasDoc"] is False
    assert res["docUnmodified"] is True
    assert len(res["overlapCollisions"]) == 1
    assert res["overlapCollisions"][0]["overlapX"] == 1
    assert res["overlapCollisions"][0]["overlapY"] == 60
    assert res["overlapCollisions"][0]["overlapArea"] == 60


def test_all_pairs_collision_reporting_and_epsilon_and_planes(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const col = await import('/src/core/collision.js');

        // 3 mutually overlapping boxes in XY at distinct Z levels
        let doc3 = m.createDocument({ mode: '3d' });
        doc3 = m.createBox(doc3, { id: 'b1', text: 'One', x: 0, y: 0, z: 0, width: 100, height: 80 });
        doc3 = m.createBox(doc3, { id: 'b2', text: 'Two', x: 40, y: 20, z: 100, width: 100, height: 80 });
        doc3 = m.createBox(doc3, { id: 'b3', text: 'Three', x: 20, y: -10, z: 200, width: 100, height: 80 });

        const resXY = col.attemptSquash3DTo2D(doc3, { plane: 'xy' });
        // In XZ: z = 0, 100, 200 and heights are 80 => min z gap is 20px, so XZ squash succeeds!
        const resXZ = col.attemptSquash3DTo2D(doc3, { plane: 'xz', planeOffset: 5 });

        // Epsilon boundary check
        const epsBoxA = { id: 'e1', text: 'E1', cx: 0, cy: 0, width: 100, height: 60 };
        const epsBoxB = { id: 'e2', text: 'E2', cx: 100 - 5e-7, cy: 0, width: 100, height: 60 };
        const belowEps = col.check2DCollisions([epsBoxA, epsBoxB], 1e-6);
        const aboveEps = col.check2DCollisions([epsBoxA, { ...epsBoxB, cx: 100 - 5e-6 }], 1e-6);

        return {
            xyOk: resXY.ok,
            xyPairs: resXY.collisions.map((c) => [c.boxAId, c.boxBId]),
            xzOk: resXZ.ok,
            xzMode: resXZ.document?.mode,
            xzPlane: resXZ.document?.activePlane,
            xzY: resXZ.document?.boxes.b2.y,
            belowEpsLen: belowEps.length,
            aboveEpsLen: aboveEps.length,
        };
        """,
    )
    assert res["xyOk"] is False
    assert res["xyPairs"] == [["b1", "b2"], ["b1", "b3"], ["b2", "b3"]]
    assert res["xzOk"] is True
    assert res["xzMode"] == "2d"
    assert res["xzPlane"] == "xz"
    assert res["xzY"] == 5
    assert res["belowEpsLen"] == 0
    assert res["aboveEpsLen"] == 1
