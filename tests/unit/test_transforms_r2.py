"""Unit tests for F4 / R2: 2D->3D Coplanar Conversion (src/core/transforms.js)."""

from __future__ import annotations

from conftest import eval_js


def test_convert_2d_to_3d_on_all_planes_and_coplanarity_check(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const t = await import('/src/core/transforms.js');

        let doc2d = m.createDocument({ mode: '2d', activePlane: 'xy', planeOffset: 0 });
        doc2d = m.createBox(doc2d, { id: 'a', text: 'A', x: -120, y: 80, z: 0, width: 150, height: 72 });
        doc2d = m.createBox(doc2d, { id: 'b', text: 'B', x: 200, y: -40, z: 0, width: 180, height: 90 });
        doc2d = m.createConnector(doc2d, { id: 'c1', sourceId: 'a', targetId: 'b', label: 'edge' });

        const snapBefore = JSON.stringify(doc2d);

        const xy3d = t.convert2DTo3D(doc2d, { plane: 'xy', planeOffset: 42 });
        const xz3d = t.convert2DTo3D(doc2d, { plane: 'xz', planeOffset: -15 });
        const yz3d = t.convert2DTo3D(doc2d, { plane: 'yz', planeOffset: 99 });

        const copXY = t.areBoxesCoplanar(xy3d, 'xy');
        const copXZ = t.areBoxesCoplanar(xz3d, 'xz');
        const copYZ = t.areBoxesCoplanar(yz3d, 'yz');

        const nonCoplanar = m.updateBox(xy3d, 'b', { z: 100 });
        const copFalse = t.areBoxesCoplanar(nonCoplanar, 'xy');

        const emptyCop = t.areBoxesCoplanar(m.createDocument({ planeOffset: 7 }), 'xy');

        return {
            inputUnmutated: JSON.stringify(doc2d) === snapBefore,
            xyMode: xy3d.mode,
            xyPlane: xy3d.activePlane,
            xyOffset: xy3d.planeOffset,
            xyBoxes: xy3d.boxes,
            xyConnectors: xy3d.connectors,
            xzBoxes: xz3d.boxes,
            yzBoxes: yz3d.boxes,
            copXY,
            copXZ,
            copYZ,
            copFalse,
            emptyCop,
            normalAxes: [t.getNormalAxis('xy'), t.getNormalAxis('xz'), t.getNormalAxis('yz')],
        };
        """,
    )
    assert res["inputUnmutated"] is True
    assert res["xyMode"] == "3d"
    assert res["xyPlane"] == "xy"
    assert res["xyOffset"] == 42
    assert res["xyBoxes"]["a"]["x"] == -120
    assert res["xyBoxes"]["a"]["y"] == 80
    assert res["xyBoxes"]["a"]["z"] == 42
    assert res["xyBoxes"]["b"]["z"] == 42
    assert res["xyConnectors"]["c1"]["label"] == "edge"

    # Relative 2D layout (u, v) preserved when mapped to xz and yz
    assert res["xzBoxes"]["a"]["x"] == -120 and res["xzBoxes"]["a"]["z"] == -80 and res["xzBoxes"]["a"]["y"] == -15
    assert res["yzBoxes"]["a"]["z"] == -120 and res["yzBoxes"]["a"]["y"] == 80 and res["yzBoxes"]["a"]["x"] == 99

    assert res["copXY"] == {"coplanar": True, "plane": "xy", "offset": 42, "maxDeviation": 0}
    assert res["copXZ"] == {"coplanar": True, "plane": "xz", "offset": -15, "maxDeviation": 0}
    assert res["copYZ"] == {"coplanar": True, "plane": "yz", "offset": 99, "maxDeviation": 0}

    assert res["copFalse"]["coplanar"] is False
    assert res["copFalse"]["maxDeviation"] == 58
    assert res["emptyCop"] == {"coplanar": True, "plane": "xy", "offset": 7, "maxDeviation": 0}
    assert res["normalAxes"] == ["z", "y", "x"]
