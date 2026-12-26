import * as THREE from '../../vendor/three/three.module.js';
import { OrbitControls } from '../../vendor/three/OrbitControls.js';
import {
  BOX_MIN_DEPTH,
  BOX_MIN_HEIGHT,
  BOX_MIN_WIDTH,
  DEFAULT_SNAP,
  normalizeZero,
} from '../core/model.js';
import {
  DEFAULT_SNAP_THRESHOLD_PX,
  getBoxRect3D,
  getGroupBounds,
  snapDepth1D,
  snapMoveRect,
  snapResizeRect,
} from '../core/snapping.js';
import { SCENE_SCALE, BoxManager3D } from './BoxMesh3D.js';
import { ConnectorManager3D } from './Connector3D.js';
import { TextEditOverlay3D, computeBoxScreenBounds } from './TextEditOverlay3D.js';

export {
  THREE,
  OrbitControls,
  SCENE_SCALE,
  BoxManager3D,
  ConnectorManager3D,
  TextEditOverlay3D,
  computeBoxScreenBounds,
};

const DRAG_THRESHOLD_PX = 4;

function getPlaneNormalVector(activePlane) {
  if (activePlane === 'xz') return new THREE.Vector3(0, 1, 0);
  if (activePlane === 'yz') return new THREE.Vector3(1, 0, 0);
  return new THREE.Vector3(0, 0, 1);
}

function getNormalAxisKey(activePlane) {
  if (activePlane === 'xz') return 'y';
  if (activePlane === 'yz') return 'x';
  return 'z';
}

function getNormalSizeKey(activePlane) {
  if (activePlane === 'xz') return 'height';
  if (activePlane === 'yz') return 'width';
  return 'depth';
}

function applyPlaneDelta3D(box, du, dv, plane) {
  if (plane === 'xz') {
    return {
      x: roundCoord(box.x + du),
      y: normalizeZero(box.y),
      z: roundCoord(box.z + dv),
    };
  }
  if (plane === 'yz') {
    return {
      x: normalizeZero(box.x),
      y: roundCoord(box.y + dv),
      z: roundCoord(box.z + du),
    };
  }
  return {
    x: roundCoord(box.x + du),
    y: roundCoord(box.y + dv),
    z: normalizeZero(box.z),
  };
}

function isEditableElement(el) {
  if (!el || typeof el.tagName !== 'string') return false;
  const tag = el.tagName.toUpperCase();
  if (
    tag === 'INPUT' ||
    tag === 'TEXTAREA' ||
    tag === 'SELECT' ||
    tag === 'OPTION' ||
    tag === 'BUTTON' ||
    tag === 'A' ||
    Boolean(el.isContentEditable)
  ) {
    return true;
  }
  return typeof el.closest === 'function' && Boolean(el.closest('button, a, [contenteditable="true"]'));
}

function roundCoord(v) {
  return normalizeZero(Math.round(v * 1000) / 1000);
}

export class Interaction3D {
  constructor(scene3d) {
    this.scene3d = scene3d;
    this._raycaster = new THREE.Raycaster();
    this._ndc = new THREE.Vector2();

    this._gesture = null;
    this._pendingConnectSourceId = null;
    this._destroyed = false;

    this._onPointerDown = this._handlePointerDown.bind(this);
    this._onPointerMove = this._handlePointerMove.bind(this);
    this._onPointerUp = this._handlePointerUp.bind(this);
    this._onPointerCancel = this._handlePointerCancel.bind(this);
    this._onDblClick = this._handleDblClick.bind(this);
    this._onKeyDown = this._handleKeyDown.bind(this);
    this._onKeyUp = this._handleKeyUp.bind(this);

    const { containerEl } = this.scene3d;
    containerEl.addEventListener('pointerdown', this._onPointerDown, { capture: true });
    window.addEventListener('pointermove', this._onPointerMove);
    window.addEventListener('pointerup', this._onPointerUp);
    window.addEventListener('pointercancel', this._onPointerCancel);
    containerEl.addEventListener('dblclick', this._onDblClick);
    window.addEventListener('keydown', this._onKeyDown);
    window.addEventListener('keyup', this._onKeyUp);
  }

  _getSnapSettings() {
    const s = this._getDoc()?.snap;
    return {
      grid: s ? s.grid !== false : DEFAULT_SNAP.grid,
      guides: s ? s.guides !== false : DEFAULT_SNAP.guides,
      gridSize: Number.isFinite(s?.gridSize) && s.gridSize > 0 ? s.gridSize : DEFAULT_SNAP.gridSize,
    };
  }

  _computeWorldThresholdPx(worldPoint) {
    const rect = this.scene3d.containerEl.getBoundingClientRect();
    if (!rect || rect.height <= 0) return DEFAULT_SNAP_THRESHOLD_PX;
    const camDist = Math.max(0.1, this.scene3d.camera.position.distanceTo(worldPoint));
    const fovRad = THREE.MathUtils.degToRad(this.scene3d.camera.fov || 45);
    const worldPerPx = (2 * camDist * Math.tan(fovRad / 2)) / rect.height;
    const docPxPerScreenPx = worldPerPx / SCENE_SCALE;
    return Math.max(2, DEFAULT_SNAP_THRESHOLD_PX * docPxPerScreenPx);
  }

