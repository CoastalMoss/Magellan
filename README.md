<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="assets/logo.png" />
    <img src="assets/logo.png" alt="Magellan" width="280" />
  </picture>
</p>

# Magellan — Interactive 2D/3D Mind-Map Canvas

Magellan is a zero-build browser-native web application for creating mind maps with styled text boxes and dynamic connectors in both a **2D Miro-like canvas** and a **3D Three.js spatial canvas**, supporting **bidirectional 2D ↔ 3D mode switching** with coplanar layout conversion and AABB collision checking.

---

## Features

- **Dual-mode Mind-Map Editing (2D & 3D)**:
  - **2D Mode**: Crisp SVG + HTML canvas with adaptive grid, smooth pan/zoom/fit, multi-select, 8-handle resizing, inline `<textarea>` editing, and orthogonal/straight connectors with live re-anchoring.
  - **3D Mode**: WebGL Three.js scene (`OrbitControls` + `CanvasTexture` extruded boxes + 3D connectors/arrowheads/labels), floating camera preset HUD (`Front XY`, `Top XZ`, `Iso 3D`), active-plane dragging, normal/Z-depth dragging, and inline 3D text editing.
- **Bidirectional 2D ↔ 3D Conversion**:
  - **2D → 3D (Coplanar Conversion)**: Maps all 2D boxes onto a single 3D plane (`xy` default at `z = planeOffset`, plus `xz` and `yz`) while preserving relative layout, box sizes, colors, and connectors.
  - **3D → 2D (Projection Squash & Collision Check)**: Projects all 3D boxes onto the selected projection plane (`xy`, `xz`, or `yz`). If no boxes overlap (`overlap > 1e-6`; flush edge-touching is allowed), squashes cleanly into 2D mode. If any pair collides, conversion is **blocked**, the 3D layout and undo history remain untouched, colliding boxes are highlighted in red in 3D, and the **Collision Modal** lists every colliding pair and overlap dimensions.
- **9 Box Shapes & Rich Inspector**: `rounded`, `rect`, `circle`, `diamond`, `hexagon`, `pentagon`, `cylinder`, `sticky`, and `text` (borderless/transparent), plus fill/border/text colors, font size, coordinates (`X`, `Y`, `Z`), and dimensions (`Width`, `Height`).
- **Connectors**: Solid, dashed, and dotted styles; orthogonal or straight routing; `end`, `both`, or `none` arrowheads; custom labels and colors; cascading deletion when an endpoint box is removed.
- **Persistence & Sample Maps**: Automatic `localStorage` autosave (`mappa3d_doc`), JSON Export/Import with schema validation, 100-step Undo/Redo history, and 9 built-in sample maps.

---

## Architecture & Stack

- **Frontend**: Zero-build ES6+ modules + HTML5 + CSS3 with vendored Three.js (`vendor/three/three.module.js`, `OrbitControls.js`).
  - `src/core/`: Pure domain/geometry modules (`model.js`, `transforms.js`, `collision.js`, `connectors.js`, `history.js`).
  - `src/editor2d/`: 2D viewport (`Canvas2D.js`, `TextEditOverlay.js`).
  - `src/editor3d/`: 3D WebGL viewport (`Scene3D.js`, `BoxMesh3D.js`, `Connector3D.js`, `Interaction3D.js`, `TextEditOverlay3D.js`).
  - `src/ui/`: Shared UI (`Toolbar.js`, `Inspector.js`, `CollisionModal.js`).
  - `src/samples/`: Built-in sample map presets (`sampleMaps.js`, plus standalone JSON exports in `samples/`).
  - `src/main.js`: Application controller, mode switching, history, and `localStorage` persistence.
- **Server & Tests**: Python 3.12 static server (`scripts/serve.py`) + `pytest` + Playwright (`channel="msedge"` with SwiftShader WebGL).

---

## Controls

### 2D Mode Controls
- **Pan**: Drag empty canvas, `Space` + left-drag, or middle-mouse drag.
- **Zoom**: Mouse wheel (zooms toward cursor).
- **Create Box**: Select **Add Box** and click canvas, or double-click empty canvas in **Select** mode.
- **Select / Multi-Select**: Click a box or connector; `Shift` + click boxes to toggle multi-selection.
- **Move / Resize**: Drag box body to move; drag any of the 8 corner/edge handles to resize.
- **Inline Text Edit**: Double-click a box, or select a single box and press `Enter`. `Enter` / `Ctrl+Enter` / blur commits; `Shift+Enter` inserts a newline.
- **Connect Boxes**: Select **Connect**, then click source box → target box (or drag from source to target).

