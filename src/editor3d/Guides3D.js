import * as THREE from '../../vendor/three/three.module.js';
import { SCENE_SCALE } from './BoxMesh3D.js';

const GUIDE_COLOR = 0xe11d48;
const GUIDE_CENTER_COLOR = 0xec4899;

function planeToWorld(u, v, depth, plane = 'xy') {
  const su = u * SCENE_SCALE;
  const sv = v * SCENE_SCALE;
  const sd = depth * SCENE_SCALE;
  if (plane === 'xz') {
    return new THREE.Vector3(su, sd, sv);
  }
  if (plane === 'yz') {
    return new THREE.Vector3(sd, sv, su);
  }
  return new THREE.Vector3(su, sv, sd);
}

function createBadgeTexture(label) {
  const canvas = document.createElement('canvas');
  const dpr = 2;
  const fontSize = 13 * dpr;
  const padX = 8 * dpr;
  const height = 22 * dpr;
  const ctx = canvas.getContext('2d');
  ctx.font = `600 ${fontSize}px Inter, system-ui, -apple-system, "Segoe UI", sans-serif`;
  const textWidth = ctx.measureText(label).width;
  const width = Math.max(40 * dpr, Math.ceil(textWidth + padX * 2));

  canvas.width = width;
  canvas.height = height;

  const r = 5 * dpr;
  ctx.fillStyle = '#e11d48';
  ctx.beginPath();
  ctx.moveTo(r, 0);
  ctx.lineTo(width - r, 0);
  ctx.quadraticCurveTo(width, 0, width, r);
  ctx.lineTo(width, height - r);
  ctx.quadraticCurveTo(width, height, width - r, height);
  ctx.lineTo(r, height);
  ctx.quadraticCurveTo(0, height, 0, height - r);
  ctx.lineTo(0, r);
  ctx.quadraticCurveTo(0, 0, r, 0);
  ctx.closePath();
  ctx.fill();

  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.5 * dpr;
  ctx.stroke();

  ctx.font = `600 ${fontSize}px Inter, system-ui, -apple-system, "Segoe UI", sans-serif`;
  ctx.fillStyle = '#ffffff';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(label, width / 2, height / 2 + 0.5 * dpr);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  return { texture, aspect: width / height };
}

export class Guides3D {
  constructor(parentGroup) {
    this.parentGroup = parentGroup;
    this.group = new THREE.Group();
    this.group.name = 'smart-guides-3d';
    this.group.renderOrder = 25;
    this.parentGroup.add(this.group);

    this._disposables = [];
    this._sprites = [];
    this._badgeCache = new Map();
    this._activeGuides = [];
  }

  getActiveGuides() {
    return this._activeGuides.map((g) => ({ ...g }));
  }

  _getBadge(label) {
    let entry = this._badgeCache.get(label);
    if (!entry) {
      entry = createBadgeTexture(label);
      this._badgeCache.set(label, entry);
    }
    return entry;
  }

  _addLine(p1, p2, { color = GUIDE_COLOR, dashed = false } = {}) {
    const geom = new THREE.BufferGeometry().setFromPoints([p1, p2]);
    let mat;
    if (dashed) {
      mat = new THREE.LineDashedMaterial({
        color,
        dashSize: 0.08,
        gapSize: 0.05,
        depthTest: false,
        depthWrite: false,
        transparent: true,
        opacity: 0.95,
      });
    } else {
      mat = new THREE.LineBasicMaterial({
        color,
        depthTest: false,
        depthWrite: false,
        transparent: true,
        opacity: 0.95,
      });
    }
    const line = new THREE.Line(geom, mat);
    if (dashed) {
      line.computeLineDistances();
    }
    line.renderOrder = 26;
    line.raycast = () => {};
    this.group.add(line);
    this._disposables.push(geom, mat);
    return line;
  }

  _addCrossTick(u, v, depth, plane, sizeDoc = 5) {
    const a1 = planeToWorld(u - sizeDoc, v - sizeDoc, depth, plane);
    const a2 = planeToWorld(u + sizeDoc, v + sizeDoc, depth, plane);
    const b1 = planeToWorld(u - sizeDoc, v + sizeDoc, depth, plane);
    const b2 = planeToWorld(u + sizeDoc, v - sizeDoc, depth, plane);
    this._addLine(a1, a2, { color: GUIDE_COLOR });
    this._addLine(b1, b2, { color: GUIDE_COLOR });
  }

  _addBadgeSprite(worldPos, label) {
    const { texture, aspect } = this._getBadge(label);
    const mat = new THREE.SpriteMaterial({
      map: texture,
      depthTest: false,
      depthWrite: false,
      transparent: true,
    });
    const sprite = new THREE.Sprite(mat);
    sprite.position.copy(worldPos);
    sprite.renderOrder = 30;
    sprite.raycast = () => {};
    sprite.userData.badgeAspect = aspect;
    this.group.add(sprite);
    this._sprites.push(sprite);
    this._disposables.push(mat);
    return sprite;
  }

