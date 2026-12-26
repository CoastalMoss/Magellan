"""Unit tests for F2: Undo / Redo History Manager (src/core/history.js)."""

from __future__ import annotations

from conftest import eval_js


def test_history_push_undo_redo_and_branch_truncation(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const { HistoryManager } = await import('/src/core/history.js');

        const d0 = m.createDocument();
        const d1 = m.createBox(d0, { id: 'b1', text: 'Step 1' });
        const d2 = m.updateBox(d1, 'b1', { text: 'Step 2' });
        const d3 = m.updateBox(d1, 'b1', { text: 'Branch 3' });

        const h = new HistoryManager(d0);
        const initState = { size: h.size, index: h.index, canUndo: h.canUndo(), canRedo: h.canRedo() };

        h.push(d1);
        h.push(d2);
        const afterPush = { size: h.size, index: h.index, canUndo: h.canUndo(), canRedo: h.canRedo() };

        const u1 = h.undo();
        const u2 = h.undo();
        const u3 = h.undo(); // null

        const r1 = h.redo();
        // Push branch from index 1 -> truncates d2
        h.push(d3);
        const afterBranch = {
            size: h.size,
            index: h.index,
            canUndo: h.canUndo(),
            canRedo: h.canRedo(),
            currentText: h.current().boxes.b1.text,
        };

        return {
            initState,
            afterPush,
            u1Text: u1.boxes.b1.text,
            u2Boxes: Object.keys(u2.boxes),
            u3,
            r1Text: r1.boxes.b1.text,
            afterBranch,
        };
        """,
    )
    assert res["initState"] == {"size": 1, "index": 0, "canUndo": False, "canRedo": False}
    assert res["afterPush"] == {"size": 3, "index": 2, "canUndo": True, "canRedo": False}
    assert res["u1Text"] == "Step 1"
    assert res["u2Boxes"] == []
    assert res["u3"] is None
    assert res["r1Text"] == "Step 1"
    assert res["afterBranch"] == {
        "size": 3,
        "index": 2,
        "canUndo": True,
        "canRedo": False,
        "currentText": "Branch 3",
    }


def test_history_max_depth_immutability_and_clear(js_page) -> None:
    res = eval_js(
        js_page,
        """
        const m = await import('/src/core/model.js');
        const { createHistory } = await import('/src/core/history.js');

        const base = m.createBox(m.createDocument(), { id: 'b1', text: 'v0' });
        const h = createHistory(base, { maxDepth: 3 });

        // Mutating original base does not affect snapshot
        base.boxes.b1.text = 'MUTATED_INPUT';
        const snap0 = h.current().boxes.b1.text;

        const v1 = m.updateBox(h.current(), 'b1', { text: 'v1' });
        const v2 = m.updateBox(v1, 'b1', { text: 'v2' });
        const v3 = m.updateBox(v2, 'b1', { text: 'v3' });
        h.push(v1);
        h.push(v2);
        h.push(v3); // evicts v0

        // Mutating returned current() does not affect snapshot
        const cur = h.current();
        cur.boxes.b1.text = 'MUTATED_OUTPUT';
        const curAgain = h.current().boxes.b1.text;

        const oldestAfterEvict = (() => {
            h.undo();
            return h.undo().boxes.b1.text;
        })();
        const cannotUndoFurther = h.canUndo();

        h.clear();
        const emptyAfterClear = { size: h.size, index: h.index, cur: h.current(), undo: h.undo(), redo: h.redo() };

        return {
            snap0,
            sizeAfterEvict: h.size,
            curAgain,
            oldestAfterEvict,
            cannotUndoFurther,
            emptyAfterClear,
        };
        """,
    )
    assert res["snap0"] == "v0"
    assert res["curAgain"] == "v3"
    assert res["oldestAfterEvict"] == "v1"
    assert res["cannotUndoFurther"] is False
    assert res["emptyAfterClear"] == {"size": 0, "index": -1, "cur": None, "undo": None, "redo": None}