  _getDoc() {
    return this.scene3d._doc;
  }

  _getUiState() {
    return this.scene3d._uiState;
  }

  _getActiveTool() {
    return this._getUiState().activeTool || 'select';
  }

  syncState(doc, uiState) {
    if (this._destroyed) return;
    if (
      uiState?.activeTool !== 'connect' ||
      uiState?.connectSourceId === null ||
      (this._pendingConnectSourceId && !doc?.boxes?.[this._pendingConnectSourceId])
    ) {
      this._pendingConnectSourceId = null;
    }
  }

  _getPointerNDC(clientX, clientY) {
    const rect = this.scene3d.containerEl.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    this._ndc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
    this._ndc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
    return rect;
  }

  _castRay(clientX, clientY, targets) {
    if (!targets || targets.length === 0) return null;
    const rect = this._getPointerNDC(clientX, clientY);
    if (!rect) return null;
    this.scene3d.camera.updateMatrixWorld();
    this._raycaster.setFromCamera(this._ndc, this.scene3d.camera);
    const hits = this._raycaster.intersectObjects(targets, false);
    return hits.length > 0 ? hits[0] : null;
  }

  _pickEntity(clientX, clientY, { domBoxId = null, domConnId = null } = {}) {
    const doc = this._getDoc();
    const tool = this._getActiveTool();
    const { zHandles, resizeHandles, boxes } = this.scene3d.boxManager.getPickables(tool);
    const connectors = this.scene3d.connectorManager.getPickables();

    if (tool === 'select') {
      const activePlane = doc?.activePlane || 'xy';
      const normalVec = getPlaneNormalVector(activePlane);
      const camDir = this.scene3d.camera.getWorldDirection(new THREE.Vector3());
      const headOnNormal = Math.abs(camDir.dot(normalVec)) >= 0.96;

      if (!headOnNormal) {
        const zHit = this._castRay(clientX, clientY, zHandles);
        if (zHit) return { kind: 'z-handle', boxId: zHit.object.userData.boxId, hit: zHit };
      }

      const rHit = this._castRay(clientX, clientY, resizeHandles);
      if (rHit) {
        return {
          kind: 'resize-handle',
          boxId: rHit.object.userData.boxId,
          cornerX: rHit.object.userData.cornerX,
          cornerY: rHit.object.userData.cornerY,
          face: rHit.object.userData.face || 'xy',
          hit: rHit,
        };
      }
    }

    const bHit = this._castRay(clientX, clientY, boxes);
    const cHit = tool === 'select' ? this._castRay(clientX, clientY, connectors) : null;

    if (tool === 'select') {
      if (bHit && cHit) {
        const bBoxId = bHit.object.userData.boxId;
        const cConnId = cHit.object.userData.connectorId;
        const conn = doc?.connectors?.[cConnId];
        const isAttachedToHitBox = Boolean(
          conn && (conn.sourceId === bBoxId || conn.targetId === bBoxId)
        );
        const cEffectiveDist = cHit.object.isSprite ? cHit.distance : cHit.distance + 0.1;
        if (!isAttachedToHitBox && cEffectiveDist < bHit.distance) {
          return { kind: 'connector', connectorId: cConnId, hit: cHit };
        }
        return { kind: 'box', boxId: bBoxId, hit: bHit };
      }

      if (cHit && !bHit) {
        return {
          kind: 'connector',
          connectorId: cHit.object.userData.connectorId,
          hit: cHit,
        };
      }

      if (bHit && !cHit) {
        if (domConnId && doc?.connectors?.[domConnId]) {
          const conn = doc.connectors[domConnId];
          const bBoxId = bHit.object.userData.boxId;
          const isAttached = conn.sourceId === bBoxId || conn.targetId === bBoxId;
          const connPt = this.scene3d.connectorManager.getScreenTargetPoint(domConnId);
          if (!isAttached && connPt) {
            const connDist = connPt.distanceTo(this.scene3d.camera.position);
            if (connDist + 0.01 < bHit.distance) {
              return { kind: 'connector', connectorId: domConnId, hit: null };
            }
          }
        }
        return { kind: 'box', boxId: bHit.object.userData.boxId, hit: bHit };
      }

      if (domBoxId && doc?.boxes?.[domBoxId] && domConnId && doc?.connectors?.[domConnId]) {
        const bEl = this.scene3d._boxHitEls?.get(domBoxId);
        const cEl = this.scene3d._connectorHitEls?.get(domConnId);
        const bZ = Number(bEl?.style?.zIndex || 0);
        const cZ = Number(cEl?.style?.zIndex || 0);
        if (cZ > bZ) {
          return { kind: 'connector', connectorId: domConnId, hit: null };
        }
        return { kind: 'box', boxId: domBoxId, hit: null };
      }
      if (domBoxId && doc?.boxes?.[domBoxId]) {
        return { kind: 'box', boxId: domBoxId, hit: null };
      }
      if (domConnId && doc?.connectors?.[domConnId]) {
        return { kind: 'connector', connectorId: domConnId, hit: null };
      }
      return { kind: 'empty', hit: null };
    }

    if (bHit) return { kind: 'box', boxId: bHit.object.userData.boxId, hit: bHit };
    if (domBoxId && doc?.boxes?.[domBoxId]) {
      return { kind: 'box', boxId: domBoxId, hit: null };
    }

    return { kind: 'empty', hit: null };
  }

