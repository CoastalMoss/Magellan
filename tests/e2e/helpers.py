from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from playwright.sync_api import Locator, Page, expect

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
EPSILON = 1e-6


class Selectors:
    """Authoritative data-testid selectors from PROJECT.md § Interface Contracts § 4."""

    BTN_MODE_2D = "btn-mode-2d"
    BTN_MODE_3D = "btn-mode-3d"
    MODE_INDICATOR = "mode-indicator"
    SELECT_PLANE = "select-projection-plane"

    TOOL_SELECT = "tool-select"
    TOOL_ADD_BOX = "tool-add-box"
    TOOL_CONNECT = "tool-connect"
    BTN_DELETE = "btn-delete"
    BTN_UNDO = "btn-undo"
    BTN_REDO = "btn-redo"
    BTN_FIT = "btn-fit"

    CANVAS_2D = "canvas-2d"
    CANVAS_3D = "canvas-3d"

    INSPECTOR_TEXT = "inspector-text"
    INSPECTOR_X = "inspector-x"
    INSPECTOR_Y = "inspector-y"
    INSPECTOR_Z = "inspector-z"
    INSPECTOR_W = "inspector-w"
    INSPECTOR_H = "inspector-h"
    INSPECTOR_SHAPE = "inspector-shape"
    INSPECTOR_CONN_LABEL = "inspector-connector-label"
    INSPECTOR_CONN_STYLE = "inspector-connector-style"

    SELECT_SAMPLE = "select-sample-map"
    BTN_LOAD_SAMPLE = "btn-load-sample"
    BTN_EXPORT_JSON = "btn-export-json"
    INPUT_IMPORT_JSON = "input-import-json"

    COLLISION_MODAL = "collision-modal"
    COLLISION_SUMMARY = "collision-summary"
    COLLISION_LIST = "collision-list"
    COLLISION_DISMISS = "collision-dismiss"


# ---------------------------------------------------------------------------
# Independent Python R2 / R3 / AABB Geometry Oracles
# ---------------------------------------------------------------------------


def project_box_to_2d(box: dict[str, Any], plane: str = "xy") -> dict[str, Any]:
    """Exact projection formulas from PROJECT.md § Interface Contracts § 2."""
    x = float(box["x"])
    y = float(box["y"])
    z = float(box["z"])
    if plane == "xy":
        cx, cy = x, -y
    elif plane == "xz":
        cx, cy = x, z
    elif plane == "yz":
        cx, cy = z, -y
    else:
        raise ValueError(f"Unsupported projection plane: {plane!r}")
    return {
        "id": box["id"],
        "text": box.get("text", ""),
        "cx": cx,
        "cy": cy,
        "width": float(box["width"]),
        "height": float(box["height"]),
    }


def compute_expected_collisions(
    doc: dict[str, Any],
    plane: str = "xy",
    epsilon: float = EPSILON,
    min_gap: float = 0.0,
) -> list[dict[str, Any]]:
    """All-pairs AABB overlap check matching PROJECT.md § Interface Contracts § 2."""
    boxes = list(doc.get("boxes", {}).values())
    projected = [project_box_to_2d(b, plane=plane) for b in boxes]
    collisions: list[dict[str, Any]] = []
    for i in range(len(projected)):
        a = projected[i]
        for j in range(i + 1, len(projected)):
            b = projected[j]
            overlap_x = (a["width"] / 2.0 + b["width"] / 2.0 + min_gap) - abs(a["cx"] - b["cx"])
            overlap_y = (a["height"] / 2.0 + b["height"] / 2.0 + min_gap) - abs(a["cy"] - b["cy"])
            if overlap_x > epsilon and overlap_y > epsilon:
                collisions.append(
                    {
                        "boxAId": a["id"],
                        "boxALabel": a["text"],
                        "boxBId": b["id"],
                        "boxBLabel": b["text"],
                        "overlapX": overlap_x,
                        "overlapY": overlap_y,
                        "overlapArea": overlap_x * overlap_y,
                    }
                )
    return collisions


def collision_pair_ids(
    doc: dict[str, Any],
    plane: str = "xy",
    epsilon: float = EPSILON,
) -> set[tuple[str, str]]:
    return {
        tuple(sorted((c["boxAId"], c["boxBId"])))
        for c in compute_expected_collisions(doc, plane=plane, epsilon=epsilon)
    }


def plane_normal_coord(box: dict[str, Any], plane: str) -> float:
    if plane == "xy":
        return float(box["z"])
    if plane == "xz":
        return float(box["y"])
    if plane == "yz":
        return float(box["x"])
    raise ValueError(f"Unsupported plane: {plane!r}")


