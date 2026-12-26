import * as THREE from '../../vendor/three/three.module.js';
import { SCENE_SCALE } from './BoxMesh3D.js';

export function computeBoxScreenBounds(box, camera, containerEl) {
  if (!box || !camera || !containerEl) return null;
  const rect = containerEl.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return null;

  camera.updateMatrixWorld();

  const cx = box.x * SCENE_SCALE;
  const cy = box.y * SCENE_SCALE;
  const cz = box.z * SCENE_SCALE;
  const hw = (box.width * SCENE_SCALE) / 2;
  const hh = (box.height * SCENE_SCALE) / 2;
  const hd = (box.depth * SCENE_SCALE) / 2;

  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  let anyInFront = false;

  const v = new THREE.Vector3();
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      for (const sz of [-1, 1]) {
        v.set(cx + sx * hw, cy + sy * hh, cz + sz * hd);
        v.project(camera);
        if (v.z <= 1) {
          anyInFront = true;
        }
        const px = (v.x + 1) * 0.5 * rect.width;
        const py = (-v.y + 1) * 0.5 * rect.height;
        if (px < minX) minX = px;
        if (px > maxX) maxX = px;
        if (py < minY) minY = py;
        if (py > maxY) maxY = py;
      }
    }
  }

  const width = Math.max(1, maxX - minX);
  const height = Math.max(1, maxY - minY);
  const localLeft = minX;
  const localTop = minY;
  const localRight = maxX;
  const localBottom = maxY;
  const localCenterX = (localLeft + localRight) / 2;
  const localCenterY = (localTop + localBottom) / 2;

  const visible =
    anyInFront &&
    localRight >= 0 &&
    localLeft <= rect.width &&
    localBottom >= 0 &&
    localTop <= rect.height;

  return {
    left: rect.left + localLeft,
    top: rect.top + localTop,
    right: rect.left + localRight,
    bottom: rect.top + localBottom,
    width,
    height,
    centerX: rect.left + localCenterX,
    centerY: rect.top + localCenterY,
    localLeft,
    localTop,
    localCenterX,
    localCenterY,
    visible,
  };
}

export class TextEditOverlay3D {
  constructor(containerEl, camera, controls, { onCommit, onCancel } = {}) {
    this.containerEl = containerEl;
    this.camera = camera;
    this.controls = controls;
    this.onCommit = onCommit || null;
    this.onCancel = onCancel || null;

    this._layerEl = document.createElement('div');
    this._layerEl.className = 'editor3d-overlay-layer';
    Object.assign(this._layerEl.style, {
      position: 'absolute',
      inset: '0',
      pointerEvents: 'none',
      overflow: 'hidden',
      zIndex: '20',
    });
    this.containerEl.appendChild(this._layerEl);

    this._textarea = null;
    this._editingBox = null;
    this._closing = false;
    this._destroyed = false;

    this._onControlsChange = () => this.reposition();
  }

  isOpen() {
    return Boolean(this._textarea && this._editingBox && !this._closing);
  }

  getEditingBoxId() {
    return this.isOpen() ? this._editingBox.id : null;
  }

  open(box) {
    if (this._destroyed || !box) return;
    if (this._textarea && this._editingBox && this._editingBox.id === box.id) {
      this._textarea.focus();
      return;
    }
    if (this._textarea) {
      this.commit();
    }

    this._editingBox = { ...box };
    this._closing = false;

    const ta = document.createElement('textarea');
    ta.setAttribute('data-testid', 'editor3d-text-overlay');
    ta.value = box.text ?? '';
    Object.assign(ta.style, {
      position: 'absolute',
      pointerEvents: 'auto',
      boxSizing: 'border-box',
      padding: '6px 8px',
      border: '2px solid #2563eb',
      borderRadius: '6px',
      background: '#ffffff',
      color: '#0f172a',
      fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
      fontSize: `${Math.max(12, Math.min(20, box.fontSize || 14))}px`,
      lineHeight: '1.3',
      textAlign: 'center',
      resize: 'none',
      outline: 'none',
      boxShadow: '0 8px 24px rgba(15, 23, 42, 0.18)',
      zIndex: '25',
    });

    const stopOnly = (e) => {
      e.stopPropagation();
    };
    ta.addEventListener('pointerdown', stopOnly);
    ta.addEventListener('mousedown', stopOnly);
    ta.addEventListener('click', stopOnly);
    ta.addEventListener('dblclick', stopOnly);
    ta.addEventListener('wheel', stopOnly);
    ta.addEventListener('keyup', stopOnly);

    ta.addEventListener('keydown', (e) => {
      e.stopPropagation();
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        this.commit();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        this.cancel();
      }
    });

    ta.addEventListener('blur', () => {
      if (!this._closing) {
        this.commit();
      }
    });

    this._textarea = ta;
    this._layerEl.appendChild(ta);
    this.reposition(box);

    if (this.controls) {
      this.controls.addEventListener('change', this._onControlsChange);
    }

    ta.focus();
    ta.select();
  }

  reposition(updatedBox = null) {
    if (!this._textarea || !this._editingBox) return;
    if (updatedBox && updatedBox.id === this._editingBox.id) {
      this._editingBox = { ...updatedBox };
    }
    const rect = this.containerEl.getBoundingClientRect();
    const bounds = computeBoxScreenBounds(this._editingBox, this.camera, this.containerEl);
    if (!bounds || !bounds.visible) {
      this._textarea.style.display = 'none';
      return;
    }

    const w = Math.min(Math.max(140, Math.round(bounds.width)), Math.max(140, rect.width - 8));
    const h = Math.min(Math.max(56, Math.round(bounds.height)), Math.max(56, rect.height - 8));
    const left = Math.max(4, Math.min(rect.width - w - 4, Math.round(bounds.localCenterX - w / 2)));
    const top = Math.max(4, Math.min(rect.height - h - 4, Math.round(bounds.localCenterY - h / 2)));

    this._textarea.style.display = 'block';
    this._textarea.style.left = `${left}px`;
    this._textarea.style.top = `${top}px`;
    this._textarea.style.width = `${w}px`;
    this._textarea.style.height = `${h}px`;
  }

  commit() {
    if (!this._textarea || this._closing) return;
    this._closing = true;
    const boxId = this._editingBox ? this._editingBox.id : null;
    const nextText = this._textarea.value;
    this._teardownTextarea();
    if (boxId && this.onCommit) {
      this.onCommit(boxId, nextText);
    }
  }

  cancel() {
    if (!this._textarea || this._closing) return;
    this._closing = true;
    const boxId = this._editingBox ? this._editingBox.id : null;
    this._teardownTextarea();
    if (this.onCancel) {
      this.onCancel(boxId);
    }
  }

  _teardownTextarea() {
    if (this.controls) {
      this.controls.removeEventListener('change', this._onControlsChange);
    }
    if (this._textarea && this._textarea.parentNode === this._layerEl) {
      this._layerEl.removeChild(this._textarea);
    }
    this._textarea = null;
    this._editingBox = null;
    this._closing = false;
  }

  destroy() {
    this._destroyed = true;
    this._teardownTextarea();
    if (this._layerEl && this._layerEl.parentNode === this.containerEl) {
      this.containerEl.removeChild(this._layerEl);
    }
  }
}