  _rayPlaneIntersect(clientX, clientY, plane) {
    const rect = this._getPointerNDC(clientX, clientY);
    if (!rect) return null;
    this.scene3d.camera.updateMatrixWorld();
    this._raycaster.setFromCamera(this._ndc, this.scene3d.camera);
    const target = new THREE.Vector3();
    const hit = this._raycaster.ray.intersectPlane(plane, target);
    return hit ? target : null;
  }

  _isHudOrOverlayTarget(target) {
    if (!target || typeof target.closest !== 'function') return false;
    return Boolean(
      target.closest('.editor3d-hud') || target.closest('.editor3d-overlay-layer')
    );
  }

  _handlePointerDown(event) {
    if (this._destroyed || event.button !== 0) return;
    if (this._isHudOrOverlayTarget(event.target)) return;

    const doc = this._getDoc();
    if (!doc) return;

    const overlay = this.scene3d.textOverlay;
    if (overlay && overlay.isOpen()) {
      overlay.commit();
      return;
    }

    const containerEl = this.scene3d.containerEl;
    if (containerEl.hasAttribute('tabindex') && document.activeElement !== containerEl) {
      containerEl.focus({ preventScroll: true });
    }

    const tool = this._getActiveTool();
    const controls = this.scene3d.controls;

    if (tool === 'add-box') {
      controls.enabled = false;
      this._gesture = {
        mode: 'add-box',
        pointerId: event.pointerId,
        downX: event.clientX,
        downY: event.clientY,
        moved: false,
      };
      return;
    }

    const domBoxId = event.target?.closest?.('[data-box-id]')?.getAttribute('data-box-id') || null;
    const domConnId = event.target?.closest?.('[data-connector-id]')?.getAttribute('data-connector-id') || null;
    const picked = this._pickEntity(event.clientX, event.clientY, { domBoxId, domConnId });

    if (tool === 'connect') {
      if (picked.kind === 'box') {
        controls.enabled = false;
        this._gesture = {
          mode: 'connect-box',
          pointerId: event.pointerId,
          boxId: picked.boxId,
          downX: event.clientX,
          downY: event.clientY,
          moved: false,
        };
      } else {
        this._gesture = {
          mode: 'connect-empty',
          pointerId: event.pointerId,
          downX: event.clientX,
          downY: event.clientY,
          moved: false,
        };
      }
      return;
    }

    // select tool
    if (picked.kind === 'z-handle') {
      const box = doc.boxes[picked.boxId];
      if (!box) return;
      controls.enabled = false;
      this._gesture = this._initZDragGesture(event, box, false);
      return;
    }

    if (picked.kind === 'resize-handle') {
      const box = doc.boxes[picked.boxId];
      if (!box) return;
      controls.enabled = false;
      this._gesture = this._initResizeGesture(event, box, picked);
      return;
    }

    if (picked.kind === 'box') {
      const box = doc.boxes[picked.boxId];
      if (!box) return;
      controls.enabled = false;

      const activePlane = doc.activePlane || 'xy';
      const normalVec = getPlaneNormalVector(activePlane);
      const startWorld = new THREE.Vector3(
        box.x * SCENE_SCALE,
        box.y * SCENE_SCALE,
        box.z * SCENE_SCALE
      );
      const camDir = this.scene3d.camera.getWorldDirection(new THREE.Vector3());
      const isGrazing = Math.abs(camDir.dot(normalVec)) <= 0.15;
      const dragPlane = isGrazing
        ? new THREE.Plane().setFromNormalAndCoplanarPoint(camDir, startWorld)
        : new THREE.Plane().setFromNormalAndCoplanarPoint(normalVec, startWorld);
      const startHit = this._rayPlaneIntersect(event.clientX, event.clientY, dragPlane);
      const grabOffset = startHit
        ? new THREE.Vector3().subVectors(startWorld, startHit)
        : new THREE.Vector3();

      const selectedIds = this._getUiState().selectedBoxIds || [];
      const groupIds =
        !event.shiftKey && selectedIds.length > 1 && selectedIds.includes(box.id)
          ? selectedIds.filter((id) => Boolean(doc.boxes[id]))
          : [box.id];
      const initialBoxes = {};
      for (const id of groupIds) {
        initialBoxes[id] = { ...doc.boxes[id] };
      }

      this._gesture = {
        mode: event.shiftKey ? 'z-drag-pending' : 'box-pending',
        pointerId: event.pointerId,
        boxId: box.id,
        box: { ...box },
        initialBoxes,
        downX: event.clientX,
        downY: event.clientY,
        shiftKey: event.shiftKey,
        moved: false,
        activePlane,
        normalVec,
        startWorld,
        isGrazing,
        dragPlane,
        startHit,
        grabOffset,
        nextPos: { x: box.x, y: box.y, z: box.z },
        nextUpdates: null,
        zContext: this._buildZDragContext(event.clientX, event.clientY, startWorld, normalVec),
      };
      return;
    }

    // Empty or connector: allow OrbitControls to orbit/pan freely
    this._gesture = {
      mode: 'empty-or-conn',
      pointerId: event.pointerId,
      connectorId: picked.kind === 'connector' ? picked.connectorId : null,
      downX: event.clientX,
      downY: event.clientY,
      moved: false,
    };
  }