def assert_boxes_coplanar(
    doc: dict[str, Any],
    plane: str | None = None,
    plane_offset: float | None = None,
    tol: float = 1e-5,
) -> None:
    plane = plane or doc.get("activePlane", "xy")
    boxes = list(doc.get("boxes", {}).values())
    if not boxes:
        return
    coords = [plane_normal_coord(b, plane) for b in boxes]
    ref = float(plane_offset) if plane_offset is not None else coords[0]
    for box, coord in zip(boxes, coords):
        assert abs(coord - ref) <= tol, (
            f"Box {box['id']!r} not coplanar on {plane!r}: expected {ref}, got {coord}"
        )


def assert_relative_layout_preserved(
    doc_before: dict[str, Any],
    doc_after: dict[str, Any],
    plane: str = "xy",
    tol: float = 1e-4,
) -> None:
    before_boxes = doc_before["boxes"]
    after_boxes = doc_after["boxes"]
    assert set(before_boxes.keys()) == set(after_boxes.keys())
    ids = sorted(before_boxes.keys())
    for bid in ids:
        b1, b2 = before_boxes[bid], after_boxes[bid]
        assert abs(float(b1["width"]) - float(b2["width"])) <= tol
        assert abs(float(b1["height"]) - float(b2["height"])) <= tol
        assert b1.get("text") == b2.get("text")
        assert b1.get("shape") == b2.get("shape")

    if len(ids) >= 2:
        p1_0 = project_box_to_2d(before_boxes[ids[0]], plane=plane)
        p2_0 = project_box_to_2d(after_boxes[ids[0]], plane=plane)
        for bid in ids[1:]:
            p1_i = project_box_to_2d(before_boxes[bid], plane=plane)
            p2_i = project_box_to_2d(after_boxes[bid], plane=plane)
            assert abs((p1_i["cx"] - p1_0["cx"]) - (p2_i["cx"] - p2_0["cx"])) <= tol
            assert abs((p1_i["cy"] - p1_0["cy"]) - (p2_i["cy"] - p2_0["cy"])) <= tol

    assert doc_before["connectors"] == doc_after["connectors"]


def assert_valid_v1_schema(doc: dict[str, Any]) -> None:
    assert isinstance(doc, dict), "Exported document must be a JSON object"
    assert doc.get("version") == 2, f"Expected version 2, got {doc.get('version')!r}"
    assert doc.get("mode") in ("2d", "3d"), f"Unexpected mode: {doc.get('mode')!r}"
    assert doc.get("activePlane") in ("xy", "xz", "yz"), f"Unexpected activePlane: {doc.get('activePlane')!r}"
    assert isinstance(doc.get("planeOffset"), (int, float)) and math.isfinite(doc["planeOffset"])
    snap = doc.get("snap")
    assert isinstance(snap, dict), f"Expected snap object, got {snap!r}"
    assert isinstance(snap.get("grid"), bool)
    assert isinstance(snap.get("guides"), bool)
    assert isinstance(snap.get("gridSize"), (int, float)) and math.isfinite(snap["gridSize"]) and snap["gridSize"] > 0
    assert isinstance(doc.get("boxes"), dict)
    assert isinstance(doc.get("connectors"), dict)

    for bid, box in doc["boxes"].items():
        assert box.get("id") == bid
        for field in ("x", "y", "z", "width", "height", "depth"):
            val = box.get(field)
            assert isinstance(val, (int, float)) and math.isfinite(val), f"{bid}.{field}={val!r}"
        assert box["width"] >= 40, f"{bid}.width={box['width']} < 40"
        assert box["height"] >= 32, f"{bid}.height={box['height']} < 32"
        assert box["depth"] >= 4, f"{bid}.depth={box['depth']} < 4"

    for cid, conn in doc["connectors"].items():
        assert conn.get("id") == cid
        assert conn.get("sourceId") in doc["boxes"], f"Orphan sourceId in {cid}"
        assert conn.get("targetId") in doc["boxes"], f"Orphan targetId in {cid}"


def load_sample_json(filename: str) -> dict[str, Any]:
    path = WORKSPACE_ROOT / "samples" / filename
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Opaque-Box Browser Driver
# ---------------------------------------------------------------------------


