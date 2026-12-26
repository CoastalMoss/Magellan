import * as THREE from '../../vendor/three/three.module.js';

export const SCENE_SCALE = 0.01;

const SELECTION_COLOR = 0x2563eb;
const CONNECT_SOURCE_COLOR = 0x059669;
const COLLISION_COLOR = 0xdc2626;

export function isTransparentColor(value) {
  if (typeof value !== 'string') return true;
  const norm = value.trim().toLowerCase();
  return norm === '' || norm === 'transparent' || norm === 'none';
}

export function safeThreeColor(value, fallback = '#ffffff') {
  const candidate = isTransparentColor(value) ? fallback : value.trim();
  try {
    return new THREE.Color(candidate);
  } catch {
    return new THREE.Color(fallback);
  }
}

function getShapeTextWidthRatio(shape) {
  if (shape === 'diamond') return 0.58;
  if (shape === 'circle' || shape === 'hexagon' || shape === 'pentagon') return 0.72;
  return 0.86;
}

function wrapTextLines(ctx, text, maxWidth) {
  const rawParagraphs = String(text ?? '').split('\n');
  const lines = [];
  for (const paragraph of rawParagraphs) {
    if (paragraph.length === 0) {
      lines.push('');
      continue;
    }
    const words = paragraph.split(/(\s+)/);
    let current = '';
    for (const token of words) {
      if (token.length === 0) continue;
      const test = current + token;
      if (current.length > 0 && ctx.measureText(test.trimEnd()).width > maxWidth) {
        lines.push(current.trimEnd());
        const trimmed = token.trimStart();
        if (ctx.measureText(trimmed).width > maxWidth) {
          let chunk = '';
          for (const ch of trimmed) {
            if (chunk.length > 0 && ctx.measureText(chunk + ch).width > maxWidth) {
              lines.push(chunk);
              chunk = ch;
            } else {
              chunk += ch;
            }
          }
          current = chunk;
        } else {
          current = trimmed;
        }
      } else {
        current = test;
      }
    }
    lines.push(current.trimEnd());
  }
  return lines.length > 0 ? lines : [''];
}

function getCameraHandleFace(camera) {
  if (!camera) return { face: 'xy', sign: 1 };
  const camDir = new THREE.Vector3();
  camera.getWorldDirection(camDir);
  const ax = Math.abs(camDir.x);
  const ay = Math.abs(camDir.y);
  const az = Math.abs(camDir.z);
  if (ay > 0.7 && ay >= ax && ay >= az) {
    return { face: 'xz', sign: camDir.y <= 0 ? 1 : -1 };
  }
  if (ax > 0.7 && ax >= ay && ax >= az) {
    return { face: 'yz', sign: camDir.x <= 0 ? 1 : -1 };
  }
  return { face: 'xy', sign: camDir.z <= 0 ? 1 : -1 };
}

