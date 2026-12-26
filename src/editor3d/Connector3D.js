import * as THREE from '../../vendor/three/three.module.js';
import { computeAllConnectors3D } from '../core/connectors.js';
import { SCENE_SCALE, isTransparentColor, safeThreeColor } from './BoxMesh3D.js';

const UP_AXIS = new THREE.Vector3(0, 1, 0);
const SELECTION_COLOR = '#2563eb';
const ARROW_LEN = 0.16;
const ARROW_RADIUS = 0.055;
const HIT_RADIUS = 0.10;

function createLabelSprite(labelText, colorHex, selected) {
  const text = String(labelText).trim();
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  const fontSize = 26;
  const font = `600 ${fontSize}px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`;
  ctx.font = font;
  const metrics = ctx.measureText(text);
  const padX = 18;
  const padY = 10;
  const cw = Math.max(48, Math.ceil(metrics.width + padX * 2));
  const ch = Math.max(36, Math.ceil(fontSize * 1.3 + padY * 2));
  canvas.width = cw;
  canvas.height = ch;

  ctx.font = font;
  ctx.fillStyle = 'rgba(255, 255, 255, 0.94)';
  ctx.strokeStyle = selected ? SELECTION_COLOR : colorHex;
  ctx.lineWidth = selected ? 3 : 2;
  const r = 10;
  ctx.beginPath();
  ctx.moveTo(r, 2);
  ctx.lineTo(cw - r, 2);
  ctx.quadraticCurveTo(cw - 2, 2, cw - 2, r);
  ctx.lineTo(cw - 2, ch - r);
  ctx.quadraticCurveTo(cw - 2, ch - 2, cw - r, ch - 2);
  ctx.lineTo(r, ch - 2);
  ctx.quadraticCurveTo(2, ch - 2, 2, ch - r);
  ctx.lineTo(2, r);
  ctx.quadraticCurveTo(2, 2, r, 2);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = '#0f172a';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, cw / 2, ch / 2);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;

  const mat = new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthTest: false,
  });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(cw * 0.0045, ch * 0.0045, 1);
  sprite.renderOrder = 10;
  return { sprite, texture, mat };
}

function addAlignedCylinder(group, disposables, a, b, radius, material, userData = null) {
  const dir = new THREE.Vector3().subVectors(b, a);
  const len = dir.length();
  if (len < 1e-5) return null;
  const geom = new THREE.CylinderGeometry(radius, radius, len, 8);
  const mesh = new THREE.Mesh(geom, material);
  mesh.position.copy(a).addScaledVector(dir, 0.5);
  mesh.quaternion.setFromUnitVectors(UP_AXIS, dir.normalize());
  if (userData) mesh.userData = userData;
  group.add(mesh);
  disposables.push(geom);
  return mesh;
}

class ConnectorItem3D {
  constructor(connId) {
    this.connId = connId;
    this.group = new THREE.Group();
    this.group.userData = { entityType: 'connector', connectorId: connId };
    this.hitMeshes = [];
    this.labelWorldPos = new THREE.Vector3();
    this._disposables = [];
    this._key = null;
  }

