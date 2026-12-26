import { DEFAULT_SNAP } from '../core/model.js';
import { Guides3D } from './Guides3D.js';
import {
  THREE,
  OrbitControls,
  SCENE_SCALE,
  BoxManager3D,
  ConnectorManager3D,
  Interaction3D,
  TextEditOverlay3D,
  computeBoxScreenBounds,
} from './Interaction3D.js';

export { SCENE_SCALE };

function buildAdaptiveGridLines(gridSize = 20, halfExtentDoc = 2000) {
  const step = Math.max(1, gridSize);
  const halfSteps = Math.max(5, Math.min(200, Math.round(halfExtentDoc / step)));
  const extentWorld = halfSteps * step * SCENE_SCALE;
  const stepWorld = step * SCENE_SCALE;

  const positions = [];
  const colors = [];

  const minorColor = new THREE.Color(0xe2e8f0);
  const majorColor = new THREE.Color(0xcbd5e1);
  const axisColor = new THREE.Color(0x94a3b8);

  const pushSeg = (x1, z1, x2, z2, color) => {
    positions.push(x1, 0, z1, x2, 0, z2);
    colors.push(color.r, color.g, color.b, color.r, color.g, color.b);
  };

  for (let i = -halfSteps; i <= halfSteps; i += 1) {
    const coord = i * stepWorld;
    const color = i === 0 ? axisColor : i % 5 === 0 ? majorColor : minorColor;
    pushSeg(-extentWorld, coord, extentWorld, coord, color);
    pushSeg(coord, -extentWorld, coord, extentWorld, color);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  const material = new THREE.LineBasicMaterial({ vertexColors: true });
  const lines = new THREE.LineSegments(geometry, material);
  lines.raycast = () => {};
  return { lines, geometry, material };
}

const DEFAULT_UI_STATE = Object.freeze({
  selectedBoxIds: [],
  selectedConnectorId: null,
  activeTool: 'select',
  connectSourceId: null,
  collidingBoxIds: [],
  editingBoxId: null,
});

export class Scene3D {
  constructor(containerEl, callbacks = {}) {
    if (!containerEl) {
      throw new Error('Scene3D requires a valid container element.');
    }
    this.containerEl = containerEl;
    this.callbacks = callbacks;

    if (getComputedStyle(this.containerEl).position === 'static') {
      this.containerEl.style.position = 'relative';
    }

    const rect = this.containerEl.getBoundingClientRect();
    const initW = Math.max(1, Math.round(rect.width || this.containerEl.clientWidth || 800));
    const initH = Math.max(1, Math.round(rect.height || this.containerEl.clientHeight || 600));
    this._lastWidth = initW;
    this._lastHeight = initH;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xf8fafc);

    this.camera = new THREE.PerspectiveCamera(45, initW / initH, 0.05, 1000);
    this.camera.position.set(0, 0, 12);
    this.camera.up.set(0, 1, 0);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      preserveDrawingBuffer: true,
    });
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(initW, initH, false);
    Object.assign(this.renderer.domElement.style, {
      display: 'block',
      width: '100%',
      height: '100%',
      position: 'relative',
      zIndex: '1',
    });
    this.containerEl.appendChild(this.renderer.domElement);

    // Lighting
    this._ambientLight = new THREE.AmbientLight(0xffffff, 0.88);
    this._keyLight = new THREE.DirectionalLight(0xffffff, 0.48);
    this._keyLight.position.set(8, 12, 16);
    this._fillLight = new THREE.DirectionalLight(0xffffff, 0.22);
    this._fillLight.position.set(-8, -6, 10);
    this.scene.add(this._ambientLight, this._keyLight, this._fillLight);

    // Reference plane grid (excluded from interactive raycasting)
    this._gridGroup = new THREE.Group();
    this._lastGridSize = DEFAULT_SNAP.gridSize;
    const gridBuilt = buildAdaptiveGridLines(this._lastGridSize);
    this._gridLines = gridBuilt.lines;
    this._gridLinesGeom = gridBuilt.geometry;
    this._gridLinesMat = gridBuilt.material;
    this._planeGeom = new THREE.PlaneGeometry(40, 40);
    this._planeMat = new THREE.MeshBasicMaterial({
      color: 0x3b82f6,
      transparent: true,
      opacity: 0.04,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    this._planeMesh = new THREE.Mesh(this._planeGeom, this._planeMat);
    this._planeMesh.rotation.x = -Math.PI / 2;
    this._gridGroup.add(this._gridLines, this._planeMesh);
    this._applyGridTransform('xy', 0);
    this.scene.add(this._gridGroup);

    // Content groups
    this._boxesGroup = new THREE.Group();
    this._connectorsGroup = new THREE.Group();
    this._guidesGroup = new THREE.Group();
    this.scene.add(this._connectorsGroup, this._boxesGroup, this._guidesGroup);

    this.boxManager = new BoxManager3D(this._boxesGroup);
    this.connectorManager = new ConnectorManager3D(this._connectorsGroup);
    this.guides3d = new Guides3D(this._guidesGroup);

    // OrbitControls (damping disabled so presets & fit settle synchronously)
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = false;
    this.controls.screenSpacePanning = true;
    this.controls.minDistance = 0.5;
    this.controls.maxDistance = 500;
    this.controls.target.set(0, 0, 0);
    this.controls.update();

    this._onControlsChange = () => {
      this._renderNow();
    };
    this.controls.addEventListener('change', this._onControlsChange);

    // Screen-projected transparent hit layer for deterministic 3D selection & drag
    this._hitLayerActive = true;
    this._boxHitEls = new Map();
    this._connectorHitEls = new Map();
    this._hitLayerEl = document.createElement('div');
    this._hitLayerEl.className = 'editor3d-hit-layer';
    Object.assign(this._hitLayerEl.style, {
      position: 'absolute',
      inset: '0',
      pointerEvents: 'none',
      overflow: 'hidden',
      zIndex: '5',
    });
    this._onHitLayerWheel = (e) => {
      if (this._destroyed || !this.renderer?.domElement) return;
      const forwarded = new WheelEvent('wheel', {
        bubbles: true,
        cancelable: true,
        clientX: e.clientX,
        clientY: e.clientY,
        deltaX: e.deltaX,
        deltaY: e.deltaY,
        deltaZ: e.deltaZ,
        deltaMode: e.deltaMode,
        ctrlKey: e.ctrlKey,
        shiftKey: e.shiftKey,
        altKey: e.altKey,
        metaKey: e.metaKey,
      });
      if (!this.renderer.domElement.dispatchEvent(forwarded)) {
        e.preventDefault();
      }
    };
    this._hitLayerEl.addEventListener('wheel', this._onHitLayerWheel, { passive: false });
    this.containerEl.appendChild(this._hitLayerEl);

    // Floating camera HUD
    this._hudEl = this._createCameraHud();
    this.containerEl.appendChild(this._hudEl);

    // Text editing overlay
    this._dismissedEditingBoxId = null;
    this.textOverlay = new TextEditOverlay3D(this.containerEl, this.camera, this.controls, {
      onCommit: (boxId, nextText) => {
        this._dismissedEditingBoxId = null;
        this.callbacks?.onEditText?.(boxId, nextText);
      },
      onCancel: (boxId) => {
        this._dismissedEditingBoxId = boxId;
        this.callbacks?.onEditText?.(boxId, null);
      },
    });

    this._doc = null;
    this._uiState = { ...DEFAULT_UI_STATE };
    this._destroyed = false;
    this._rafId = null;

    // Interactions
    this.interaction = new Interaction3D(this);

    // ResizeObserver (gracefully ignores 0x0)
    this._resizeObserver = new ResizeObserver((entries) => {
      if (this._destroyed) return;
      for (const entry of entries) {
        const w = Math.round(entry.contentRect.width);
        const h = Math.round(entry.contentRect.height);
        if (w <= 0 || h <= 0) continue;
        if (w !== this._lastWidth || h !== this._lastHeight) {
          this._lastWidth = w;
          this._lastHeight = h;
          this.camera.aspect = w / h;
          this.camera.updateProjectionMatrix();
          this.renderer.setSize(w, h, false);
        }
        this._renderNow();
      }
    });
    this._resizeObserver.observe(this.containerEl);

    this._renderNow();

    const hasWebGL = Boolean(this.renderer.getContext());
    this.callbacks?.onModeReady?.({ mode: '3d', webgl: hasWebGL });
  }

  _createCameraHud() {
    const hud = document.createElement('div');
    hud.className = 'editor3d-hud';
    Object.assign(hud.style, {
      position: 'absolute',
      top: '12px',
      right: '12px',
      display: 'flex',
      gap: '6px',
      padding: '4px 6px',
      borderRadius: '8px',
      background: 'rgba(255, 255, 255, 0.92)',
      border: '1px solid #cbd5e1',
      boxShadow: '0 2px 8px rgba(15, 23, 42, 0.08)',
      pointerEvents: 'auto',
      zIndex: '15',
    });

    const stopEvt = (e) => {
      e.stopPropagation();
    };
    hud.addEventListener('pointerdown', stopEvt);
    hud.addEventListener('mousedown', stopEvt);
    hud.addEventListener('dblclick', stopEvt);

    const presets = [
      { id: 'front', testId: 'btn-camera-front', label: 'Front XY' },
      { id: 'top', testId: 'btn-camera-top', label: 'Top XZ' },
      { id: 'iso', testId: 'btn-camera-iso', label: 'Iso 3D' },
    ];

    for (const p of presets) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('data-testid', p.testId);
      btn.textContent = p.label;
      Object.assign(btn.style, {
        padding: '4px 10px',
        fontSize: '12px',
        fontWeight: '600',
        fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
        color: '#1e293b',
        background: '#f1f5f9',
        border: '1px solid #cbd5e1',
        borderRadius: '6px',
        cursor: 'pointer',
      });
      btn.addEventListener('pointerdown', stopEvt);
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        this.setCameraPreset(p.id);
        if (e.detail > 0) {
          btn.blur();
        }
      });
      hud.appendChild(btn);
    }

    return hud;
  }

  _applyGridTransform(activePlane, planeOffset) {
    const offsetWorld = (planeOffset || 0) * SCENE_SCALE;
    if (activePlane === 'xz') {
      this._gridGroup.rotation.set(0, 0, 0);
      this._gridGroup.position.set(0, offsetWorld, 0);
    } else if (activePlane === 'yz') {
      this._gridGroup.rotation.set(0, 0, Math.PI / 2);
      this._gridGroup.position.set(offsetWorld, 0, 0);
    } else {
      this._gridGroup.rotation.set(Math.PI / 2, 0, 0);
      this._gridGroup.position.set(0, 0, offsetWorld);
    }
  }

  _openTextOverlay(box) {
    if (this._destroyed || !box) return;
    this._dismissedEditingBoxId = null;
    this.textOverlay?.open(box);
  }

  cancelTextEdit() {
    this._dismissedEditingBoxId = null;
    this.textOverlay?.cancel();
  }

  _syncSize() {
    if (this._destroyed || !this.containerEl || this.containerEl.hidden) return false;
    const rect = this.containerEl.getBoundingClientRect();
    const w = Math.round(rect.width);
    const h = Math.round(rect.height);
    if (w <= 0 || h <= 0) return false;
    if (w !== this._lastWidth || h !== this._lastHeight) {
      this._lastWidth = w;
      this._lastHeight = h;
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h, false);
      return true;
    }
    return false;
  }

  setHitLayerActive(active) {
    this._hitLayerActive = Boolean(active);
    if (!this._hitLayerActive) {
      this._clearHitTargets();
    } else {
      this._updateHitTargets();
    }
  }

  _clearHitTargets() {
    if (this._hitLayerEl) {
      this._hitLayerEl.innerHTML = '';
    }
    this._boxHitEls?.clear();
    this._connectorHitEls?.clear();
  }

  _updateHitTargets() {
    if (
      this._destroyed ||
      !this._hitLayerEl ||
      !this._hitLayerActive ||
      !this._doc ||
      this._doc.mode !== '3d' ||
      this.containerEl.hidden
    ) {
      this._clearHitTargets();
      return;
    }

    const rect = this.containerEl.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) {
      this._clearHitTargets();
      return;
    }

    const activeBoxIds = new Set();
    const activeConnIds = new Set();
    const hitItems = [];
    const worldCenter = new THREE.Vector3();
    this.camera.updateMatrixWorld();

    for (const box of Object.values(this._doc.boxes)) {
      const b = this.getBoxScreenBounds(box.id);
      if (!b || !b.visible) continue;
      const bw = Math.max(8, Math.min(16, Math.round(b.width * 0.5)));
      const bh = Math.max(8, Math.min(16, Math.round(b.height * 0.5)));
      if (
        b.localCenterX < -bw / 2 ||
        b.localCenterX > rect.width + bw / 2 ||
        b.localCenterY < -bh / 2 ||
        b.localCenterY > rect.height + bh / 2
      ) {
        continue;
      }

      const left = Math.max(0, Math.min(rect.width - bw, Math.round(b.localCenterX - bw / 2)));
      const top = Math.max(0, Math.min(rect.height - bh, Math.round(b.localCenterY - bh / 2)));
      const entry = this.boxManager.get(box.id);
      const effectiveBox = entry ? entry.getEffectiveBox() : box;
      worldCenter.set(
        effectiveBox.x * SCENE_SCALE,
        effectiveBox.y * SCENE_SCALE,
        effectiveBox.z * SCENE_SCALE
      );
      const distSq = worldCenter.distanceToSquared(this.camera.position);
      hitItems.push({ kind: 'box', id: box.id, left, top, w: bw, h: bh, distSq });
    }

    for (const conn of Object.values(this._doc.connectors)) {
      const pt = this.getConnectorScreenPoint(conn.id);
      if (!pt || !pt.visible) continue;
      const size = 14;
      const localX = pt.x - rect.left;
      const localY = pt.y - rect.top;
      const left = Math.max(0, Math.min(rect.width - size, Math.round(localX - size / 2)));
      const top = Math.max(0, Math.min(rect.height - size, Math.round(localY - size / 2)));
      const worldPt = this.connectorManager.getScreenTargetPoint(conn.id);
      const distSq = worldPt ? worldPt.distanceToSquared(this.camera.position) : Infinity;
      hitItems.push({ kind: 'connector', id: conn.id, left, top, w: size, h: size, distSq });
    }

    // Sort farthest-to-closest jointly across boxes and connectors so closer entities stack on top.
    // On tie (coplanar), keep boxes above connectors.
    hitItems.sort((a, b) => {
      const diff = b.distSq - a.distSq;
      if (Math.abs(diff) > 1e-6) return diff;
      if (a.kind === b.kind) return 0;
      return a.kind === 'connector' ? -1 : 1;
    });

    hitItems.forEach((item, idx) => {
      let el;
      if (item.kind === 'box') {
        activeBoxIds.add(item.id);
        el = this._boxHitEls.get(item.id);
        if (!el) {
          el = document.createElement('div');
          el.className = 'editor3d-box-hit';
          el.setAttribute('data-box-id', item.id);
          Object.assign(el.style, {
            position: 'absolute',
            pointerEvents: 'auto',
            background: 'transparent',
          });
          this._hitLayerEl.appendChild(el);
          this._boxHitEls.set(item.id, el);
        }
      } else {
        activeConnIds.add(item.id);
        el = this._connectorHitEls.get(item.id);
        if (!el) {
          el = document.createElement('div');
          el.className = 'editor3d-connector-hit';
          el.setAttribute('data-connector-id', item.id);
          Object.assign(el.style, {
            position: 'absolute',
            pointerEvents: 'auto',
            background: 'transparent',
          });
          this._hitLayerEl.appendChild(el);
          this._connectorHitEls.set(item.id, el);
        }
      }
      el.style.zIndex = String(10 + idx);
      el.style.left = `${item.left}px`;
      el.style.top = `${item.top}px`;
      el.style.width = `${item.w}px`;
      el.style.height = `${item.h}px`;
    });

    for (const [id, el] of this._boxHitEls.entries()) {
      if (!activeBoxIds.has(id)) {
        el.remove();
        this._boxHitEls.delete(id);
      }
    }

    for (const [id, el] of this._connectorHitEls.entries()) {
      if (!activeConnIds.has(id)) {
        el.remove();
        this._connectorHitEls.delete(id);
      }
    }
  }

  render(doc, uiState = {}) {
    if (this._destroyed || !doc) return;
    this._syncSize();
    const rawUiState = uiState || {};
    this._doc = doc;
    this._uiState = { ...DEFAULT_UI_STATE, ...rawUiState };
    this.interaction?.syncState(doc, rawUiState);

    this._updateGridSize(doc.snap?.gridSize || DEFAULT_SNAP.gridSize);
    this._applyGridTransform(doc.activePlane || 'xy', doc.planeOffset || 0);
    this.boxManager.update(doc, this._uiState);
    this.connectorManager.update(doc, this._uiState);

    const nextEditingBoxId = this._uiState.editingBoxId || null;
    if (!nextEditingBoxId || nextEditingBoxId !== this._dismissedEditingBoxId) {
      this._dismissedEditingBoxId = null;
    }

    if (nextEditingBoxId && nextEditingBoxId !== this._dismissedEditingBoxId) {
      const editBox = doc.boxes[nextEditingBoxId];
      if (editBox && this.textOverlay.getEditingBoxId() !== editBox.id) {
        this.textOverlay.open(editBox);
      } else if (editBox) {
        this.textOverlay.reposition(editBox);
      }
    } else if (this.textOverlay.isOpen()) {
      const editingId = this.textOverlay.getEditingBoxId();
      const openBox = editingId ? doc.boxes[editingId] : null;
      if (openBox && nextEditingBoxId === editingId) {
        this.textOverlay.reposition(openBox);
      } else {
        this.textOverlay.cancel();
      }
    }

    this._renderNow();
  }

  _updateGridSize(gridSize) {
    const nextSize = Number.isFinite(gridSize) && gridSize > 0 ? gridSize : DEFAULT_SNAP.gridSize;
    if (nextSize === this._lastGridSize) return;
    this._lastGridSize = nextSize;
    if (this._gridLines) {
      this._gridGroup.remove(this._gridLines);
    }
    this._gridLinesGeom?.dispose();
    this._gridLinesMat?.dispose();

    const built = buildAdaptiveGridLines(nextSize);
    this._gridLines = built.lines;
    this._gridLinesGeom = built.geometry;
    this._gridLinesMat = built.material;
    this._gridGroup.add(this._gridLines);
  }

  setGuides(guides, context = {}) {
    if (this._destroyed) return;
    this.guides3d?.setGuides(guides, context);
    const count = Array.isArray(guides) ? guides.length : 0;
    this.containerEl.setAttribute('data-active-guides-count', String(count));
    this._renderNow();
  }

  clearGuides() {
    if (this._destroyed) return;
    this.guides3d?.clear();
    this.containerEl.setAttribute('data-active-guides-count', '0');
    this._renderNow();
  }

  getActiveGuides() {
    return this.guides3d ? this.guides3d.getActiveGuides() : [];
  }

  _applyBoxPreviewPosition(boxId, pos) {
    const entry = this.boxManager.get(boxId);
    if (!entry) return;
    entry.setPreviewPosition(pos.x, pos.y, pos.z);
    this.connectorManager.updateWithBoxOverrides(this._doc, this._uiState, {
      [boxId]: pos,
    });
    if (this.textOverlay.isOpen() && this.textOverlay.getEditingBoxId() === boxId) {
      this.textOverlay.reposition(entry.getEffectiveBox());
    }
    this._renderNow();
  }

  _applyMultiBoxPreviewPositions(updates) {
    if (!Array.isArray(updates) || updates.length === 0) return;
    const overrides = {};
    for (const item of updates) {
      const entry = this.boxManager.get(item.id);
      if (!entry) continue;
      entry.setPreviewPosition(item.x, item.y, item.z);
      overrides[item.id] = { x: item.x, y: item.y, z: item.z };
    }
    this.connectorManager.updateWithBoxOverrides(this._doc, this._uiState, overrides);
    this._renderNow();
  }

  _applyBoxPreviewSize(boxId, size) {
    const entry = this.boxManager.get(boxId);
    if (!entry) return;
    entry.setPreviewSize(size.width, size.height, size.depth);
    this.connectorManager.updateWithBoxOverrides(this._doc, this._uiState, {
      [boxId]: size,
    });
    this._renderNow();
  }

  _applyBoxPreviewTransform(boxId, patch) {
    const entry = this.boxManager.get(boxId);
    if (!entry) return;
    if (
      typeof patch.x === 'number' &&
      typeof patch.y === 'number' &&
      typeof patch.z === 'number'
    ) {
      entry.setPreviewPosition(patch.x, patch.y, patch.z);
    }
    if (
      typeof patch.width === 'number' &&
      typeof patch.height === 'number' &&
      typeof patch.depth === 'number'
    ) {
      entry.setPreviewSize(patch.width, patch.height, patch.depth);
    }
    this.connectorManager.updateWithBoxOverrides(this._doc, this._uiState, {
      [boxId]: patch,
    });
    this._renderNow();
  }

  _clearBoxPreview(boxId) {
    const entry = this.boxManager.get(boxId);
    if (!entry) return;
    entry.clearPreview();
    if (this._doc) {
      this.connectorManager.update(this._doc, this._uiState);
    }
    this._renderNow();
  }

  _clearMultiBoxPreviews(boxIds) {
    if (Array.isArray(boxIds)) {
      for (const id of boxIds) {
        this.boxManager.get(id)?.clearPreview();
      }
    }
    if (this._doc) {
      this.connectorManager.update(this._doc, this._uiState);
    }
    this._renderNow();
  }

  _computeContentWorldBounds() {
    if (!this._doc || Object.keys(this._doc.boxes).length === 0) {
      return null;
    }
    const bounds = new THREE.Box3();
    for (const box of Object.values(this._doc.boxes)) {
      const cx = box.x * SCENE_SCALE;
      const cy = box.y * SCENE_SCALE;
      const cz = box.z * SCENE_SCALE;
      const hw = (box.width * SCENE_SCALE) / 2;
      const hh = (box.height * SCENE_SCALE) / 2;
      const hd = (box.depth * SCENE_SCALE) / 2;
      bounds.expandByPoint(new THREE.Vector3(cx - hw, cy - hh, cz - hd));
      bounds.expandByPoint(new THREE.Vector3(cx + hw, cy + hh, cz + hd));
    }
    return bounds;
  }

  _frameBoundsAlongDirection(bounds, dir, padding = 1.28) {
    const center = bounds.getCenter(new THREE.Vector3());
    const min = bounds.min;
    const max = bounds.max;

    const unitDir = dir.clone().normalize();
    const forward = unitDir.clone().negate();
    let upRef = this.camera.up.clone().normalize();
    if (Math.abs(forward.dot(upRef)) > 0.999) {
      upRef = new THREE.Vector3(0, 0, -1);
    }
    const right = new THREE.Vector3().crossVectors(forward, upRef).normalize();
    const camUp = new THREE.Vector3().crossVectors(right, forward).normalize();

    let halfW = 0;
    let halfH = 0;
    let halfD = 0;
    const corner = new THREE.Vector3();
    for (const x of [min.x, max.x]) {
      for (const y of [min.y, max.y]) {
        for (const z of [min.z, max.z]) {
          corner.set(x - center.x, y - center.y, z - center.z);
          halfW = Math.max(halfW, Math.abs(corner.dot(right)));
          halfH = Math.max(halfH, Math.abs(corner.dot(camUp)));
          halfD = Math.max(halfD, Math.abs(corner.dot(unitDir)));
        }
      }
    }

    const vFov = THREE.MathUtils.degToRad(this.camera.fov);
    const tanHalfV = Math.tan(vFov / 2);
    const tanHalfH = tanHalfV * Math.max(this.camera.aspect || 1, 0.1);
    const dist = Math.max(
      Math.max(halfH / tanHalfV, halfW / tanHalfH) * padding + halfD,
      2.5
    );

    this.controls.target.copy(center);
    this.camera.position.copy(center).addScaledVector(unitDir, dist);
    this.controls.update();
    this.camera.updateMatrixWorld();
    this._renderNow();
  }

  fitToContent() {
    if (this._destroyed) return;
    this._syncSize();
    const bounds = this._computeContentWorldBounds();
    if (!bounds) {
      return;
    }
    const dir = new THREE.Vector3().subVectors(this.camera.position, this.controls.target);
    if (dir.lengthSq() < 1e-6) {
      dir.set(0, 0, 1);
    }
    this._frameBoundsAlongDirection(bounds, dir, 1.28);
  }

  setCameraPreset(preset) {
    if (this._destroyed) return;
    this._syncSize();
    let dir;
    if (preset === 'front') {
      this.camera.up.set(0, 1, 0);
      dir = new THREE.Vector3(0, 0, 1);
    } else if (preset === 'top') {
      this.camera.up.set(0, 1, 0);
      dir = new THREE.Vector3(0, 1, 1e-4).normalize();
    } else if (preset === 'iso') {
      this.camera.up.set(0, 1, 0);
      dir = new THREE.Vector3(0.58, 0.45, 0.68).normalize();
    } else {
      return;
    }

    const bounds = this._computeContentWorldBounds();
    if (bounds) {
      this._frameBoundsAlongDirection(bounds, dir, 1.28);
    } else {
      const center = new THREE.Vector3(0, 0, 0);
      this.controls.target.copy(center);
      this.camera.position.copy(center).addScaledVector(dir, 12);
      this.controls.update();
      this.camera.updateMatrixWorld();
      this._renderNow();
    }
  }

  getBoxScreenBounds(boxId) {
    if (this._destroyed || !this._doc) return null;
    const entry = this.boxManager.get(boxId);
    const box = entry ? entry.getEffectiveBox() : this._doc.boxes[boxId];
    if (!box) return null;
    return computeBoxScreenBounds(box, this.camera, this.containerEl);
  }

  getConnectorScreenPoint(connId) {
    if (this._destroyed || !this._doc) return null;
    const worldPt = this.connectorManager.getScreenTargetPoint(connId);
    if (!worldPt) return null;
    const rect = this.containerEl.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    this.camera.updateMatrixWorld();
    const v = worldPt.clone().project(this.camera);
    const localX = (v.x + 1) * 0.5 * rect.width;
    const localY = (-v.y + 1) * 0.5 * rect.height;
    return {
      x: rect.left + localX,
      y: rect.top + localY,
      visible: v.z <= 1 && localX >= 0 && localX <= rect.width && localY >= 0 && localY <= rect.height,
    };
  }

  getZHandleScreenPoint(boxId) {
    if (this._destroyed || !this._doc) return null;
    const entry = this.boxManager.get(boxId);
    if (!entry || !entry._handlesGroup.visible || entry._zHandlePickables.length < 2) {
      return null;
    }
    const rect = this.containerEl.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    this.scene.updateMatrixWorld(true);
    this.camera.updateMatrixWorld();
    const knob = entry._zHandlePickables[1];
    const worldPt = new THREE.Vector3();
    knob.getWorldPosition(worldPt);
    const v = worldPt.project(this.camera);
    const localX = (v.x + 1) * 0.5 * rect.width;
    const localY = (-v.y + 1) * 0.5 * rect.height;
    return {
      x: rect.left + localX,
      y: rect.top + localY,
      visible: v.z <= 1 && localX >= 0 && localX <= rect.width && localY >= 0 && localY <= rect.height,
    };
  }

  getResizeHandleScreenPoint(boxId, cornerX = 1, cornerY = 1) {
    if (this._destroyed || !this._doc) return null;
    const entry = this.boxManager.get(boxId);
    if (!entry || !entry._handlesGroup.visible) return null;
    const target = entry._resizeHandlePickables.find(
      (obj) => obj.userData.cornerX === cornerX && obj.userData.cornerY === cornerY
    );
    if (!target) return null;
    const rect = this.containerEl.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    this.scene.updateMatrixWorld(true);
    this.camera.updateMatrixWorld();
    const worldPt = new THREE.Vector3();
    target.getWorldPosition(worldPt);
    const v = worldPt.project(this.camera);
    const localX = (v.x + 1) * 0.5 * rect.width;
    const localY = (-v.y + 1) * 0.5 * rect.height;
    return {
      x: rect.left + localX,
      y: rect.top + localY,
      visible: v.z <= 1 && localX >= 0 && localX <= rect.width && localY >= 0 && localY <= rect.height,
    };
  }

  getCameraState() {
    return {
      position: {
        x: this.camera.position.x,
        y: this.camera.position.y,
        z: this.camera.position.z,
      },
      target: {
        x: this.controls.target.x,
        y: this.controls.target.y,
        z: this.controls.target.z,
      },
      up: {
        x: this.camera.up.x,
        y: this.camera.up.y,
        z: this.camera.up.z,
      },
      fov: this.camera.fov,
      zoom: this.camera.zoom,
    };
  }

  _renderNow() {
    if (this._destroyed) return;
    this.boxManager?.updateHandleOrientations(this.camera);
    this.guides3d?.updateCameraScale(this.camera, this._lastHeight);
    this.renderer.render(this.scene, this.camera);
    this._updateHitTargets();
    if (this.textOverlay && this.textOverlay.isOpen()) {
      const openBox = this._doc?.boxes?.[this.textOverlay.getEditingBoxId()];
      if (openBox) {
        this.textOverlay.reposition(openBox);
      }
    }
  }

  destroy() {
    if (this._destroyed) return;
    this._destroyed = true;

    if (this._rafId !== null) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }

    if (this._resizeObserver) {
      this._resizeObserver.disconnect();
      this._resizeObserver = null;
    }

    if (this.interaction) {
      this.interaction.destroy();
      this.interaction = null;
    }

    if (this.textOverlay) {
      this.textOverlay.destroy();
      this.textOverlay = null;
    }

    if (this.boxManager) {
      this.boxManager.dispose();
    }

    if (this.connectorManager) {
      this.connectorManager.dispose();
    }

    if (this.guides3d) {
      this.guides3d.dispose();
      this.guides3d = null;
    }

    if (this._gridLinesGeom) {
      this._gridLinesGeom.dispose();
    }
    if (this._gridLinesMat) {
      this._gridLinesMat.dispose();
    }
    if (this._planeGeom) {
      this._planeGeom.dispose();
    }
    if (this._planeMat) {
      this._planeMat.dispose();
    }

    if (this.controls) {
      this.controls.removeEventListener('change', this._onControlsChange);
      this.controls.dispose();
    }

    if (this.renderer) {
      this.renderer.dispose();
      if (this.renderer.domElement && this.renderer.domElement.parentNode === this.containerEl) {
        this.containerEl.removeChild(this.renderer.domElement);
      }
    }

    if (this._hitLayerEl) {
      this._hitLayerEl.removeEventListener('wheel', this._onHitLayerWheel);
      if (this._hitLayerEl.parentNode === this.containerEl) {
        this.containerEl.removeChild(this._hitLayerEl);
      }
      this._hitLayerEl = null;
    }
    this._boxHitEls?.clear();
    this._connectorHitEls?.clear();

    if (this._hudEl && this._hudEl.parentNode === this.containerEl) {
      this.containerEl.removeChild(this._hudEl);
    }

    this._doc = null;
    this._dismissedEditingBoxId = null;
  }
}