function traceCanvasShape(ctx, shape, x, y, w, h, dpiScale = 1) {
  ctx.beginPath();
  switch (shape) {
    case 'rect':
    case 'text': {
      ctx.rect(x, y, w, h);
      break;
    }
    case 'rounded': {
      const r = Math.min(14 * (w / 160), w * 0.22, h * 0.35);
      ctx.moveTo(x + r, y);
      ctx.lineTo(x + w - r, y);
      ctx.quadraticCurveTo(x + w, y, x + w, y + r);
      ctx.lineTo(x + w, y + h - r);
      ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      ctx.lineTo(x + r, y + h);
      ctx.quadraticCurveTo(x, y + h, x, y + h - r);
      ctx.lineTo(x, y + r);
      ctx.quadraticCurveTo(x, y, x + r, y);
      ctx.closePath();
      break;
    }
    case 'circle': {
      ctx.ellipse(x + w / 2, y + h / 2, w / 2, h / 2, 0, 0, Math.PI * 2);
      ctx.closePath();
      break;
    }
    case 'diamond': {
      ctx.moveTo(x + w / 2, y);
      ctx.lineTo(x + w, y + h / 2);
      ctx.lineTo(x + w / 2, y + h);
      ctx.lineTo(x, y + h / 2);
      ctx.closePath();
      break;
    }
    case 'hexagon': {
      const inset = Math.min(w * 0.18, h * 0.45);
      ctx.moveTo(x + inset, y);
      ctx.lineTo(x + w - inset, y);
      ctx.lineTo(x + w, y + h / 2);
      ctx.lineTo(x + w - inset, y + h);
      ctx.lineTo(x + inset, y + h);
      ctx.lineTo(x, y + h / 2);
      ctx.closePath();
      break;
    }
    case 'pentagon': {
      const tip = Math.min(28 * dpiScale, w * 0.22);
      const xBody = x + w - tip;
      ctx.moveTo(x, y);
      ctx.lineTo(xBody, y);
      ctx.lineTo(x + w, y + h / 2);
      ctx.lineTo(xBody, y + h);
      ctx.lineTo(x, y + h);
      ctx.closePath();
      break;
    }
    case 'sticky': {
      const fold = Math.min(w * 0.16, h * 0.25, 24 * (w / 160));
      ctx.moveTo(x, y);
      ctx.lineTo(x + w, y);
      ctx.lineTo(x + w, y + h - fold);
      ctx.lineTo(x + w - fold, y + h);
      ctx.lineTo(x, y + h);
      ctx.closePath();
      break;
    }
    case 'cylinder': {
      const ry = Math.min(h * 0.16, w * 0.16);
      ctx.moveTo(x, y + ry);
      ctx.ellipse(x + w / 2, y + ry, w / 2, ry, 0, Math.PI, 0, false);
      ctx.lineTo(x + w, y + h - ry);
      ctx.ellipse(x + w / 2, y + h - ry, w / 2, ry, 0, 0, Math.PI, false);
      ctx.closePath();
      break;
    }
    default: {
      ctx.rect(x, y, w, h);
      break;
    }
  }
}

function createBoxCanvasTexture(box) {
  const MAX_TEX_DIM = 2048;
  const maxDim = Math.max(box.width, box.height, 1);
  let dpiScale = Math.min(4, Math.max(2, Math.floor(1024 / maxDim)));
  if (maxDim * dpiScale > MAX_TEX_DIM) {
    dpiScale = MAX_TEX_DIM / maxDim;
  }
  const cw = Math.min(MAX_TEX_DIM, Math.max(64, Math.round(box.width * dpiScale)));
  const ch = Math.min(MAX_TEX_DIM, Math.max(48, Math.round(box.height * dpiScale)));

  const canvas = document.createElement('canvas');
  canvas.width = cw;
  canvas.height = ch;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, cw, ch);

  const pad = Math.max(2, Math.round(2 * dpiScale));
  const sw = cw - pad * 2;
  const sh = ch - pad * 2;

  const hasFill = !isTransparentColor(box.fillColor);
  const hasBorder = !isTransparentColor(box.borderColor);

  traceCanvasShape(ctx, box.shape, pad, pad, sw, sh, dpiScale);

  if (hasFill) {
    ctx.fillStyle = box.fillColor;
    ctx.fill();
  }

  if (box.shape === 'sticky' && hasFill) {
    const fold = Math.min(sw * 0.16, sh * 0.25, 24 * (sw / 160));
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(pad + sw - fold, pad + sh);
    ctx.lineTo(pad + sw - fold, pad + sh - fold);
    ctx.lineTo(pad + sw, pad + sh - fold);
    ctx.closePath();
    ctx.fillStyle = 'rgba(0, 0, 0, 0.10)';
    ctx.fill();
    ctx.restore();
    traceCanvasShape(ctx, box.shape, pad, pad, sw, sh, dpiScale);
  }

  if (hasBorder) {
    ctx.lineWidth = Math.max(1.5, 2 * dpiScale);
    ctx.strokeStyle = box.borderColor;
    ctx.stroke();
  }

  if (box.shape === 'cylinder' && hasBorder) {
    const ry = Math.min(sh * 0.16, sw * 0.16);
    ctx.beginPath();
    ctx.ellipse(pad + sw / 2, pad + ry, sw / 2, ry, 0, 0, Math.PI, false);
    ctx.lineWidth = Math.max(1.2, 1.6 * dpiScale);
    ctx.strokeStyle = box.borderColor;
    ctx.stroke();
  }

  // Multi-line wrapped text
  const textContent = String(box.text ?? '');
  if (textContent.length > 0) {
    let fontSizePx = (box.fontSize || 14) * dpiScale;
    const textMaxWidth = Math.max(16, sw * getShapeTextWidthRatio(box.shape));
    const textMaxHeight = Math.max(16, sh * 0.84);
    const fontFamily = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';

    ctx.font = `500 ${fontSizePx}px ${fontFamily}`;
    let lines = wrapTextLines(ctx, textContent, textMaxWidth);
    let lineHeight = fontSizePx * 1.25;

    while (lines.length * lineHeight > textMaxHeight && fontSizePx > 7 * dpiScale) {
      fontSizePx *= 0.88;
      ctx.font = `500 ${fontSizePx}px ${fontFamily}`;
      lines = wrapTextLines(ctx, textContent, textMaxWidth);
      lineHeight = fontSizePx * 1.25;
    }

    ctx.fillStyle = isTransparentColor(box.textColor) ? '#1a1a1a' : box.textColor;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    const totalH = lines.length * lineHeight;
    const startY = ch / 2 - totalH / 2 + lineHeight / 2 + (box.shape === 'cylinder' ? sh * 0.05 : 0);
    for (let i = 0; i < lines.length; i += 1) {
      ctx.fillText(lines[i], cw / 2, startY + i * lineHeight, textMaxWidth);
    }
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  texture.needsUpdate = true;
  return texture;
}