### 3D Mode Controls
- **Orbit**: Left-drag on empty canvas.
- **Pan**: Right-drag on empty canvas.
- **Zoom**: Mouse wheel.
- **Camera Presets**: Floating HUD buttons **Front XY**, **Top XZ**, **Iso 3D**, or toolbar **Fit**.
- **Move on Active Plane**: Drag a box on its body to move parallel to the active plane (`xy`, `xz`, or `yz`).
- **Move Along Depth / Normal Axis (Z-Depth)**:
  - Drag the blue **Z-depth handle** protruding from a selected box (visible in oblique/Iso views), **or**
  - Hold `Shift` + left-drag on any box (works in any view, including head-on Front XY).
- **Resize Box**: Drag any of the 4 corner resize handles on a selected box.
- **Inline Text Edit**: Double-click a box, or select a single box and press `Enter` (`Enter` commits, `Shift+Enter` newline, `Escape` cancels without changes).
- **Connect Boxes**: Select **Connect** and click source box → target box.

### Keyboard Shortcuts
- `Delete` / `Backspace`: Delete selected box(es) or connector (disabled while editing text or when the Collision Modal is open).
- `Ctrl+Z` / `Cmd+Z`: Undo.
- `Ctrl+Y` / `Ctrl+Shift+Z` / `Cmd+Shift+Z`: Redo.
- `Escape`: Dismiss Collision Modal, cancel 3D inline text edit, or exit **Connect**/**Add Box** tool back to **Select**.

---

## Bidirectional 2D ↔ 3D & Collision Blocking

1. **Plane Selector (`XY (Front)`, `XZ (Top)`, `YZ (Side)`)**: Chooses the projection plane used for both 2D→3D coplanar placement and 3D→2D squashing. `planeOffset` is preserved across conversions.
2. **Switching `2D → 3D`**: Places all boxes coplanar on the active plane at `planeOffset` while keeping connectors intact.
3. **Switching `3D → 2D`**:
   - **Non-colliding**: All boxes are projected onto the single 2D plane and mode switches to `2D`.
   - **Colliding**: Mode stays `3D`, all 3D coordinates and undo history remain unchanged, colliding boxes highlight in red, and the **Collision Modal** opens listing each colliding pair (`Label A ↔ Label B`, overlap width/height, overlap area). Dismissing the modal (button, backdrop click, or `Escape`) or moving/deleting/switching planes clears the highlight.

---

## Built-in Sample Maps

Selectable from the toolbar **Sample Map** dropdown (standalone JSON files in `samples/`):
1. `screenshot-2d` — Pipeline diagram
2. `themis-1-2d` — Flowchart
3. `themis-2-2d` — Alignment diagram
4. `screenshot-3d-noncolliding` — 3D depth-layered pipeline (squashes cleanly to 2D)
5. `themis-1-3d-noncolliding` — 3D depth-layered flowchart (squashes cleanly to 2D)
6. `themis-2-3d-noncolliding` — 3D depth-layered alignment map (squashes cleanly to 2D)
7. `screenshot-3d-colliding` — 3D pipeline with 2 colliding pairs on XY squash
8. `themis-1-3d-colliding` — 3D flowchart with 1 colliding pair on XY squash
9. `themis-2-3d-colliding` — 3D alignment map with sticky-note overlap (`Sentence ID` ↔ `Check matching algorithm!`)

---

## Running the App

Start the local HTTP server from the repository root:

```powershell
python scripts/serve.py --port 8080
```

Then open `http://127.0.0.1:8080/index.html` in a modern WebGL-capable browser (e.g. Microsoft Edge or Chrome).

---

## Running Automated Tests

Use the Python virtual environment configured with `pytest` and `playwright`:

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\mappa3d-venv"
$env:PYTHONDONTWRITEBYTECODE = "1"

# Run full unit & integration test suite (M1–M4)
uv run --no-sync pytest tests/unit -v

# Run full end-to-end Playwright suite (Tiers 0–4)
uv run --no-sync pytest tests/e2e -v
```
