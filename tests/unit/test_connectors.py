"""Unit tests for F3: Dynamic Connector Attachment & Routing (src/core/connectors.js)."""

from __future__ import annotations

from conftest import eval_js


def test_2d_orthogonal_and_straight_attachment_moves_with_boxes(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const c = await import('/src/core/connectors.js');

        let doc = m.createDocument();
        doc = m.createBox(doc, { id: 'a', text: 'A', x: 0, y: 0, width: 160, height: 80 });
        doc = m.createBox(doc, { id: 'b', text: 'B', x: 300, y: -120, width: 160, height: 80 });
        doc = m.createConnector(doc, { id: 'c_ortho', sourceId: 'a', targetId: 'b', routing: 'orthogonal' });
        doc = m.createConnector(doc, { id: 'c_straight', sourceId: 'a', targetId: 'b', routing: 'straight' });

        const before = c.computeAllConnectors2D(doc, 'xy');
        // Move box b vertically down (more negative canonical y => more positive 2D v)
        const docMoved = m.updateBox(doc, 'b', { x: 400, y: -200 });
        const after = c.computeAllConnectors2D(docMoved, 'xy');

        return {
            orthoBefore: before.c_ortho,
            straightBefore: before.c_straight,
            orthoAfter: after.c_ortho,
        };
        """,
    )
    ob = res["orthoBefore"]
    assert ob["sourcePort"] == "right"
    assert ob["targetPort"] == "left"
    assert ob["start"]["x"] == 80  # 0 + 160/2
    assert ob["end"]["x"] == 220   # 300 - 160/2
    assert len(ob["points"]) == 4

    sb = res["straightBefore"]
    assert len(sb["points"]) == 2
    assert abs(sb["start"]["x"] - 80) < 1e-6
    assert abs(sb["end"]["x"] - 220) < 1e-6
    assert sb["start"]["y"] != sb["end"]["y"]

    oa = res["orthoAfter"]
    assert oa["end"]["x"] == 320  # 400 - 80 (updated dynamically when box moved)


def test_parallel_multiedges_self_loops_and_coincident_centers(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const c = await import('/src/core/connectors.js');

        let doc = m.createDocument();
        doc = m.createBox(doc, { id: 'a', text: 'A', x: 0, y: 0, width: 160, height: 100 });
        doc = m.createBox(doc, { id: 'b', text: 'B', x: 300, y: 0, width: 160, height: 100 });
        doc = m.createBox(doc, { id: 'c', text: 'C', x: 0, y: 0, width: 160, height: 100 }); // coincident with a

        doc = m.createConnector(doc, { id: 'p1', sourceId: 'a', targetId: 'b', routing: 'orthogonal' });
        doc = m.createConnector(doc, { id: 'p2', sourceId: 'b', targetId: 'a', routing: 'orthogonal' });
        doc = m.createConnector(doc, { id: 'self', sourceId: 'a', targetId: 'a', routing: 'orthogonal' });
        doc = m.createConnector(doc, { id: 'coincident', sourceId: 'a', targetId: 'c', routing: 'straight' });

        const geom2d = c.computeAllConnectors2D(doc, 'xy');
        const geom3d = c.computeAllConnectors3D(doc);

        return { geom2d, geom3d };
        """,
    )
    g2 = res["geom2d"]
    # Parallel edges separated symmetrically around y=0 and clamped within box height
    assert g2["p1"]["start"]["y"] != g2["p2"]["end"]["y"]
    assert abs(g2["p1"]["start"]["y"]) <= 35
    assert abs(g2["p2"]["start"]["y"]) <= 35

    # Self-loop 2D
    s2 = g2["self"]
    assert s2["isSelfLoop"] is True
    assert len(s2["points"]) == 5
    assert s2["start"]["y"] == -50  # top edge (-height/2)
    assert s2["end"]["x"] == 80     # right edge (+width/2)
    assert s2["points"][1]["y"] <= -78  # offset >= 28 outside box

    # Coincident boxes: finite numbers, no NaN
    c2 = g2["coincident"]
    assert c2["start"]["x"] == 80
    assert c2["end"]["x"] == -80

    # Self-loop 3D
    s3 = res["geom3d"]["self"]
    assert s3["isSelfLoop"] is True
    assert len(s3["points"]) == 5
    assert s3["start"]["y"] == 50
    assert s3["end"]["x"] == 80


def test_3d_connectors_all_faces_and_orthogonal_segments(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const c = await import('/src/core/connectors.js');

        let doc = m.createDocument({ mode: '3d' });
        doc = m.createBox(doc, { id: 'origin', text: 'O', x: 0, y: 0, z: 0, width: 100, height: 60, depth: 20 });
        doc = m.createBox(doc, { id: 'front', text: 'Z+', x: 20, y: 15, z: 200, width: 100, height: 60, depth: 20 });
        doc = m.createBox(doc, { id: 'top', text: 'Y+', x: 10, y: 250, z: 0, width: 100, height: 60, depth: 20 });
        doc = m.createBox(doc, { id: 'right', text: 'X+', x: 300, y: 40, z: 20, width: 100, height: 60, depth: 20 });

        doc = m.createConnector(doc, { id: 'cz', sourceId: 'origin', targetId: 'front', routing: 'orthogonal' });
        doc = m.createConnector(doc, { id: 'cy', sourceId: 'origin', targetId: 'top', routing: 'orthogonal' });
        doc = m.createConnector(doc, { id: 'cx', sourceId: 'origin', targetId: 'right', routing: 'orthogonal' });
        doc = m.createConnector(doc, { id: 'cs', sourceId: 'origin', targetId: 'front', routing: 'straight' });

        return c.computeAllConnectors3D(doc);
        """,
    )
    assert res["cz"]["sourcePort"] == "+z"
    assert res["cz"]["targetPort"] == "-z"
    assert res["cz"]["start"]["z"] == 10
    assert res["cz"]["end"]["z"] == 190

    assert res["cy"]["sourcePort"] == "+y"
    assert res["cy"]["targetPort"] == "-y"

    assert res["cx"]["sourcePort"] == "+x"
    assert res["cx"]["targetPort"] == "-x"
    # Every orthogonal segment changes at most 1 coordinate axis
    pts = res["cx"]["points"]
    assert len(pts) >= 2
    for i in range(len(pts) - 1):
        diffs = sum(1 for k in ("x", "y", "z") if abs(pts[i][k] - pts[i + 1][k]) > 1e-6)
        assert diffs == 1

    assert len(res["cs"]["points"]) == 2
    assert res["cs"]["sourcePort"] == "+z"
