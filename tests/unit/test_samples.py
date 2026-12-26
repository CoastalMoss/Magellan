"""Unit tests for F6: Sample Map Fixtures & R2/R3 Invariants across all 9 samples."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import eval_js

EXPECTED_SAMPLE_IDS = [
    "screenshot-2d",
    "themis-1-2d",
    "themis-2-2d",
    "screenshot-3d-noncolliding",
    "themis-1-3d-noncolliding",
    "themis-2-3d-noncolliding",
    "screenshot-3d-colliding",
    "themis-1-3d-colliding",
    "themis-2-3d-colliding",
]


def test_samples_json_and_js_module_are_in_sync_and_valid(js_page, project_root: Path) -> None:
    json_docs = {}
    for sample_id in EXPECTED_SAMPLE_IDS:
        path = project_root / "samples" / f"{sample_id}.json"
        assert path.is_file(), f"Missing sample file: {path}"
        json_docs[sample_id] = json.loads(path.read_text(encoding="utf-8"))

    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const s = await import('/src/samples/sampleMaps.js');

        const meta = s.listSampleMaps();
        const mismatches = [];
        for (const [id, jsonDoc] of Object.entries(arg.jsonDocs)) {
            const jsDoc = s.getSampleMap(id);
            m.validateDocument(jsDoc);
            const imported = m.importDocument(JSON.stringify(jsonDoc));
            if (JSON.stringify(jsDoc) !== JSON.stringify(imported)) {
                mismatches.push(id);
            }
        }
        let threwUnknown = false;
        try {
            s.getSampleMap('nonexistent-sample');
        } catch (_e) {
            threwUnknown = true;
        }
        return {
            metaIds: meta.map((x) => x.id),
            mismatches,
            threwUnknown,
        };
        """,
        {"jsonDocs": json_docs},
    )
    assert res["metaIds"] == EXPECTED_SAMPLE_IDS
    assert res["mismatches"] == []
    assert res["threwUnknown"] is True


def test_all_9_samples_r2_r3_and_cross_plane_behavior(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const t = await import('/src/core/transforms.js');
        const col = await import('/src/core/collision.js');
        const s = await import('/src/samples/sampleMaps.js');

        const twoDIds = ['screenshot-2d', 'themis-1-2d', 'themis-2-2d'];
        const nonCol3dIds = ['screenshot-3d-noncolliding', 'themis-1-3d-noncolliding', 'themis-2-3d-noncolliding'];
        const col3dIds = ['screenshot-3d-colliding', 'themis-1-3d-colliding', 'themis-2-3d-colliding'];

        const twoDResults = {};
        for (const id of twoDIds) {
            const doc = s.getSampleMap(id);
            const d3 = t.convert2DTo3D(doc, { plane: 'xy', planeOffset: 42 });
            const cop = t.areBoxesCoplanar(d3, 'xy');
            const back = col.attemptSquash3DTo2D(d3, { plane: 'xy', planeOffset: 0 });
            twoDResults[id] = {
                coplanar: cop.coplanar,
                maxDeviation: cop.maxDeviation,
                squashOk: back.ok,
                roundtripExact: JSON.stringify(back.document) === JSON.stringify(doc),
            };
        }

        const nonColResults = {};
        for (const id of nonCol3dIds) {
            const doc = s.getSampleMap(id);
            const copBefore = t.areBoxesCoplanar(doc, 'xy');
            const sq = col.attemptSquash3DTo2D(doc, { plane: 'xy' });
            const copAfter = t.areBoxesCoplanar(sq.document, 'xy');
            nonColResults[id] = {
                coplanarBefore: copBefore.coplanar,
                squashOk: sq.ok,
                modeAfter: sq.document.mode,
                coplanarAfter: copAfter.coplanar,
                boxCountPreserved: Object.keys(sq.document.boxes).length === Object.keys(doc.boxes).length,
                connCountPreserved: Object.keys(sq.document.connectors).length === Object.keys(doc.connectors).length,
            };
        }

        const colResults = {};
        for (const id of col3dIds) {
            const doc = s.getSampleMap(id);
            const snap = JSON.stringify(doc);
            const sq = col.attemptSquash3DTo2D(doc, { plane: 'xy' });
            colResults[id] = {
                squashOk: sq.ok,
                hasDocument: sq.document !== undefined,
                unmutated: JSON.stringify(doc) === snap,
                pairs: sq.collisions.map((c) => [c.boxAId, c.boxBId, c.overlapX, c.overlapY, c.overlapArea]),
            };
        }

        // Cross-plane edge case: themis-1-3d-noncolliding shares Z=-40 (y=460) and Z=140 (x=-120)
        // so projecting onto xz or yz detects collisions and blocks without mutating.
        const t1 = s.getSampleMap('themis-1-3d-noncolliding');
        const t1Snap = JSON.stringify(t1);
        const t1XZ = col.attemptSquash3DTo2D(t1, { plane: 'xz' });
        const t1YZ = col.attemptSquash3DTo2D(t1, { plane: 'yz' });

        return {
            twoDResults,
            nonColResults,
            colResults,
            t1XZOk: t1XZ.ok,
            t1XZCount: t1XZ.collisions.length,
            t1YZOk: t1YZ.ok,
            t1YZCount: t1YZ.collisions.length,
            t1Unmutated: JSON.stringify(t1) === t1Snap,
        };
        """,
    )

    for sample_id, r in res["twoDResults"].items():
        assert r["coplanar"] is True, sample_id
        assert r["maxDeviation"] == 0, sample_id
        assert r["squashOk"] is True, sample_id
        assert r["roundtripExact"] is True, sample_id

    for sample_id, r in res["nonColResults"].items():
        assert r["coplanarBefore"] is False, sample_id
        assert r["squashOk"] is True, sample_id
        assert r["modeAfter"] == "2d", sample_id
        assert r["coplanarAfter"] is True, sample_id
        assert r["boxCountPreserved"] is True, sample_id
        assert r["connCountPreserved"] is True, sample_id

    s_col = res["colResults"]["screenshot-3d-colliding"]
    assert s_col["squashOk"] is False
    assert s_col["hasDocument"] is False
    assert s_col["unmutated"] is True
    assert s_col["pairs"] == [
        ["node_split_tvt", "node_split_tt", 148, 84, 12432],
        ["node_only_training", "node_use_whole", 156, 108, 16848],
    ]

    t1_col = res["colResults"]["themis-1-3d-colliding"]
    assert t1_col["squashOk"] is False
    assert t1_col["hasDocument"] is False
    assert t1_col["unmutated"] is True
    assert t1_col["pairs"] == [
        ["node_swiltra", "node_bistro_btcatex", 168, 84, 14112],
    ]

    t2_col = res["colResults"]["themis-2-3d-colliding"]
    assert t2_col["squashOk"] is False
    assert t2_col["hasDocument"] is False
    assert t2_col["unmutated"] is True
    assert t2_col["pairs"] == [
        ["node_sentence_id", "node_sticky_check_algo", 45, 42, 1890],
    ]

    assert res["t1XZOk"] is False
    assert res["t1XZCount"] >= 1
    assert res["t1YZOk"] is False
    assert res["t1YZCount"] >= 1
    assert res["t1Unmutated"] is True