  _buildZDragContext(clientX, clientY, startWorld, normalVec) {
    const camDir = this.scene3d.camera.getWorldDirection(new THREE.Vector3());
    const dot = Math.abs(camDir.dot(normalVec));
    let obliquePlane = null;
    let obliqueDownHit = null;
    if (dot < 0.92) {
      const planeNorm = new THREE.Vector3()
        .crossVectors(camDir, normalVec)
        .cross(normalVec)
        .normalize();
      if (planeNorm.lengthSq() > 1e-6) {
        obliquePlane = new THREE.Plane().setFromNormalAndCoplanarPoint(planeNorm, startWorld);
        obliqueDownHit = this._rayPlaneIntersect(clientX, clientY, obliquePlane);
      }
    }
    return {
      useOblique: Boolean(obliquePlane && obliqueDownHit),
      obliquePlane,
      obliqueDownHit,
    };
  }

  _initZDragGesture(event, box, activeImmediately) {
    const activePlane = this._getDoc()?.activePlane || 'xy';
    const normalVec = getPlaneNormalVector(activePlane);
    const startWorld = new THREE.Vector3(
      box.x * SCENE_SCALE,
      box.y * SCENE_SCALE,
      box.z * SCENE_SCALE
    );
    return {
      mode: activeImmediately ? 'z-drag' : 'z-drag-pending',
      pointerId: event.pointerId,
      boxId: box.id,
      box: { ...box },
      downX: event.clientX,
      downY: event.clientY,
      moved: activeImmediately,
      activePlane,
      normalVec,
      startWorld,
      nextPos: { x: box.x, y: box.y, z: box.z },
      zContext: this._buildZDragContext(event.clientX, event.clientY, startWorld, normalVec),
    };
  }

  _initResizeGesture(event, box, picked) {
    const face = picked.face || 'xy';
    const cornerX = picked.cornerX;
    const cornerY = picked.cornerY;
    const startWorld = new THREE.Vector3(
      box.x * SCENE_SCALE,
      box.y * SCENE_SCALE,
      box.z * SCENE_SCALE
    );
    const handleWorld = new THREE.Vector3();
    if (picked.hit?.object) {
      picked.hit.object.getWorldPosition(handleWorld);
    } else {
      handleWorld.copy(startWorld);
    }
    const planeNormal =
      face === 'xz'
        ? new THREE.Vector3(0, 1, 0)
        : face === 'yz'
          ? new THREE.Vector3(1, 0, 0)
          : new THREE.Vector3(0, 0, 1);
    const resizePlane = new THREE.Plane().setFromNormalAndCoplanarPoint(planeNormal, handleWorld);
    const camDir = this.scene3d.camera.getWorldDirection(new THREE.Vector3());
    const canRay = Math.abs(camDir.dot(planeNormal)) > 0.15;
    const startHit = canRay ? this._rayPlaneIntersect(event.clientX, event.clientY, resizePlane) : null;
    return {
      mode: 'resize-drag',
      pointerId: event.pointerId,
      boxId: box.id,
      box: { ...box },
      face,
      cornerX,
      cornerY,
      downX: event.clientX,
      downY: event.clientY,
      moved: false,
      startWorld,
      resizePlane,
      startHit,
      nextPatch: {
        x: box.x,
        y: box.y,
        z: box.z,
        width: box.width,
        height: box.height,
        depth: box.depth,
      },
    };
  }

  _handlePointerMove(event) {
    if (this._destroyed || !this._gesture) return;
    const g = this._gesture;
    const dist = Math.hypot(event.clientX - g.downX, event.clientY - g.downY);

    if (g.mode === 'add-box' || g.mode === 'connect-box' || g.mode === 'connect-empty' || g.mode === 'empty-or-conn') {
      if (dist >= DRAG_THRESHOLD_PX) g.moved = true;
      return;
    }

    if (g.mode === 'box-pending') {
      if (dist < DRAG_THRESHOLD_PX) return;
      g.moved = true;
      g.mode = g.shiftKey || event.shiftKey ? 'z-drag' : 'plane-drag';
    } else if (g.mode === 'z-drag-pending') {
      if (dist < DRAG_THRESHOLD_PX) return;
      g.moved = true;
      g.mode = 'z-drag';
    }

    if (g.mode === 'plane-drag') {
      g.lastClientX = event.clientX;
      g.lastClientY = event.clientY;
      this._applyPlaneDragMove(g, event.clientX, event.clientY, event.altKey);
      return;
    }

    if (g.mode === 'z-drag') {
      g.moved = true;
      g.lastClientX = event.clientX;
      g.lastClientY = event.clientY;
      this._applyZDragMove(g, event.clientX, event.clientY, event.altKey);
      return;
    }

    if (g.mode === 'resize-drag') {
      if (dist >= DRAG_THRESHOLD_PX) g.moved = true;
      if (!g.moved) return;
      g.lastClientX = event.clientX;
      g.lastClientY = event.clientY;
      this._applyResizeDragMove(g, event.clientX, event.clientY, event.altKey);
    }
  }