  updateCameraScale(camera, viewportHeight = 600) {
    if (!camera || this._sprites.length === 0) return;
    const h = Math.max(1, viewportHeight);
    const fovRad = THREE.MathUtils.degToRad(camera.fov || 45);
    const tanHalf = Math.tan(fovRad / 2);
    const targetPxHeight = 20;

    for (const sprite of this._sprites) {
      const dist = Math.max(0.2, camera.position.distanceTo(sprite.position));
      const worldPerPx = (2 * dist * tanHalf) / h;
      const worldH = targetPxHeight * worldPerPx;
      const aspect = sprite.userData.badgeAspect || 2.0;
      sprite.scale.set(worldH * aspect, worldH, 1);
    }
  }

  setGuides(guides = [], context = {}) {
    this._clearObjects();
    this._activeGuides = Array.isArray(guides) ? guides : [];
    if (this._activeGuides.length === 0) return;

    const plane = context.plane || 'xy';
    const planeDepth = context.planeDepth ?? 0;
    const boxes = context.boxes || {};
    const movingPos = context.movingPos || null;

    for (const g of this._activeGuides) {
      if (g.kind === 'alignment') {
        const isVertical = g.axis === 'u';
        const p1 = isVertical
          ? planeToWorld(g.value, g.start, planeDepth, plane)
          : planeToWorld(g.start, g.value, planeDepth, plane);
        const p2 = isVertical
          ? planeToWorld(g.value, g.end, planeDepth, plane)
          : planeToWorld(g.end, g.value, planeDepth, plane);

        this._addLine(p1, p2, {
          color: g.anchorType === 'center' ? GUIDE_CENTER_COLOR : GUIDE_COLOR,
          dashed: g.anchorType === 'center',
        });

        if (isVertical) {
          this._addCrossTick(g.value, g.start, planeDepth, plane);
          this._addCrossTick(g.value, g.end, planeDepth, plane);
        } else {
          this._addCrossTick(g.start, g.value, planeDepth, plane);
          this._addCrossTick(g.end, g.value, planeDepth, plane);
        }
      } else if (g.kind === 'spacing') {
        const isHorizontal = g.axis === 'u';
        const label = `${Math.round(g.gap)} px`;
        const capDoc = 7;

        for (const seg of g.segments || []) {
          const p1 = isHorizontal
            ? planeToWorld(seg.start, seg.cross, planeDepth, plane)
            : planeToWorld(seg.cross, seg.start, planeDepth, plane);
          const p2 = isHorizontal
            ? planeToWorld(seg.end, seg.cross, planeDepth, plane)
            : planeToWorld(seg.cross, seg.end, planeDepth, plane);

          this._addLine(p1, p2, { color: GUIDE_COLOR });

          if (isHorizontal) {
            this._addLine(
              planeToWorld(seg.start, seg.cross - capDoc, planeDepth, plane),
              planeToWorld(seg.start, seg.cross + capDoc, planeDepth, plane),
              { color: GUIDE_COLOR }
            );
            this._addLine(
              planeToWorld(seg.end, seg.cross - capDoc, planeDepth, plane),
              planeToWorld(seg.end, seg.cross + capDoc, planeDepth, plane),
              { color: GUIDE_COLOR }
            );
          } else {
            this._addLine(
              planeToWorld(seg.cross - capDoc, seg.start, planeDepth, plane),
              planeToWorld(seg.cross + capDoc, seg.start, planeDepth, plane),
              { color: GUIDE_COLOR }
            );
            this._addLine(
              planeToWorld(seg.cross - capDoc, seg.end, planeDepth, plane),
              planeToWorld(seg.cross + capDoc, seg.end, planeDepth, plane),
              { color: GUIDE_COLOR }
            );
          }

          const mid = p1.clone().add(p2).multiplyScalar(0.5);
          this._addBadgeSprite(mid, label);
        }
      } else if (g.kind === 'depth-alignment' && movingPos) {
        const srcVec = new THREE.Vector3(
          movingPos.x * SCENE_SCALE,
          movingPos.y * SCENE_SCALE,
          movingPos.z * SCENE_SCALE
        );
        for (const tid of g.targetIds || []) {
          const targetBox = boxes[tid];
          if (!targetBox) continue;
          const dstVec = new THREE.Vector3(
            targetBox.x * SCENE_SCALE,
            targetBox.y * SCENE_SCALE,
            targetBox.z * SCENE_SCALE
          );
          this._addLine(srcVec, dstVec, { color: GUIDE_CENTER_COLOR, dashed: true });
        }
        const axisName = plane === 'xz' ? 'Y' : plane === 'yz' ? 'X' : 'Z';
        const badgePos = srcVec.clone().add(new THREE.Vector3(0, 0.22, 0));
        this._addBadgeSprite(badgePos, `${axisName} ${Math.round(g.value)}`);
      }
    }
  }

  _clearObjects() {
    while (this.group.children.length > 0) {
      this.group.remove(this.group.children[0]);
    }
    for (const d of this._disposables) {
      d.dispose?.();
    }
    this._disposables = [];
    this._sprites = [];
  }

  clear() {
    this._activeGuides = [];
    this._clearObjects();
  }

  dispose() {
    this.clear();
    for (const { texture } of this._badgeCache.values()) {
      texture.dispose();
    }
    this._badgeCache.clear();
    this.parentGroup.remove(this.group);
  }
}
