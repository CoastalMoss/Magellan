"""Unit tests for F1: Canonical Document Schema & CRUD (src/core/model.js)."""

from __future__ import annotations

from conftest import eval_js


def test_create_document_and_crud_immutability(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const doc0 = m.createDocument();
        const doc1 = m.createBox(doc0, { id: 'b1', text: 'Alpha', x: 100, y: -50 });
        const doc2 = m.createBox(doc1, { id: 'b2', text: 'Beta', x: 320, y: -50, shape: 'diamond' });
        const doc3 = m.createConnector(doc2, { id: 'c1', sourceId: 'b1', targetId: 'b2', label: 'links' });
        const doc4 = m.updateBox(doc3, 'b1', { text: 'Alpha Edited', width: 200 });
        const doc5 = m.updateConnector(doc4, 'c1', { style: 'dashed', arrow: 'both' });

        return {
            doc0BoxCount: Object.keys(doc0.boxes).length,
            doc1BoxCount: Object.keys(doc1.boxes).length,
            doc1Z: doc1.boxes.b1.z,
            doc3ConnCount: Object.keys(doc3.connectors).length,
            doc3Text: doc3.boxes.b1.text,
            doc4Text: doc4.boxes.b1.text,
            doc4Width: doc4.boxes.b1.width,
            doc5ConnStyle: doc5.connectors.c1.style,
            doc5ConnArrow: doc5.connectors.c1.arrow,
            doc3ConnStyle: doc3.connectors.c1.style,
        };
        """,
    )
    assert res["doc0BoxCount"] == 0
    assert res["doc1BoxCount"] == 1
    assert res["doc1Z"] == 0
    assert res["doc3ConnCount"] == 1
    assert res["doc3Text"] == "Alpha"
    assert res["doc4Text"] == "Alpha Edited"
    assert res["doc4Width"] == 200
    assert res["doc5ConnStyle"] == "dashed"
    assert res["doc5ConnArrow"] == "both"
    assert res["doc3ConnStyle"] == "solid"


def test_delete_box_cascades_to_connected_edges(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        let doc = m.createDocument();
        doc = m.createBox(doc, { id: 'b1', text: 'One' });
        doc = m.createBox(doc, { id: 'b2', text: 'Two' });
        doc = m.createBox(doc, { id: 'b3', text: 'Three' });
        doc = m.createConnector(doc, { id: 'c12', sourceId: 'b1', targetId: 'b2' });
        doc = m.createConnector(doc, { id: 'c23', sourceId: 'b2', targetId: 'b3' });
        doc = m.createConnector(doc, { id: 'c13', sourceId: 'b1', targetId: 'b3' });
        doc = m.createConnector(doc, { id: 'c22', sourceId: 'b2', targetId: 'b2' });

        const afterDeleteB2 = m.deleteBox(doc, 'b2');
        const afterDeleteC13 = m.deleteConnector(afterDeleteB2, 'c13');

        return {
            beforeConns: Object.keys(doc.connectors).sort(),
            afterB2Boxes: Object.keys(afterDeleteB2.boxes).sort(),
            afterB2Conns: Object.keys(afterDeleteB2.connectors).sort(),
            afterC13Conns: Object.keys(afterDeleteC13.connectors).sort(),
        };
        """,
    )
    assert res["beforeConns"] == ["c12", "c13", "c22", "c23"]
    assert res["afterB2Boxes"] == ["b1", "b3"]
    assert res["afterB2Conns"] == ["c13"]
    assert res["afterC13Conns"] == []


def test_2d_position_mapping_across_all_planes_and_negative_zero(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const base = { id: 'b', text: 'X', x: 10, y: -0, z: 30, width: 100, height: 60, depth: 16, shape: 'rounded', fillColor: '#fff', borderColor: '#000', textColor: '#000', fontSize: 14 };

        const xyPos = m.get2DPosition(base, 'xy');
        const xzPos = m.get2DPosition(base, 'xz');
        const yzPos = m.get2DPosition(base, 'yz');

        const setXY = m.set2DPosition(base, 50, -70, 'xy', 12);
        const setXZ = m.set2DPosition(base, 50, 80, 'xz', -5);
        const setYZ = m.set2DPosition(base, 90, 40, 'yz', 7);
        const setNoOffset = m.set2DPosition(base, 12, 0, 'xy');

        return {
            xyPos,
            isNegZeroV: Object.is(xyPos.v, -0),
            xzPos,
            yzPos,
            setXY: { x: setXY.x, y: setXY.y, z: setXY.z },
            setXZ: { x: setXZ.x, y: setXZ.y, z: setXZ.z },
            setYZ: { x: setYZ.x, y: setYZ.y, z: setYZ.z },
            setNoOffsetYIsNegZero: Object.is(setNoOffset.y, -0),
            setNoOffsetZ: setNoOffset.z,
        };
        """,
    )
    assert res["xyPos"] == {"u": 10, "v": 0}
    assert res["isNegZeroV"] is False
    assert res["xzPos"] == {"u": 10, "v": 30}
    assert res["yzPos"] == {"u": 30, "v": 0}
    assert res["setXY"] == {"x": 50, "y": 70, "z": 12}
    assert res["setXZ"] == {"x": 50, "y": -5, "z": 80}
    assert res["setYZ"] == {"x": 7, "y": -40, "z": 90}
    assert res["setNoOffsetYIsNegZero"] is False
    assert res["setNoOffsetZ"] == 30


def test_export_import_roundtrip_and_validation_errors(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        let doc = m.createDocument({ mode: '3d', activePlane: 'xz', planeOffset: 15 });
        doc = m.createBox(doc, {
            id: 'note',
            text: 'Floating note',
            shape: 'text',
            fillColor: 'transparent',
            borderColor: 'transparent',
            x: 10, y: 15, z: 25,
        });
        doc = m.createConnector(doc, { id: 'loop', sourceId: 'note', targetId: 'note' });

        const json = m.exportDocument(doc);
        const parsed = m.importDocument(json);
        // Mutating parsed does not mutate doc
        parsed.boxes.note.text = 'Changed';

        const errors = [];
        const cases = [
            () => m.importDocument('{bad json'),
            () => m.importDocument({ ...doc, version: 3 }),
            () => m.importDocument({ ...doc, mode: '4d' }),
            () => m.createBox(doc, { id: 'note' }),
            () => m.createBox(doc, { id: 'small', width: 20 }),
            () => m.createBox(doc, { id: 'badshape', shape: 'octagon' }),
            () => m.updateBox(doc, 'missing', { text: 'x' }),
            () => m.updateBox(doc, 'note', { id: 'other' }),
            () => m.deleteBox(doc, 'missing'),
            () => m.createConnector(doc, { id: 'badc', sourceId: 'note', targetId: 'nope' }),
            () => m.updateConnector(doc, 'missing', { label: 'x' }),
            () => m.deleteConnector(doc, 'missing'),
        ];
        for (const fn of cases) {
            try {
                fn();
                errors.push('NO_THROW');
            } catch (e) {
                errors.push(e.message);
            }
        }

        return {
            origText: doc.boxes.note.text,
            errors,
        };
        """,
    )
    assert res["origText"] == "Floating note"
    assert len(res["errors"]) == 12
    assert "NO_THROW" not in res["errors"]