  _applyPlaneDragMove(g, clientX, clientY, altKey) {
    const doc = this._getDoc();
    if (!doc) return;
    const hit = this._rayPlaneIntersect(clientX, clientY, g.dragPlane);
    if (!hit) return;
    let nextWorld;
    if (g.isGrazing) {
      if (!g.startHit) return;
      const delta = hit.clone().sub(g.startHit);
      nextWorld = g.startWorld.clone().add(delta);
    } else {
      nextWorld = hit.clone().add(g.grabOffset);
    }

    const rawDx = nextWorld.x / SCENE_SCALE - g.box.x;
    const rawDy = nextWorld.y / SCENE_SCALE - g.box.y;
    const rawDz = nextWorld.z / SCENE_SCALE - g.box.z;
    const rawDu = g.activePlane === 'yz' ? rawDz : rawDx;
    const rawDv = g.activePlane === 'xz' ? rawDz : rawDy;

    const initialMap = g.initialBoxes || { [g.boxId]: g.box };
    const movingIds = new Set(Object.keys(initialMap));
    const movedRects = Object.values(initialMap).map((b) => {
      const shiftedPos = applyPlaneDelta3D(b, rawDu, rawDv, g.activePlane);
      return getBoxRect3D({ ...b, ...shiftedPos }, g.activePlane);
    });
    const groupRect = getGroupBounds(movedRects);
    const otherRects = Object.values(doc.boxes)
      .filter((b) => !movingIds.has(b.id))
      .map((b) => getBoxRect3D(b, g.activePlane));

    const snap = this._getSnapSettings();
    const threshold = this._computeWorldThresholdPx(nextWorld);
    const snapRes = snapMoveRect(groupRect, otherRects, {
      snapGrid: snap.grid,
      snapGuides: snap.guides,
      gridSize: snap.gridSize,
      threshold,
      bypass: Boolean(altKey),
    });

    const finalDu = rawDu + snapRes.du;
    const finalDv = rawDv + snapRes.dv;
    const updates = Object.values(initialMap).map((b) => ({
      id: b.id,
      ...applyPlaneDelta3D(b, finalDu, finalDv, g.activePlane),
    }));

    const primary = updates.find((u) => u.id === g.boxId) || updates[0];
    g.nextPos = { x: primary.x, y: primary.y, z: primary.z };
    g.nextUpdates = updates;

    if (updates.length > 1) {
      this.scene3d._applyMultiBoxPreviewPositions(updates);
    } else {
      this.scene3d._applyBoxPreviewPosition(g.boxId, g.nextPos);
    }

    const normKey = getNormalAxisKey(g.activePlane);
    this.scene3d.setGuides(snapRes.guides, {
      plane: g.activePlane,
      planeDepth: g.box[normKey],
      boxes: doc.boxes,
      movingBoxId: g.boxId,
      movingPos: g.nextPos,
    });
  }

  _applyZDragMove(g, clientX, clientY, altKey) {
    const doc = this._getDoc();
    if (!doc) return;
    let deltaNormal = 0;
    const zc = g.zContext;
    if (zc.useOblique) {
      const hitMove = this._rayPlaneIntersect(clientX, clientY, zc.obliquePlane);
      if (hitMove) {
        deltaNormal = hitMove.clone().sub(zc.obliqueDownHit).dot(g.normalVec);
      }
    } else {
      const rect = this.scene3d.containerEl.getBoundingClientRect();
      if (rect.height > 0) {
        const camDist = this.scene3d.camera.position.distanceTo(g.startWorld);
        const fovRad = THREE.MathUtils.degToRad(this.scene3d.camera.fov);
        const worldPerPx = (2 * camDist * Math.tan(fovRad / 2)) / rect.height;
        deltaNormal = -(clientY - g.downY) * worldPerPx;
      }
    }

    const nextWorld = g.startWorld.clone().addScaledVector(g.normalVec, deltaNormal);
    const normKey = getNormalAxisKey(g.activePlane);
    const normSizeKey = getNormalSizeKey(g.activePlane);
    const rawNormal = nextWorld[normKey] / SCENE_SCALE;

    const otherIntervals = Object.values(doc.boxes)
      .filter((b) => b.id !== g.boxId)
      .map((b) => ({
        id: b.id,
        center: b[normKey],
        size: b[normSizeKey],
      }));

    const snap = this._getSnapSettings();
    const threshold = this._computeWorldThresholdPx(nextWorld);
    const snapRes = snapDepth1D(rawNormal, g.box[normSizeKey], otherIntervals, {
      snapGrid: snap.grid,
      snapGuides: snap.guides,
      gridSize: snap.gridSize,
      threshold,
      bypass: Boolean(altKey),
    });

    const nextPos = {
      x: normalizeZero(g.box.x),
      y: normalizeZero(g.box.y),
      z: normalizeZero(g.box.z),
    };
    nextPos[normKey] = roundCoord(snapRes.value);
    g.nextPos = nextPos;
    this.scene3d._applyBoxPreviewPosition(g.boxId, nextPos);
    this.scene3d.setGuides(snapRes.guides, {
      plane: g.activePlane,
      planeDepth: nextPos[normKey],
      boxes: doc.boxes,
      movingBoxId: g.boxId,
      movingPos: nextPos,
    });
  }