  update(geom, conn, selected) {
    const key = JSON.stringify({
      pts: geom.points,
      lp: geom.labelPosition,
      style: conn.style,
      arrow: conn.arrow,
      color: conn.color,
      label: conn.label,
      selected,
    });
    if (key === this._key) {
      return;
    }
    this._key = key;
    this._clear();

    const pts = geom.points.map(
      (p) => new THREE.Vector3(p.x * SCENE_SCALE, p.y * SCENE_SCALE, p.z * SCENE_SCALE)
    );
    if (pts.length < 2) return;

    this.labelWorldPos.set(
      geom.labelPosition.x * SCENE_SCALE,
      geom.labelPosition.y * SCENE_SCALE,
      geom.labelPosition.z * SCENE_SCALE
    );

    const rawColor = isTransparentColor(conn.color) ? '#1a1a1a' : conn.color;
    const activeColorHex = selected ? SELECTION_COLOR : rawColor;
    const matColor = safeThreeColor(activeColorHex, '#1a1a1a');
    const radius = selected ? 0.028 : 0.018;

    const shaftMat = new THREE.MeshBasicMaterial({ color: matColor });
    const hitMat = new THREE.MeshBasicMaterial({
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    this._disposables.push(shaftMat, hitMat);

    // Hit cylinders along full un-trimmed polyline
    const hitData = { entityType: 'connector', connectorId: this.connId };
    for (let i = 0; i < pts.length - 1; i += 1) {
      const hitMesh = addAlignedCylinder(
        this.group,
        this._disposables,
        pts[i],
        pts[i + 1],
        HIT_RADIUS,
        hitMat,
        hitData
      );
      if (hitMesh) this.hitMeshes.push(hitMesh);
    }

    // Build trimmed points for visual shaft so line doesn't poke past arrowhead tip
    const shaftPts = pts.map((p) => p.clone());
    const trimAmt = ARROW_LEN * 0.72;
    if ((conn.arrow === 'both') && shaftPts.length >= 2) {
      const dStart = new THREE.Vector3().subVectors(shaftPts[1], shaftPts[0]);
      if (dStart.length() > trimAmt * 1.4) {
        shaftPts[0].addScaledVector(dStart.normalize(), trimAmt);
      }
    }
    if ((conn.arrow === 'end' || conn.arrow === 'both') && shaftPts.length >= 2) {
      const last = shaftPts.length - 1;
      const dEnd = new THREE.Vector3().subVectors(shaftPts[last - 1], shaftPts[last]);
      if (dEnd.length() > trimAmt * 1.4) {
        shaftPts[last].addScaledVector(dEnd.normalize(), trimAmt);
      }
    }

    const style = conn.style || 'solid';
    if (style === 'solid') {
      for (let i = 0; i < shaftPts.length - 1; i += 1) {
        const seg = addAlignedCylinder(
          this.group,
          this._disposables,
          shaftPts[i],
          shaftPts[i + 1],
          radius,
          shaftMat
        );
        if (seg) seg.raycast = () => {};
      }
      if (shaftPts.length > 2) {
        const cornerGeom = new THREE.SphereGeometry(radius, 8, 8);
        this._disposables.push(cornerGeom);
        for (let i = 1; i < shaftPts.length - 1; i += 1) {
          const sp = new THREE.Mesh(cornerGeom, shaftMat);
          sp.position.copy(shaftPts[i]);
          sp.raycast = () => {};
          this.group.add(sp);
        }
      }
    } else {
      const segSize = style === 'dotted' ? 0.045 : 0.14;
      const gapSize = style === 'dotted' ? 0.09 : 0.10;
      const dotGeom = style === 'dotted' ? new THREE.SphereGeometry(radius * 1.25, 8, 8) : null;
      if (dotGeom) this._disposables.push(dotGeom);

      for (let i = 0; i < shaftPts.length - 1; i += 1) {
        const a = shaftPts[i];
        const b = shaftPts[i + 1];
        const vec = new THREE.Vector3().subVectors(b, a);
        const totalLen = vec.length();
        if (totalLen < 1e-5) continue;
        const dir = vec.clone().normalize();
        let cursor = 0;
        while (cursor < totalLen) {
          if (style === 'dotted') {
            const p = a.clone().addScaledVector(dir, Math.min(cursor + segSize * 0.5, totalLen));
            const dot = new THREE.Mesh(dotGeom, shaftMat);
            dot.position.copy(p);
            dot.raycast = () => {};
            this.group.add(dot);
            cursor += segSize + gapSize;
          } else {
            const dashEnd = Math.min(cursor + segSize, totalLen);
            const p1 = a.clone().addScaledVector(dir, cursor);
            const p2 = a.clone().addScaledVector(dir, dashEnd);
            const seg = addAlignedCylinder(this.group, this._disposables, p1, p2, radius, shaftMat);
            if (seg) seg.raycast = () => {};
            cursor += segSize + gapSize;
          }
        }
      }
    }

    // Arrowheads
    const addArrowCone = (tipPoint, directionVec) => {
      if (directionVec.lengthSq() < 1e-10) return;
      const dir = directionVec.clone().normalize();
      const coneGeom = new THREE.ConeGeometry(ARROW_RADIUS, ARROW_LEN, 12);
      const cone = new THREE.Mesh(coneGeom, shaftMat);
      cone.quaternion.setFromUnitVectors(UP_AXIS, dir);
      cone.position.copy(tipPoint).addScaledVector(dir, -ARROW_LEN / 2);
      cone.raycast = () => {};
      this.group.add(cone);
      this._disposables.push(coneGeom);
    };

    if (conn.arrow === 'end' || conn.arrow === 'both') {
      const n = pts.length;
      const dirEnd = new THREE.Vector3().subVectors(pts[n - 1], pts[n - 2]);
      addArrowCone(pts[n - 1], dirEnd);
    }
    if (conn.arrow === 'both') {
      const dirStart = new THREE.Vector3().subVectors(pts[0], pts[1]);
      addArrowCone(pts[0], dirStart);
    }

    // Optional label sprite
    if (conn.label && conn.label.trim().length > 0) {
      const { sprite, texture, mat } = createLabelSprite(conn.label, activeColorHex, selected);
      sprite.position.copy(this.labelWorldPos);
      sprite.userData = hitData;
      this.group.add(sprite);
      this.hitMeshes.push(sprite);
      this._disposables.push(texture, mat);
    }
  }

  _clear() {
    while (this.group.children.length > 0) {
      this.group.remove(this.group.children[0]);
    }
    this.hitMeshes = [];
    for (const d of this._disposables) {
      d.dispose();
    }
    this._disposables = [];
  }

  dispose() {
    this._clear();
    this._key = null;
  }
}

export class ConnectorManager3D {
  constructor(parentGroup) {
    this.parentGroup = parentGroup;
    this.entries = new Map();
  }

  update(doc, uiState = {}) {
    const selectedConnectorId = uiState.selectedConnectorId || null;
    const geoms = computeAllConnectors3D(doc);
    const seen = new Set();

    for (const [id, geom] of Object.entries(geoms)) {
      seen.add(id);
      const conn = doc.connectors[id];
      let entry = this.entries.get(id);
      if (!entry) {
        entry = new ConnectorItem3D(id);
        this.entries.set(id, entry);
        this.parentGroup.add(entry.group);
      }
      entry.update(geom, conn, selectedConnectorId === id);
    }

    for (const [id, entry] of this.entries.entries()) {
      if (!seen.has(id)) {
        this.parentGroup.remove(entry.group);
        entry.dispose();
        this.entries.delete(id);
      }
    }
  }

  updateWithBoxOverrides(doc, uiState = {}, boxOverrides = {}) {
    if (!doc || Object.keys(boxOverrides).length === 0) {
      return;
    }
    const patchedBoxes = { ...doc.boxes };
    for (const [boxId, patch] of Object.entries(boxOverrides)) {
      if (patchedBoxes[boxId]) {
        patchedBoxes[boxId] = { ...patchedBoxes[boxId], ...patch };
      }
    }
    const previewDoc = {
      ...doc,
      boxes: patchedBoxes,
    };
    this.update(previewDoc, uiState);
  }

  getScreenTargetPoint(connId) {
    const entry = this.entries.get(connId);
    if (!entry) return null;
    return entry.labelWorldPos.clone();
  }

  getPickables() {
    const pickables = [];
    for (const entry of this.entries.values()) {
      pickables.push(...entry.hitMeshes);
    }
    return pickables;
  }

  dispose() {
    for (const entry of this.entries.values()) {
      this.parentGroup.remove(entry.group);
      entry.dispose();
    }
    this.entries.clear();
  }
}