function createExtrudeShape2D(shape, w, h) {
  const hw = w / 2;
  const hh = h / 2;
  const s = new THREE.Shape();

  switch (shape) {
    case 'rounded': {
      const r = Math.min(0.14, w * 0.22, h * 0.35);
      s.moveTo(-hw + r, -hh);
      s.lineTo(hw - r, -hh);
      s.quadraticCurveTo(hw, -hh, hw, -hh + r);
      s.lineTo(hw, hh - r);
      s.quadraticCurveTo(hw, hh, hw - r, hh);
      s.lineTo(-hw + r, hh);
      s.quadraticCurveTo(-hw, hh, -hw, hh - r);
      s.lineTo(-hw, -hh + r);
      s.quadraticCurveTo(-hw, -hh, -hw + r, -hh);
      break;
    }
    case 'circle': {
      s.absellipse(0, 0, hw, hh, 0, Math.PI * 2, false, 0);
      break;
    }
    case 'diamond': {
      s.moveTo(0, hh);
      s.lineTo(hw, 0);
      s.lineTo(0, -hh);
      s.lineTo(-hw, 0);
      s.closePath();
      break;
    }
    case 'hexagon': {
      const inset = Math.min(w * 0.18, h * 0.45);
      s.moveTo(-hw + inset, hh);
      s.lineTo(hw - inset, hh);
      s.lineTo(hw, 0);
      s.lineTo(hw - inset, -hh);
      s.lineTo(-hw + inset, -hh);
      s.lineTo(-hw, 0);
      s.closePath();
      break;
    }
    case 'pentagon': {
      const tip = Math.min(0.28, w * 0.22);
      s.moveTo(-hw, hh);
      s.lineTo(hw - tip, hh);
      s.lineTo(hw, 0);
      s.lineTo(hw - tip, -hh);
      s.lineTo(-hw, -hh);
      s.closePath();
      break;
    }
    case 'sticky': {
      const fold = Math.min(w * 0.16, h * 0.25, 0.24);
      s.moveTo(-hw, hh);
      s.lineTo(hw, hh);
      s.lineTo(hw, -hh + fold);
      s.lineTo(hw - fold, -hh);
      s.lineTo(-hw, -hh);
      s.closePath();
      break;
    }
    case 'cylinder': {
      const ry = Math.min(h * 0.16, w * 0.16);
      s.moveTo(-hw, hh - ry);
      s.absellipse(0, hh - ry, hw, ry, Math.PI, 0, true, 0);
      s.lineTo(hw, -hh + ry);
      s.absellipse(0, -hh + ry, hw, ry, 0, -Math.PI, true, 0);
      s.closePath();
      break;
    }
    default: {
      s.moveTo(-hw, -hh);
      s.lineTo(hw, -hh);
      s.lineTo(hw, hh);
      s.lineTo(-hw, hh);
      s.closePath();
      break;
    }
  }
  return s;
}