  _applyResizeDragMove(g, clientX, clientY, altKey) {
    const doc = this._getDoc();
    if (!doc) return;

    let duDoc = 0;
    let dvDoc = 0;

    if (g.startHit) {
      const nowHit = this._rayPlaneIntersect(clientX, clientY, g.resizePlane);
      if (nowHit) {
        const dxWorld = nowHit.x - g.startHit.x;
        const dyWorld = nowHit.y - g.startHit.y;
        const dzWorld = nowHit.z - g.startHit.z;
        if (g.face === 'xz') {
          duDoc = dxWorld / SCENE_SCALE;
          dvDoc = dzWorld / SCENE_SCALE;
        } else if (g.face === 'yz') {
          duDoc = dzWorld / SCENE_SCALE;
          dvDoc = dyWorld / SCENE_SCALE;
        } else {
          duDoc = dxWorld / SCENE_SCALE;
          dvDoc = dyWorld / SCENE_SCALE;
        }
      }
    } else {
      const rect = this.scene3d.containerEl.getBoundingClientRect();
      if (rect.height > 0) {
        const camDist = this.scene3d.camera.position.distanceTo(g.startWorld);
        const fovRad = THREE.MathUtils.degToRad(this.scene3d.camera.fov);
        const worldPerPx = (2 * camDist * Math.tan(fovRad / 2)) / rect.height;
        const dxDoc = ((clientX - g.downX) * worldPerPx) / SCENE_SCALE;
        const dyDoc = (-(clientY - g.downY) * worldPerPx) / SCENE_SCALE;
        if (g.face === 'xz') {
          duDoc = dxDoc;
          dvDoc = -dyDoc;
        } else {
          duDoc = dxDoc;
          dvDoc = dyDoc;
        }
      }
    }

    // Opposite-corner anchored resize (matching 2D)
    const origRect = getBoxRect3D(g.box, g.face);
    const minW = g.face === 'yz' ? BOX_MIN_DEPTH : BOX_MIN_WIDTH;
    const minH = g.face === 'xz' ? BOX_MIN_DEPTH : BOX_MIN_HEIGHT;

    const activeEdges = {
      minU: g.cornerX < 0,
      maxU: g.cornerX > 0,
      minV: g.cornerY < 0,
      maxV: g.cornerY > 0,
    };

    let minU = origRect.minU;
    let maxU = origRect.maxU;
    let minV = origRect.minV;
    let maxV = origRect.maxV;

    if (activeEdges.minU) minU = Math.min(origRect.minU + duDoc, maxU - minW);
    if (activeEdges.maxU) maxU = Math.max(origRect.maxU + duDoc, minU + minW);
    if (activeEdges.minV) minV = Math.min(origRect.minV + dvDoc, maxV - minH);
    if (activeEdges.maxV) maxV = Math.max(origRect.maxV + dvDoc, minV + minH);

    const otherRects = Object.values(doc.boxes)
      .filter((b) => b.id !== g.boxId)
      .map((b) => getBoxRect3D(b, g.face));

    const snap = this._getSnapSettings();
    const threshold = this._computeWorldThresholdPx(g.startWorld);
    const snapRes = snapResizeRect(
      { minU, maxU, minV, maxV },
      activeEdges,
      otherRects,
      {
        id: g.boxId,
        minWidth: minW,
        minHeight: minH,
        snapGrid: snap.grid,
        snapGuides: snap.guides,
        gridSize: snap.gridSize,
        threshold,
        bypass: Boolean(altKey),
      }
    );

    const patch = {
      x: normalizeZero(g.box.x),
      y: normalizeZero(g.box.y),
      z: normalizeZero(g.box.z),
      width: g.box.width,
      height: g.box.height,
      depth: g.box.depth,
    };

    if (g.face === 'xz') {
      patch.x = roundCoord(snapRes.centerU);
      patch.z = roundCoord(snapRes.centerV);
      patch.width = roundCoord(snapRes.width);
      patch.depth = roundCoord(snapRes.height);
    } else if (g.face === 'yz') {
      patch.z = roundCoord(snapRes.centerU);
      patch.y = roundCoord(snapRes.centerV);
      patch.depth = roundCoord(snapRes.width);
      patch.height = roundCoord(snapRes.height);
    } else {
      patch.x = roundCoord(snapRes.centerU);
      patch.y = roundCoord(snapRes.centerV);
      patch.width = roundCoord(snapRes.width);
      patch.height = roundCoord(snapRes.height);
    }

    g.nextPatch = patch;
    this.scene3d._applyBoxPreviewTransform(g.boxId, patch);

    const faceNormKey = getNormalAxisKey(g.face);
    this.scene3d.setGuides(snapRes.guides, {
      plane: g.face,
      planeDepth: g.box[faceNormKey],
      boxes: doc.boxes,
      movingBoxId: g.boxId,
      movingPos: patch,
    });
  }