class AppDriver:
    """Strictly opaque-box browser driver interacting only via data-testid selectors & DOM/canvas."""

    def __init__(self, page: Page, base_url: str, tmp_path: Path, errors: dict[str, list[str]]) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")
        self.tmp_path = tmp_path
        self.errors = errors
        self._import_seq = 0

    def by_testid(self, testid: str) -> Locator:
        return self.page.locator(f'[data-testid="{testid}"]')

    def goto(self, clear_storage: bool = True) -> None:
        self.page.goto(f"{self.base_url}/index.html", wait_until="domcontentloaded")
        if clear_storage:
            had_storage = self.page.evaluate(
                """() => {
                    const hasItems = window.localStorage.length > 0;
                    if (hasItems) {
                        window.localStorage.clear();
                    }
                    return hasItems;
                }"""
            )
            if had_storage:
                self.page.reload(wait_until="domcontentloaded")
        expect(self.by_testid(Selectors.MODE_INDICATOR)).to_be_visible()
        self.wait_frames(2)

    def reload(self) -> None:
        self.page.reload(wait_until="domcontentloaded")
        expect(self.by_testid(Selectors.MODE_INDICATOR)).to_be_visible()
        self.wait_frames(2)

    def wait_frames(self, count: int = 2) -> None:
        self.page.evaluate(
            """(n) => new Promise((resolve) => {
                let left = Math.max(1, n);
                const step = () => {
                    left -= 1;
                    if (left <= 0) resolve();
                    else requestAnimationFrame(step);
                };
                requestAnimationFrame(step);
            })""",
            count,
        )

    def clear_errors(self) -> None:
        self.errors["console"].clear()
        self.errors["pageerror"].clear()
        self.errors["requestfailed"].clear()

    # -- JSON IO & Samples --------------------------------------------------

    def export_doc(self, validate: bool = True) -> dict[str, Any]:
        with self.page.expect_download() as dl_info:
            self.by_testid(Selectors.BTN_EXPORT_JSON).click()
        download = dl_info.value
        dl_path = download.path()
        assert dl_path is not None, "Export download path was None"
        data = json.loads(Path(dl_path).read_text(encoding="utf-8"))
        if validate:
            assert_valid_v1_schema(data)
        return data

    def import_doc(self, doc: dict[str, Any], filename: str | None = None) -> None:
        self._import_seq += 1
        fname = filename or f"import_{self._import_seq}.json"
        path = self.tmp_path / fname
        path.write_text(json.dumps(doc), encoding="utf-8")
        self.by_testid(Selectors.INPUT_IMPORT_JSON).set_input_files(str(path))
        self.wait_frames(3)

    def import_raw_text(self, raw: str, filename: str | None = None) -> None:
        self._import_seq += 1
        fname = filename or f"bad_{self._import_seq}.json"
        path = self.tmp_path / fname
        path.write_text(raw, encoding="utf-8")
        self.by_testid(Selectors.INPUT_IMPORT_JSON).set_input_files(str(path))
        self.wait_frames(3)

    def sample_options(self) -> list[dict[str, str]]:
        return self.by_testid(Selectors.SELECT_SAMPLE).evaluate(
            """(sel) => Array.from(sel.options).map(o => ({ value: o.value, label: (o.textContent || '').trim() }))"""
        )

    def load_sample(self, key_or_candidates: str | list[str] | tuple[str, ...]) -> None:
        options = self.sample_options()
        candidates = [key_or_candidates] if isinstance(key_or_candidates, str) else list(key_or_candidates)
        chosen_value: str | None = None
        for cand in candidates:
            target_norm = cand.strip().lower()
            for opt in options:
                if opt["value"].strip().lower() == target_norm or opt["label"].strip().lower() == target_norm:
                    chosen_value = opt["value"]
                    break
            if chosen_value is not None:
                break
        if chosen_value is None:
            for cand in candidates:
                target_norm = cand.strip().lower()
                for opt in options:
                    if target_norm in opt["value"].strip().lower() or target_norm in opt["label"].strip().lower():
                        chosen_value = opt["value"]
                        break
                if chosen_value is not None:
                    break
        assert chosen_value is not None, f"Sample {candidates!r} not found in options: {options}"
        self.by_testid(Selectors.SELECT_SAMPLE).select_option(chosen_value)
        self.by_testid(Selectors.BTN_LOAD_SAMPLE).click()
        self.wait_frames(3)

    # -- Mode & Projection Plane -------------------------------------------

    def mode(self) -> str:
        raw = self.by_testid(Selectors.MODE_INDICATOR).inner_text().strip().lower()
        if "3d" in raw:
            return "3d"
        if "2d" in raw:
            return "2d"
        raise AssertionError(f"Unrecognized mode-indicator text: {raw!r}")

    def select_plane(self, plane: str) -> None:
        self.by_testid(Selectors.SELECT_PLANE).select_option(plane)
        self.wait_frames(2)

    def switch_to_3d(self) -> None:
        self.by_testid(Selectors.BTN_MODE_3D).click()
        self.page.wait_for_function(
            """(sel) => {
                const el = document.querySelector(sel);
                return el && el.innerText.toLowerCase().includes('3d');
            }""",
            arg=f'[data-testid="{Selectors.MODE_INDICATOR}"]',
        )
        expect(self.by_testid(Selectors.CANVAS_3D)).to_be_visible()
        self.wait_frames(3)
        self.assert_webgl_active()

    def switch_to_2d(self, expect_blocked: bool = False) -> None:
        self.by_testid(Selectors.BTN_MODE_2D).click()
        if expect_blocked:
            expect(self.by_testid(Selectors.COLLISION_MODAL)).to_be_visible()
            assert self.mode() == "3d", "Blocked 3D->2D switch must keep mode in 3d"
        else:
            self.page.wait_for_function(
                """(sel) => {
                    const el = document.querySelector(sel);
                    return el && el.innerText.toLowerCase().includes('2d');
                }""",
                arg=f'[data-testid="{Selectors.MODE_INDICATOR}"]',
            )
            expect(self.by_testid(Selectors.CANVAS_2D)).to_be_visible()
        self.wait_frames(2)

    # -- Collision Modal ----------------------------------------------------

    def collision_modal_visible(self) -> bool:
        loc = self.by_testid(Selectors.COLLISION_MODAL)
        return loc.count() > 0 and loc.first.is_visible()

    def collision_summary(self) -> str:
        return self.by_testid(Selectors.COLLISION_SUMMARY).inner_text()

    def collision_list_text(self) -> str:
        return self.by_testid(Selectors.COLLISION_LIST).inner_text()

    def dismiss_collision_modal(self) -> None:
        self.by_testid(Selectors.COLLISION_DISMISS).click()
        expect(self.by_testid(Selectors.COLLISION_MODAL)).to_be_hidden()
        self.wait_frames(2)

    # -- Toolbar & Inspector ------------------------------------------------

    def select_tool(self, tool_testid: str) -> None:
        self.by_testid(tool_testid).click()
        self.wait_frames(1)

    def undo(self) -> None:
        self.by_testid(Selectors.BTN_UNDO).click()
        self.wait_frames(2)

    def redo(self) -> None:
        self.by_testid(Selectors.BTN_REDO).click()
        self.wait_frames(2)

    def fit(self) -> None:
        self.by_testid(Selectors.BTN_FIT).click()
        self.wait_frames(2)

    def delete_selected(self) -> None:
        self.by_testid(Selectors.BTN_DELETE).click()
        self.wait_frames(2)

    def _commit_input(self, testid: str, value: str) -> None:
        loc = self.by_testid(testid)
        loc.click()
        tag = loc.evaluate("el => el.tagName.toLowerCase()")
        loc.fill(value)
        # Tab blurs the field and triggers native 'change' once for both <input> and <textarea>,
        # avoiding raw Enter (which appends '\n' to <textarea>) and redundant synthetic change events.
        if tag == "textarea":
            loc.press("Tab")
        else:
            loc.press("Tab")

    def set_inspector(
        self,
        *,
        text: str | None = None,
        x: float | None = None,
        y: float | None = None,
        z: float | None = None,
        w: float | None = None,
        h: float | None = None,
        shape: str | None = None,
    ) -> None:
        if text is not None:
            self._commit_input(Selectors.INSPECTOR_TEXT, text)
        if x is not None:
            self._commit_input(Selectors.INSPECTOR_X, str(x))
        if y is not None:
            self._commit_input(Selectors.INSPECTOR_Y, str(y))
        if z is not None:
            self._commit_input(Selectors.INSPECTOR_Z, str(z))
        if w is not None:
            self._commit_input(Selectors.INSPECTOR_W, str(w))
        if h is not None:
            self._commit_input(Selectors.INSPECTOR_H, str(h))
        if shape is not None:
            self.by_testid(Selectors.INSPECTOR_SHAPE).select_option(shape)
        self.wait_frames(2)

    def set_connector_inspector(
        self,
        *,
        label: str | None = None,
        style: str | None = None,
    ) -> None:
        if label is not None:
            self._commit_input(Selectors.INSPECTOR_CONN_LABEL, label)
        if style is not None:
            self.by_testid(Selectors.INSPECTOR_CONN_STYLE).select_option(style)
        self.wait_frames(2)

    # -- 2D Canvas Actions & Inspection -------------------------------------

    def boxes_2d(self) -> Locator:
        return self.by_testid(Selectors.CANVAS_2D).locator("[data-box-id]")

    def box_2d(self, box_id: str) -> Locator:
        return self.by_testid(Selectors.CANVAS_2D).locator(f'[data-box-id="{box_id}"]')

    def box_ids_2d(self) -> list[str]:
        return self.boxes_2d().evaluate_all("(els) => els.map(e => e.getAttribute('data-box-id'))")

    def connectors_2d(self) -> Locator:
        return self.by_testid(Selectors.CANVAS_2D).locator("[data-connector-id]")

    def connector_2d(self, conn_id: str) -> Locator:
        return self.by_testid(Selectors.CANVAS_2D).locator(f'[data-connector-id="{conn_id}"]')

    def connector_ids_2d(self) -> list[str]:
        return self.connectors_2d().evaluate_all("(els) => els.map(e => e.getAttribute('data-connector-id'))")

    def create_box_2d(self, offset_x: float = 400.0, offset_y: float = 300.0) -> str:
        before = set(self.box_ids_2d())
        self.select_tool(Selectors.TOOL_ADD_BOX)
        bbox = self.by_testid(Selectors.CANVAS_2D).bounding_box()
        assert bbox is not None, "canvas-2d has no bounding box"
        self.page.mouse.click(bbox["x"] + offset_x, bbox["y"] + offset_y)
        self.wait_frames(2)
        after = set(self.box_ids_2d())
        created = list(after - before)
        assert len(created) == 1, f"Expected 1 new box in 2D, got {created}"
        return created[0]

    def select_box_2d(self, box_id: str) -> None:
        self.select_tool(Selectors.TOOL_SELECT)
        loc = self.box_2d(box_id)
        expect(loc).to_be_visible()
        loc.click()
        self.wait_frames(1)

    def drag_box_2d(self, box_id: str, dx: float, dy: float) -> None:
        self.select_tool(Selectors.TOOL_SELECT)
        bbox = self.box_2d(box_id).bounding_box()
        assert bbox is not None, f"2D box {box_id!r} has no bounding box"
        sx = bbox["x"] + bbox["width"] / 2.0
        sy = bbox["y"] + bbox["height"] / 2.0
        self.page.mouse.move(sx, sy)
        self.page.mouse.down()
        self.page.mouse.move(sx + dx, sy + dy, steps=10)
        self.page.mouse.up()
        self.wait_frames(2)

    def edit_box_text_2d(self, box_id: str, new_text: str) -> None:
        self.select_tool(Selectors.TOOL_SELECT)
        loc = self.box_2d(box_id)
        expect(loc).to_be_visible()
        loc.dblclick()
        self.wait_frames(1)
        editor = self.by_testid(Selectors.CANVAS_2D).locator("textarea, input").first
        if editor.count() == 0 or not editor.is_visible():
            editor = self.page.locator("textarea:focus, input:focus").first
        expect(editor).to_be_visible()
        tag = editor.evaluate("el => el.tagName.toLowerCase()")
        editor.fill(new_text)
        if tag == "textarea":
            editor.press("Control+Enter")
            if editor.count() > 0 and editor.is_visible():
                editor.blur()
        else:
            editor.press("Enter")
            if editor.count() > 0 and editor.is_visible():
                editor.blur()
        self.wait_frames(2)

    def connect_boxes_2d(self, source_id: str, target_id: str) -> str | None:
        before = set(self.connector_ids_2d())
        self.select_tool(Selectors.TOOL_CONNECT)
        self.box_2d(source_id).click()
        self.wait_frames(1)
        self.box_2d(target_id).click()
        self.wait_frames(2)
        after = set(self.connector_ids_2d())
        created = list(after - before)
        return created[0] if len(created) == 1 else None

    def select_connector_2d(self, conn_id: str) -> None:
        self.select_tool(Selectors.TOOL_SELECT)
        loc = self.connector_2d(conn_id)
        expect(loc).to_be_visible()
        loc.click(force=True)
        self.wait_frames(1)

    def pan_2d(self, dx: float, dy: float) -> None:
        canvas_box = self.by_testid(Selectors.CANVAS_2D).bounding_box()
        assert canvas_box is not None
        # Choose a point near top-left edge less likely to hit a centered box
        sx = canvas_box["x"] + 24.0
        sy = canvas_box["y"] + 24.0
        if self.boxes_2d().count() > 0:
            ref_before = self.boxes_2d().first.bounding_box()
        else:
            ref_before = None

        # Try Space+drag first (Miro-style pan), then empty-canvas drag
        self.select_tool(Selectors.TOOL_SELECT)
        self.page.keyboard.down("Space")
        try:
            self.page.mouse.move(sx, sy)
            self.page.mouse.down()
            self.page.mouse.move(sx + dx, sy + dy, steps=8)
            self.page.mouse.up()
        finally:
            self.page.keyboard.up("Space")
        self.wait_frames(2)

        if ref_before is not None:
            ref_after = self.boxes_2d().first.bounding_box()
            if ref_after and abs(ref_after["x"] - ref_before["x"]) < 1.0 and abs(ref_after["y"] - ref_before["y"]) < 1.0:
                self.page.mouse.move(sx, sy)
                self.page.mouse.down()
                self.page.mouse.move(sx + dx, sy + dy, steps=8)
                self.page.mouse.up()
                self.wait_frames(2)

    def zoom_2d(self, delta_y: float, steps: int = 1) -> None:
        canvas_box = self.by_testid(Selectors.CANVAS_2D).bounding_box()
        assert canvas_box is not None
        self.page.mouse.move(canvas_box["x"] + canvas_box["width"] / 2.0, canvas_box["y"] + canvas_box["height"] / 2.0)
        for _ in range(steps):
            self.page.mouse.wheel(0, delta_y)
            self.wait_frames(1)

    def get_connector_endpoints_2d(self, conn_id: str) -> dict[str, Any] | None:
        return self.connector_2d(conn_id).evaluate(
            """(el) => {
                const svgEl = (el.tagName && ['path','line','polyline'].includes(el.tagName.toLowerCase()))
                    ? el
                    : el.querySelector('path, line, polyline');
                if (!svgEl) return null;
                const tag = svgEl.tagName.toLowerCase();
                const ctm = svgEl.getScreenCTM();
                const toScreen = (pt) => {
                    if (!ctm) return { x: pt.x, y: pt.y };
                    return {
                        x: pt.x * ctm.a + pt.y * ctm.c + ctm.e,
                        y: pt.x * ctm.b + pt.y * ctm.d + ctm.f,
                    };
                };
                if (tag === 'line') {
                    const p1 = toScreen({ x: parseFloat(svgEl.getAttribute('x1') || '0'), y: parseFloat(svgEl.getAttribute('y1') || '0') });
                    const p2 = toScreen({ x: parseFloat(svgEl.getAttribute('x2') || '0'), y: parseFloat(svgEl.getAttribute('y2') || '0') });
                    return {
                        x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
                        d: '', markerStart: svgEl.getAttribute('marker-start') || '',
                        markerEnd: svgEl.getAttribute('marker-end') || '',
                        strokeDasharray: svgEl.getAttribute('stroke-dasharray') || '',
                    };
                }
                if (typeof svgEl.getTotalLength === 'function') {
                    const total = svgEl.getTotalLength();
                    const raw1 = svgEl.getPointAtLength(0);
                    const raw2 = svgEl.getPointAtLength(total);
                    const p1 = toScreen(raw1);
                    const p2 = toScreen(raw2);
                    return {
                        x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
                        d: svgEl.getAttribute('d') || '',
                        markerStart: svgEl.getAttribute('marker-start') || '',
                        markerEnd: svgEl.getAttribute('marker-end') || '',
                        strokeDasharray: svgEl.getAttribute('stroke-dasharray') || '',
                    };
                }
                return null;
            }"""
        )

    # -- 3D Canvas & WebGL Actions ------------------------------------------

    def webgl_canvas(self) -> Locator:
        c3d = self.by_testid(Selectors.CANVAS_3D)
        tag = c3d.evaluate("(el) => el.tagName.toLowerCase()")
        if tag == "canvas":
            return c3d
        return c3d.locator("canvas").first

    def assert_webgl_active(self) -> dict[str, Any]:
        canvas = self.webgl_canvas()
        expect(canvas).to_be_visible()
        info = canvas.evaluate(
            """(c) => {
                const gl = c.getContext('webgl2') || c.getContext('webgl') || c.getContext('experimental-webgl');
                return {
                    width: c.width,
                    height: c.height,
                    hasContext: Boolean(gl),
                    isLost: gl ? gl.isContextLost() : true,
                    renderer: gl ? String(gl.getParameter(gl.RENDERER)) : '',
                };
            }"""
        )
        assert info["hasContext"] and not info["isLost"], f"WebGL context inactive or lost: {info}"
        assert info["width"] > 0 and info["height"] > 0, f"WebGL canvas zero-sized: {info}"
        return info

    def canvas_3d_png(self) -> bytes:
        return self.webgl_canvas().screenshot()

    def click_camera_preset(self, preset: str) -> bool:
        preset_norm = preset.strip().lower()
        candidate_testids = {
            "front": ["btn-camera-front", "camera-front", "preset-front"],
            "top": ["btn-camera-top", "camera-top", "preset-top"],
            "iso": ["btn-camera-iso", "camera-iso", "preset-iso"],
        }
        key = "front" if "front" in preset_norm or "xy" in preset_norm else ("top" if "top" in preset_norm or "xz" in preset_norm else "iso")
        for tid in candidate_testids[key]:
            loc = self.by_testid(tid)
            if loc.count() > 0 and loc.first.is_visible():
                loc.first.click()
                self.wait_frames(3)
                return True

        label_regex = {
            "front": r"front|xy",
            "top": r"top|xz",
            "iso": r"iso|isometric",
        }[key]
        btn = self.page.locator("button").filter(has_text=re_compile_ci(label_regex)).first
        if btn.count() > 0 and btn.is_visible():
            btn.click()
            self.wait_frames(3)
            return True
        return False

    def select_box_3d(self, box_id: str, doc: dict[str, Any] | None = None) -> None:
        # 1) Direct [data-box-id] if exposed in 3D screen-projected DOM or accessible list
        dom_hit = self.page.locator(f'[data-box-id="{box_id}"]')
        if dom_hit.count() > 0 and dom_hit.first.is_visible():
            dom_hit.first.click()
            self.wait_frames(2)
            return

        # 2) Deterministic Front XY + Fit raycast click on WebGL canvas
        self.select_tool(Selectors.TOOL_SELECT)
        self.click_camera_preset("front")
        self.fit()
        cbox = self.webgl_canvas().bounding_box()
        assert cbox is not None, "WebGL canvas has no bounding box"

        if doc and box_id in doc.get("boxes", {}) and len(doc["boxes"]) > 1:
            boxes = list(doc["boxes"].values())
            xs = [float(b["x"]) for b in boxes]
            ys = [float(b["y"]) for b in boxes]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            target = doc["boxes"][box_id]
            nx = 0.5 if max_x == min_x else (float(target["x"]) - min_x) / (max_x - min_x)
            ny = 0.5 if max_y == min_y else (max_y - float(target["y"])) / (max_y - min_y)
            # Fit leaves a margin around bounds (~15%-20%)
            click_x = cbox["x"] + cbox["width"] * (0.2 + 0.6 * nx)
            click_y = cbox["y"] + cbox["height"] * (0.2 + 0.6 * ny)
            self.page.mouse.click(click_x, click_y)
        else:
            self.page.mouse.click(cbox["x"] + cbox["width"] / 2.0, cbox["y"] + cbox["height"] / 2.0)
        self.wait_frames(2)

    def create_box_3d(self, offset_x: float = 400.0, offset_y: float = 300.0) -> None:
        self.select_tool(Selectors.TOOL_ADD_BOX)
        cbox = self.webgl_canvas().bounding_box()
        assert cbox is not None
        self.page.mouse.click(cbox["x"] + offset_x, cbox["y"] + offset_y)
        self.wait_frames(2)

    def _box_3d_screen_point(self, box_id: str, doc: dict[str, Any] | None = None) -> tuple[float, float]:
        dom_hit = self.page.locator(f'[data-box-id="{box_id}"]')
        if dom_hit.count() > 0 and dom_hit.first.is_visible():
            bbox = dom_hit.first.bounding_box()
            assert bbox is not None
            return bbox["x"] + bbox["width"] / 2.0, bbox["y"] + bbox["height"] / 2.0
        cbox = self.webgl_canvas().bounding_box()
        assert cbox is not None
        if doc and box_id in doc.get("boxes", {}) and len(doc["boxes"]) > 1:
            boxes = list(doc["boxes"].values())
            xs = [float(b["x"]) for b in boxes]
            ys = [float(b["y"]) for b in boxes]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            target = doc["boxes"][box_id]
            nx = 0.5 if max_x == min_x else (float(target["x"]) - min_x) / (max_x - min_x)
            ny = 0.5 if max_y == min_y else (max_y - float(target["y"])) / (max_y - min_y)
            return (
                cbox["x"] + cbox["width"] * (0.2 + 0.6 * nx),
                cbox["y"] + cbox["height"] * (0.2 + 0.6 * ny),
            )
        return cbox["x"] + cbox["width"] / 2.0, cbox["y"] + cbox["height"] / 2.0

    def connect_boxes_3d(self, source_id: str, target_id: str, doc: dict[str, Any] | None = None) -> None:
        self.click_camera_preset("front")
        self.fit()
        self.select_tool(Selectors.TOOL_CONNECT)
        sx, sy = self._box_3d_screen_point(source_id, doc=doc)
        tx, ty = self._box_3d_screen_point(target_id, doc=doc)
        self.page.mouse.click(sx, sy)
        self.wait_frames(1)
        self.page.mouse.click(tx, ty)
        self.wait_frames(2)

    def select_connector_3d(self, conn_id: str, doc: dict[str, Any] | None = None) -> None:
        dom_hit = self.page.locator(f'[data-connector-id="{conn_id}"]')
        if dom_hit.count() > 0 and dom_hit.first.is_visible():
            self.select_tool(Selectors.TOOL_SELECT)
            dom_hit.first.click(force=True)
            self.wait_frames(2)
            return
        self.select_tool(Selectors.TOOL_SELECT)
        self.click_camera_preset("front")
        self.fit()
        if doc and conn_id in doc.get("connectors", {}):
            conn = doc["connectors"][conn_id]
            x1, y1 = self._box_3d_screen_point(conn["sourceId"], doc=doc)
            x2, y2 = self._box_3d_screen_point(conn["targetId"], doc=doc)
            self.page.mouse.click((x1 + x2) / 2.0, (y1 + y2) / 2.0)
            self.wait_frames(2)
            return
        cbox = self.webgl_canvas().bounding_box()
        assert cbox is not None
        self.page.mouse.click(cbox["x"] + cbox["width"] / 2.0, cbox["y"] + cbox["height"] / 2.0)
        self.wait_frames(2)

    def drag_box_3d(self, box_id: str, dx: float, dy: float, doc: dict[str, Any] | None = None) -> None:
        self.select_tool(Selectors.TOOL_SELECT)
        self.click_camera_preset("front")
        self.fit()
        dom_hit = self.page.locator(f'[data-box-id="{box_id}"]')
        if dom_hit.count() > 0 and dom_hit.first.is_visible():
            bbox = dom_hit.first.bounding_box()
            assert bbox is not None
            sx = bbox["x"] + bbox["width"] / 2.0
            sy = bbox["y"] + bbox["height"] / 2.0
        else:
            cbox = self.webgl_canvas().bounding_box()
            assert cbox is not None
            if doc and box_id in doc.get("boxes", {}) and len(doc["boxes"]) > 1:
                boxes = list(doc["boxes"].values())
                xs = [float(b["x"]) for b in boxes]
                ys = [float(b["y"]) for b in boxes]
                min_x, max_x = min(xs), max(xs)
                min_y, max_y = min(ys), max(ys)
                target = doc["boxes"][box_id]
                nx = 0.5 if max_x == min_x else (float(target["x"]) - min_x) / (max_x - min_x)
                ny = 0.5 if max_y == min_y else (max_y - float(target["y"])) / (max_y - min_y)
                sx = cbox["x"] + cbox["width"] * (0.2 + 0.6 * nx)
                sy = cbox["y"] + cbox["height"] * (0.2 + 0.6 * ny)
            else:
                sx = cbox["x"] + cbox["width"] / 2.0
                sy = cbox["y"] + cbox["height"] / 2.0

        self.page.mouse.move(sx, sy)
        self.page.mouse.down()
        self.page.mouse.move(sx + dx, sy + dy, steps=10)
        self.page.mouse.up()
        self.wait_frames(2)

    def orbit_3d(self, dx: float, dy: float) -> None:
        self.select_tool(Selectors.TOOL_SELECT)
        cbox = self.webgl_canvas().bounding_box()
        assert cbox is not None
        sx = cbox["x"] + 30.0
        sy = cbox["y"] + 30.0
        self.page.mouse.move(sx, sy)
        self.page.mouse.down()
        self.page.mouse.move(sx + dx, sy + dy, steps=10)
        self.page.mouse.up()
        self.wait_frames(2)

    def pan_3d(self, dx: float, dy: float) -> None:
        cbox = self.webgl_canvas().bounding_box()
        assert cbox is not None
        sx = cbox["x"] + 40.0
        sy = cbox["y"] + 40.0
        self.page.mouse.move(sx, sy)
        self.page.mouse.down(button="right")
        self.page.mouse.move(sx + dx, sy + dy, steps=8)
        self.page.mouse.up(button="right")
        self.wait_frames(2)

    def zoom_3d(self, delta_y: float, steps: int = 1) -> None:
        cbox = self.webgl_canvas().bounding_box()
        assert cbox is not None
        self.page.mouse.move(cbox["x"] + cbox["width"] / 2.0, cbox["y"] + cbox["height"] / 2.0)
        for _ in range(steps):
            self.page.mouse.wheel(0, delta_y)
            self.wait_frames(1)


def re_compile_ci(pattern: str):
    import re

    return re.compile(pattern, re.IGNORECASE)