function buildExtrudedBoxGeometry(shape, w, h, d) {
  const shape2d = createExtrudeShape2D(shape, w, h);
  const raw = new THREE.ExtrudeGeometry(shape2d, {
    depth: d,
    bevelEnabled: false,
    curveSegments: 24,
  });
  raw.translate(0, 0, -d / 2);
  const geom = raw.toNonIndexed();
  raw.dispose();
  geom.computeVertexNormals();

  const posAttr = geom.getAttribute('position');
  const normAttr = geom.getAttribute('normal');
  const vertexCount = posAttr.count;
  const uvs = new Float32Array(vertexCount * 2);

  geom.clearGroups();
  let currentGroup = -1;
  let groupStart = 0;

  for (let i = 0; i < vertexCount; i += 3) {
    const nz = (normAttr.getZ(i) + normAttr.getZ(i + 1) + normAttr.getZ(i + 2)) / 3;
    let matIndex = 1; // side wall
    if (nz > 0.5) {
      matIndex = 0; // front cap
    } else if (nz < -0.5) {
      matIndex = 0; // back cap (UV mirrored horizontally so text reads forwards)
    }

    for (let k = 0; k < 3; k += 1) {
      const idx = i + k;
      const vx = posAttr.getX(idx);
      const vy = posAttr.getY(idx);
      if (nz > 0.5) {
        uvs[idx * 2] = vx / w + 0.5;
        uvs[idx * 2 + 1] = vy / h + 0.5;
      } else if (nz < -0.5) {
        uvs[idx * 2] = 0.5 - vx / w;
        uvs[idx * 2 + 1] = vy / h + 0.5;
      } else {
        uvs[idx * 2] = 0;
        uvs[idx * 2 + 1] = 0;
      }
    }

    if (matIndex !== currentGroup) {
      if (currentGroup !== -1) {
        geom.addGroup(groupStart, i - groupStart, currentGroup);
      }
      currentGroup = matIndex;
      groupStart = i;
    }
  }
  if (currentGroup !== -1 && vertexCount > groupStart) {
    geom.addGroup(groupStart, vertexCount - groupStart, currentGroup);
  }

  geom.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
  return geom;
}

export class BoxMesh3D {
  constructor(box) {
    this.boxId = box.id;
    this.group = new THREE.Group();
    this.group.userData = { entityType: 'box', boxId: box.id };

    this._geomKey = null;
    this._texKey = null;
    this._geometry = null;
    this._edgeGeometry = null;
    this._texture = null;
    this._materials = [];
    this._mesh = null;

    this._selectionOutline = null;
    this._connectOutline = null;
    this._collisionOutline = null;
    this._collisionTint = null;

    this._handlesGroup = new THREE.Group();
    this._zHandlePickables = [];
    this._resizeHandlePickables = [];
    this._handleDisposables = [];
    this.group.add(this._handlesGroup);

    this._box = null;
    this._previewPos = null;
    this._previewSize = null;
    this._handleFace = 'xy';
    this._handleSign = 1;
    this._lastState = {
      selected: false,
      connectSource: false,
      colliding: false,
      activeTool: 'select',
      activePlane: 'xy',
      handleFace: 'xy',
      handleSign: 1,
      w: 0,
      h: 0,
      d: 0,
    };
  }