  _handlePointerUp(event) {
    if (this._destroyed || !this._gesture) return;
    const g = this._gesture;
    this._gesture = null;
    this.scene3d.controls.enabled = true;

    const callbacks = this.scene3d.callbacks || {};
    const dist = Math.hypot(event.clientX - g.downX, event.clientY - g.downY);

    if (g.mode === 'add-box') {
      if (dist <= 10) {
        const coords = this._computeAddBoxCoords(event.clientX, event.clientY);
        callbacks.onCreateBox?.(coords);
      }
      return;
    }

    if (g.mode === 'connect-box') {
      const doc = this._getDoc();
      if (!doc?.boxes?.[g.boxId]) return;
      if (g.moved) {
        const { boxes } = this.scene3d.boxManager.getPickables('connect');
        const bHit = this._castRay(event.clientX, event.clientY, boxes);
        const domTargetId =
          document
            .elementFromPoint(event.clientX, event.clientY)
            ?.closest?.('[data-box-id]')
            ?.getAttribute('data-box-id') || null;
        const rawTargetId = bHit?.object?.userData?.boxId || domTargetId;
        const targetId = rawTargetId && doc.boxes[rawTargetId] ? rawTargetId : null;

        if (targetId && (targetId !== g.boxId || dist >= 10)) {
          this._pendingConnectSourceId = null;
          callbacks.onCreateConnector?.(g.boxId, targetId);
          return;
        }
        if (targetId === g.boxId && dist < 10) {
          // Slight click jitter while starting/finishing click-click connect
        } else {
          this._pendingConnectSourceId = null;
          callbacks.onSelect?.({ boxIds: [], connectorId: null, connectSourceId: null });
          return;
        }
      }

      const uiState = this._getUiState();
      const rawSourceId = uiState.connectSourceId || this._pendingConnectSourceId;
      const sourceId = rawSourceId && doc?.boxes?.[rawSourceId] ? rawSourceId : null;
      if (!sourceId) {
        this._pendingConnectSourceId = g.boxId;
        callbacks.onSelect?.({
          boxIds: [g.boxId],
          connectorId: null,
          connectSourceId: g.boxId,
        });
      } else {
        this._pendingConnectSourceId = null;
        callbacks.onCreateConnector?.(sourceId, g.boxId);
      }
      return;
    }

    if (g.mode === 'connect-empty') {
      if (!g.moved) {
        this._pendingConnectSourceId = null;
        callbacks.onSelect?.({ boxIds: [], connectorId: null, connectSourceId: null });
      }
      return;
    }

    if (g.mode === 'empty-or-conn') {
      if (!g.moved) {
        if (g.connectorId) {
          callbacks.onSelect?.({ boxIds: [], connectorId: g.connectorId });
        } else {
          callbacks.onSelect?.({ boxIds: [], connectorId: null });
        }
      }
      return;
    }

    if (g.mode === 'box-pending' || g.mode === 'z-drag-pending') {
      callbacks.onSelect?.({ boxIds: [g.boxId], connectorId: null });
      return;
    }

    if (g.mode === 'plane-drag' || g.mode === 'z-drag') {
      this.scene3d.clearGuides();
      if (g.moved) {
        if (g.mode === 'plane-drag' && Array.isArray(g.nextUpdates) && g.nextUpdates.length > 1) {
          callbacks.onMoveBox?.(g.nextUpdates);
        } else {
          callbacks.onMoveBox?.(g.boxId, { ...g.nextPos });
        }
      } else {
        callbacks.onSelect?.({ boxIds: [g.boxId], connectorId: null });
      }
      return;
    }

    if (g.mode === 'resize-drag') {
      this.scene3d.clearGuides();
      if (g.moved && g.nextPatch) {
        callbacks.onResizeBox?.(g.boxId, { ...g.nextPatch });
      }
    }
  }

  _handlePointerCancel() {
    if (this._destroyed || !this._gesture) return;
    const g = this._gesture;
    this._gesture = null;
    this.scene3d.controls.enabled = true;
    this.scene3d.clearGuides();
    if (g.initialBoxes && Object.keys(g.initialBoxes).length > 1) {
      this.scene3d._clearMultiBoxPreviews(Object.keys(g.initialBoxes));
    } else if (g.boxId) {
      this.scene3d._clearBoxPreview(g.boxId);
    }
  }

  _computeAddBoxCoords(clientX, clientY) {
    const doc = this._getDoc();
    const activePlane = doc.activePlane || 'xy';
    const planeOffset = normalizeZero(doc.planeOffset || 0);
    const normalVec = getPlaneNormalVector(activePlane);
    const normKey = getNormalAxisKey(activePlane);

    const plane = new THREE.Plane(normalVec, -planeOffset * SCENE_SCALE);
    let hit = this._rayPlaneIntersect(clientX, clientY, plane);
    const rayDot = Math.abs(this._raycaster.ray.direction.dot(normalVec));
    if (
      !hit ||
      rayDot < 0.15 ||
      hit.distanceTo(this.scene3d.controls.target) > 50
    ) {
      const camDir = this.scene3d.camera.getWorldDirection(new THREE.Vector3());
      const fallbackPlane = new THREE.Plane().setFromNormalAndCoplanarPoint(
        camDir,
        this.scene3d.controls.target
      );
      hit =
        this._rayPlaneIntersect(clientX, clientY, fallbackPlane) ||
        this.scene3d.controls.target.clone();
    }

    const coords = {
      x: roundCoord(hit.x / SCENE_SCALE),
      y: roundCoord(hit.y / SCENE_SCALE),
      z: roundCoord(hit.z / SCENE_SCALE),
    };
    coords[normKey] = planeOffset;
    return coords;
  }