  update(box, state = {}) {
    this._box = box;
    this._previewPos = null;
    this._previewSize = null;

    const {
      selected = false,
      connectSource = false,
      colliding = false,
      activeTool = 'select',
      activePlane = 'xy',
    } = state;

    const w = box.width * SCENE_SCALE;
    const h = box.height * SCENE_SCALE;
    const d = box.depth * SCENE_SCALE;

    const geomKey = `${box.shape}|${box.width}|${box.height}|${box.depth}`;
    const texKey = JSON.stringify([
      box.text,
      box.width,
      box.height,
      box.shape,
      box.fillColor,
      box.borderColor,
      box.textColor,
      box.fontSize,
    ]);

    const geomChanged = geomKey !== this._geomKey;
    const texChanged = texKey !== this._texKey;

    if (texChanged) {
      if (this._texture) {
        this._texture.dispose();
      }
      this._texture = createBoxCanvasTexture(box);
      this._texKey = texKey;
    }

    if (geomChanged || texChanged) {
      this._rebuildMesh(box, w, h, d, geomChanged);
      this._geomKey = geomKey;
    }

    this.group.position.set(box.x * SCENE_SCALE, box.y * SCENE_SCALE, box.z * SCENE_SCALE);
    this.group.scale.set(1, 1, 1);

    this._updateHighlights({ selected, connectSource, colliding });
    this._updateHandles({
      selected,
      activeTool,
      activePlane,
      handleFace: this._handleFace,
      handleSign: this._handleSign,
      w,
      h,
      d,
    });
    this._lastState = {
      selected,
      connectSource,
      colliding,
      activeTool,
      activePlane,
      handleFace: this._handleFace,
      handleSign: this._handleSign,
      w,
      h,
      d,
    };
  }

  setHandleOrientation(face, sign) {
    if (face === this._handleFace && sign === this._handleSign) return;
    this._handleFace = face;
    this._handleSign = sign;
    if (this._handlesGroup.visible && this._box) {
      const w = this._box.width * SCENE_SCALE;
      const h = this._box.height * SCENE_SCALE;
      const d = this._box.depth * SCENE_SCALE;
      this._updateHandles({
        selected: this._lastState.selected,
        activeTool: this._lastState.activeTool,
        activePlane: this._lastState.activePlane,
        handleFace: face,
        handleSign: sign,
        w,
        h,
        d,
      });
      this._lastState = {
        ...this._lastState,
        handleFace: face,
        handleSign: sign,
      };
    }
  }

  setPreviewPosition(x, y, z) {
    this._previewPos = { x, y, z };
    this.group.position.set(x * SCENE_SCALE, y * SCENE_SCALE, z * SCENE_SCALE);
  }

  setPreviewSize(width, height, depth) {
    if (!this._box) return;
    this._previewSize = { width, height, depth };
    const sx = width / this._box.width;
    const sy = height / this._box.height;
    const sz = depth / this._box.depth;
    this.group.scale.set(sx, sy, sz);
  }

  clearPreview() {
    if (!this._box) return;
    this._previewPos = null;
    this._previewSize = null;
    this.group.position.set(
      this._box.x * SCENE_SCALE,
      this._box.y * SCENE_SCALE,
      this._box.z * SCENE_SCALE
    );
    this.group.scale.set(1, 1, 1);
  }

  getEffectiveBox() {
    if (!this._box) return null;
    return {
      ...this._box,
      ...(this._previewPos || {}),
      ...(this._previewSize || {}),
    };
  }

  getPickables() {
    const items = [];
    if (this._mesh) items.push(this._mesh);
    items.push(...this._zHandlePickables);
    items.push(...this._resizeHandlePickables);
    return items;
  }

  _rebuildMesh(box, w, h, d, geomChanged) {
    if (geomChanged || !this._geometry) {
      this._disposeGeometry();
      if (box.shape === 'rect' || box.shape === 'text') {
        this._geometry = new THREE.BoxGeometry(w, h, d);
      } else {
        this._geometry = buildExtrudedBoxGeometry(box.shape, w, h, d);
      }
      this._edgeGeometry = new THREE.EdgesGeometry(this._geometry, 25);
    }

    this._disposeMaterials();

    if (box.shape === 'text') {
      const bothTransparent =
        isTransparentColor(box.fillColor) && isTransparentColor(box.borderColor);
      let sideMat;
      if (bothTransparent) {
        sideMat = new THREE.MeshBasicMaterial({
          transparent: true,
          opacity: 0,
          depthWrite: false,
        });
      } else {
        const sideFallback = isTransparentColor(box.fillColor) ? '#cbd5e1' : box.fillColor;
        const sideColor = isTransparentColor(box.borderColor)
          ? safeThreeColor(sideFallback, '#cbd5e1')
          : safeThreeColor(box.borderColor, '#475569');
        sideMat = new THREE.MeshStandardMaterial({
          color: sideColor,
          roughness: 0.7,
          metalness: 0.05,
        });
      }
      const faceMat = new THREE.MeshBasicMaterial({
        map: this._texture,
        transparent: true,
        alphaTest: 0.01,
        side: THREE.FrontSide,
      });
      this._materials = [sideMat, sideMat, sideMat, sideMat, faceMat, faceMat];
    } else if (box.shape === 'rect') {
      const sideFallback = isTransparentColor(box.fillColor) ? '#cbd5e1' : box.fillColor;
      const sideColor = isTransparentColor(box.borderColor)
        ? safeThreeColor(sideFallback, '#cbd5e1')
        : safeThreeColor(box.borderColor, '#475569');
      const sideMat = new THREE.MeshStandardMaterial({
        color: sideColor,
        roughness: 0.7,
        metalness: 0.05,
      });
      const faceMat = new THREE.MeshBasicMaterial({
        map: this._texture,
        transparent: true,
        alphaTest: 0.02,
      });
      this._materials = [sideMat, sideMat, sideMat, sideMat, faceMat, faceMat];
    } else {
      const sideFallback = isTransparentColor(box.fillColor) ? '#cbd5e1' : box.fillColor;
      const sideColor = isTransparentColor(box.borderColor)
        ? safeThreeColor(sideFallback, '#cbd5e1')
        : safeThreeColor(box.borderColor, '#475569');
      const sideMat = new THREE.MeshStandardMaterial({
        color: sideColor,
        roughness: 0.7,
        metalness: 0.05,
      });
      const faceMat = new THREE.MeshBasicMaterial({
        map: this._texture,
        transparent: true,
        alphaTest: 0.02,
      });
      this._materials = [faceMat, sideMat];
    }

    if (this._mesh) {
      this.group.remove(this._mesh);
    }
    this._mesh = new THREE.Mesh(this._geometry, this._materials);
    this._mesh.userData = { entityType: 'box', boxId: this.boxId };
    this.group.add(this._mesh);

    this._rebuildOverlays(w, h, d);
  }