  _handleDblClick(event) {
    if (this._destroyed || event.button !== 0) return;
    if (this._isHudOrOverlayTarget(event.target)) return;
    const doc = this._getDoc();
    if (!doc) return;
    const domBoxId = event.target?.closest?.('[data-box-id]')?.getAttribute('data-box-id') || null;
    let box = domBoxId && doc.boxes[domBoxId] ? doc.boxes[domBoxId] : null;
    if (!box) {
      const { boxes } = this.scene3d.boxManager.getPickables('select');
      const bHit = this._castRay(event.clientX, event.clientY, boxes);
      if (bHit) {
        box = doc.boxes[bHit.object.userData.boxId] || null;
      }
    }
    if (box) {
      this.scene3d.callbacks?.onSelect?.({ boxIds: [box.id], connectorId: null });
      this.scene3d._openTextOverlay(box);
    }
  }

  _handleKeyDown(event) {
    if (this._destroyed) return;
    const doc = this._getDoc();
    if (!doc || doc.mode !== '3d' || this.scene3d.containerEl.hidden) return;
    if (this.scene3d.textOverlay && this.scene3d.textOverlay.isOpen()) return;
    const collisionModal = document.querySelector('[data-testid="collision-modal"]');
    if (collisionModal && !collisionModal.hidden) return;
    if (isEditableElement(event.target) || isEditableElement(document.activeElement)) return;

    const uiState = this._getUiState();
    const selectedBoxIds = uiState.selectedBoxIds || [];
    const selectedConnectorId = uiState.selectedConnectorId || null;
    const hasMod = event.ctrlKey || event.metaKey || event.altKey;

    if ((event.key === 'Delete' || event.key === 'Backspace') && !hasMod) {
      if (selectedBoxIds.length > 0 || selectedConnectorId) {
        event.preventDefault();
        this.scene3d.callbacks?.onDelete?.({
          boxIds: [...selectedBoxIds],
          connectorId: selectedConnectorId,
        });
      }
      return;
    }

    if (event.key === 'Enter' && !hasMod && selectedBoxIds.length === 1) {
      const box = doc.boxes[selectedBoxIds[0]];
      if (box) {
        event.preventDefault();
        this.scene3d._openTextOverlay(box);
      }
      return;
    }

    if (event.key === 'Alt' && this._gesture && this._gesture.moved) {
      event.preventDefault();
      const g = this._gesture;
      if (g.lastClientX !== undefined) {
        if (g.mode === 'plane-drag') {
          this._applyPlaneDragMove(g, g.lastClientX, g.lastClientY, true);
        } else if (g.mode === 'z-drag') {
          this._applyZDragMove(g, g.lastClientX, g.lastClientY, true);
        } else if (g.mode === 'resize-drag') {
          this._applyResizeDragMove(g, g.lastClientX, g.lastClientY, true);
        }
      }
      return;
    }

    if (event.key === 'Escape') {
      if (this._gesture) {
        const g = this._gesture;
        this._gesture = null;
        this.scene3d.controls.enabled = true;
        this.scene3d.clearGuides();
        if (g.initialBoxes && Object.keys(g.initialBoxes).length > 1) {
          this.scene3d._clearMultiBoxPreviews(Object.keys(g.initialBoxes));
        } else if (g.boxId) {
          this.scene3d._clearBoxPreview(g.boxId);
        }
      }
      if (this._pendingConnectSourceId) {
        this._pendingConnectSourceId = null;
        this.scene3d.callbacks?.onSelect?.({
          boxIds: [],
          connectorId: null,
          connectSourceId: null,
        });
      }
    }
  }

  _handleKeyUp(event) {
    if (this._destroyed || event.key !== 'Alt') return;
    const g = this._gesture;
    if (!g || !g.moved || g.lastClientX === undefined) return;
    if (g.mode === 'plane-drag') {
      this._applyPlaneDragMove(g, g.lastClientX, g.lastClientY, false);
    } else if (g.mode === 'z-drag') {
      this._applyZDragMove(g, g.lastClientX, g.lastClientY, false);
    } else if (g.mode === 'resize-drag') {
      this._applyResizeDragMove(g, g.lastClientX, g.lastClientY, false);
    }
  }

  destroy() {
    this._destroyed = true;
    this._gesture = null;
    this._pendingConnectSourceId = null;

    const { containerEl, controls } = this.scene3d;
    if (controls) controls.enabled = true;
    containerEl.removeEventListener('pointerdown', this._onPointerDown, { capture: true });
    window.removeEventListener('pointermove', this._onPointerMove);
    window.removeEventListener('pointerup', this._onPointerUp);
    window.removeEventListener('pointercancel', this._onPointerCancel);
    containerEl.removeEventListener('dblclick', this._onDblClick);
    window.removeEventListener('keydown', this._onKeyDown);
    window.removeEventListener('keyup', this._onKeyUp);
  }
}