  _rebuildOverlays() {
    this._disposeOverlays();

    const makeOutline = (colorHex, scale) => {
      const mat = new THREE.LineBasicMaterial({ color: colorHex });
      const lines = new THREE.LineSegments(this._edgeGeometry, mat);
      lines.scale.set(scale, scale, scale);
      lines.visible = false;
      lines.raycast = () => {};
      this.group.add(lines);
      return lines;
    };

    this._selectionOutline = makeOutline(SELECTION_COLOR, 1.02);
    this._connectOutline = makeOutline(CONNECT_SOURCE_COLOR, 1.03);
    this._collisionOutline = makeOutline(COLLISION_COLOR, 1.04);

    const tintMat = new THREE.MeshBasicMaterial({
      color: COLLISION_COLOR,
      transparent: true,
      opacity: 0.28,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
    this._collisionTint = new THREE.Mesh(this._geometry, tintMat);
    this._collisionTint.scale.set(1.025, 1.025, 1.08);
    this._collisionTint.visible = false;
    this._collisionTint.raycast = () => {};
    this.group.add(this._collisionTint);
  }

  _updateHighlights({ selected, connectSource, colliding }) {
    if (this._selectionOutline) this._selectionOutline.visible = Boolean(selected);
    if (this._connectOutline) this._connectOutline.visible = Boolean(connectSource);
    if (this._collisionOutline) this._collisionOutline.visible = Boolean(colliding);
    if (this._collisionTint) this._collisionTint.visible = Boolean(colliding);
  }

  _updateHandles({
    selected,
    activeTool,
    activePlane,
    handleFace = this._handleFace,
    handleSign = this._handleSign,
    w,
    h,
    d,
  }) {
    const show = Boolean(selected && activeTool === 'select');
    const prev = this._lastState;
    const needsRebuild =
      show !== Boolean(prev.selected && prev.activeTool === 'select') ||
      activePlane !== prev.activePlane ||
      handleFace !== prev.handleFace ||
      handleSign !== prev.handleSign ||
      w !== prev.w ||
      h !== prev.h ||
      d !== prev.d ||
      this._zHandlePickables.length === 0;

    if (!show) {
      this._handlesGroup.visible = false;
      return;
    }

    this._handlesGroup.visible = true;
    if (!needsRebuild) {
      return;
    }

    this._clearHandles();

    // 1. Z-depth / normal-axis drag handle along +normalAxis of activePlane
    const normalVec =
      activePlane === 'xz'
        ? new THREE.Vector3(0, 1, 0)
        : activePlane === 'yz'
          ? new THREE.Vector3(1, 0, 0)
          : new THREE.Vector3(0, 0, 1);
    const faceOffset =
      activePlane === 'xz' ? h / 2 : activePlane === 'yz' ? w / 2 : d / 2;
    const stemLen = 0.42;

    const stemGeom = new THREE.CylinderGeometry(0.022, 0.022, stemLen, 10);
    const stemMat = new THREE.MeshBasicMaterial({ color: SELECTION_COLOR });
    const stem = new THREE.Mesh(stemGeom, stemMat);
    stem.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), normalVec);
    stem.position.copy(normalVec).multiplyScalar(faceOffset + stemLen / 2);
    stem.userData = { entityType: 'z-handle', boxId: this.boxId };

    const knobGeom = new THREE.ConeGeometry(0.075, 0.16, 14);
    const knobMat = new THREE.MeshBasicMaterial({ color: 0x0284c7 });
    const knob = new THREE.Mesh(knobGeom, knobMat);
    knob.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), normalVec);
    knob.position.copy(normalVec).multiplyScalar(faceOffset + stemLen + 0.08);
    knob.userData = { entityType: 'z-handle', boxId: this.boxId };

    const hitGeom = new THREE.SphereGeometry(0.15, 10, 10);
    const hitMat = new THREE.MeshBasicMaterial({
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    const hitSphere = new THREE.Mesh(hitGeom, hitMat);
    hitSphere.position.copy(knob.position);
    hitSphere.userData = { entityType: 'z-handle', boxId: this.boxId };

    this._handlesGroup.add(stem, knob, hitSphere);
    this._zHandlePickables.push(stem, knob, hitSphere);
    this._handleDisposables.push(stemGeom, stemMat, knobGeom, knobMat, hitGeom, hitMat);

    // 2. 4 Corner resize handles on the camera-facing box face
    const cornerGeom = new THREE.BoxGeometry(0.085, 0.085, 0.085);
    const cornerMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
    const cornerBorderGeom = new THREE.EdgesGeometry(cornerGeom);
    const cornerBorderMat = new THREE.LineBasicMaterial({ color: SELECTION_COLOR });
    const hitRadius = handleFace === 'xy' ? 0.12 : 0.075;
    const cornerHitGeom = new THREE.SphereGeometry(hitRadius, 8, 8);
    const cornerHitMat = new THREE.MeshBasicMaterial({
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    this._handleDisposables.push(
      cornerGeom,
      cornerMat,
      cornerBorderGeom,
      cornerBorderMat,
      cornerHitGeom,
      cornerHitMat
    );

    const corners = [
      [-1, 1],
      [1, 1],
      [-1, -1],
      [1, -1],
    ];
    for (const [cx, cy] of corners) {
      const handle = new THREE.Mesh(cornerGeom, cornerMat);
      if (handleFace === 'xz') {
        handle.position.set((cx * w) / 2, handleSign * (h / 2 + 0.03), (cy * d) / 2);
      } else if (handleFace === 'yz') {
        handle.position.set(handleSign * (w / 2 + 0.03), (cy * h) / 2, (cx * d) / 2);
      } else {
        handle.position.set((cx * w) / 2, (cy * h) / 2, handleSign * (d / 2 + 0.03));
      }
      handle.userData = {
        entityType: 'resize-handle',
        boxId: this.boxId,
        cornerX: cx,
        cornerY: cy,
        face: handleFace,
        faceSign: handleSign,
      };
      const border = new THREE.LineSegments(cornerBorderGeom, cornerBorderMat);
      border.raycast = () => {};
      handle.add(border);

      const hit = new THREE.Mesh(cornerHitGeom, cornerHitMat);
      hit.position.copy(handle.position);
      hit.userData = {
        entityType: 'resize-handle',
        boxId: this.boxId,
        cornerX: cx,
        cornerY: cy,
        face: handleFace,
        faceSign: handleSign,
      };

      this._handlesGroup.add(handle, hit);
      this._resizeHandlePickables.push(handle, hit);
    }
  }

  _clearHandles() {
    while (this._handlesGroup.children.length > 0) {
      this._handlesGroup.remove(this._handlesGroup.children[0]);
    }
    this._zHandlePickables = [];
    this._resizeHandlePickables = [];
    for (const d of this._handleDisposables) {
      d.dispose();
    }
    this._handleDisposables = [];
  }

  _disposeOverlays() {
    for (const obj of [
      this._selectionOutline,
      this._connectOutline,
      this._collisionOutline,
      this._collisionTint,
    ]) {
      if (obj) {
        this.group.remove(obj);
        if (obj.material) obj.material.dispose();
      }
    }
    this._selectionOutline = null;
    this._connectOutline = null;
    this._collisionOutline = null;
    this._collisionTint = null;
  }

  _disposeGeometry() {
    if (this._geometry) {
      this._geometry.dispose();
      this._geometry = null;
    }
    if (this._edgeGeometry) {
      this._edgeGeometry.dispose();
      this._edgeGeometry = null;
    }
  }

  _disposeMaterials() {
    const seen = new Set();
    for (const mat of this._materials) {
      if (mat && !seen.has(mat)) {
        seen.add(mat);
        mat.dispose();
      }
    }
    this._materials = [];
  }

  dispose() {
    this._clearHandles();
    this._disposeOverlays();
    if (this._mesh) {
      this.group.remove(this._mesh);
      this._mesh = null;
    }
    this._disposeMaterials();
    this._disposeGeometry();
    if (this._texture) {
      this._texture.dispose();
      this._texture = null;
    }
  }
}

export class BoxManager3D {
  constructor(parentGroup) {
    this.parentGroup = parentGroup;
    this.entries = new Map();
  }

  update(doc, uiState = {}) {
    const selectedSet = new Set(uiState.selectedBoxIds || []);
    const collidingSet = new Set(uiState.collidingBoxIds || []);
    const activeTool = uiState.activeTool || 'select';
    const connectSourceId = uiState.connectSourceId || null;
    const activePlane = doc.activePlane || 'xy';

    const seen = new Set();
    for (const [id, box] of Object.entries(doc.boxes)) {
      seen.add(id);
      let entry = this.entries.get(id);
      if (!entry) {
        entry = new BoxMesh3D(box);
        this.entries.set(id, entry);
        this.parentGroup.add(entry.group);
      }
      entry.update(box, {
        selected: selectedSet.has(id),
        connectSource: connectSourceId === id,
        colliding: collidingSet.has(id),
        activeTool,
        activePlane,
      });
    }

    for (const [id, entry] of this.entries.entries()) {
      if (!seen.has(id)) {
        this.parentGroup.remove(entry.group);
        entry.dispose();
        this.entries.delete(id);
      }
    }
  }

  get(boxId) {
    return this.entries.get(boxId) || null;
  }

  updateHandleOrientations(camera) {
    if (!camera) return;
    const { face, sign } = getCameraHandleFace(camera);
    for (const entry of this.entries.values()) {
      if (entry._handlesGroup.visible) {
        entry.setHandleOrientation(face, sign);
      }
    }
  }

  getPickables(activeTool = 'select') {
    const zHandles = [];
    const resizeHandles = [];
    const boxes = [];
    for (const entry of this.entries.values()) {
      if (activeTool === 'select' && entry._handlesGroup.visible) {
        zHandles.push(...entry._zHandlePickables);
        resizeHandles.push(...entry._resizeHandlePickables);
      }
      if (entry._mesh) {
        boxes.push(entry._mesh);
      }
    }
    return { zHandles, resizeHandles, boxes };
  }

  dispose() {
    for (const entry of this.entries.values()) {
      this.parentGroup.remove(entry.group);
      entry.dispose();
    }
    this.entries.clear();
  }
}
