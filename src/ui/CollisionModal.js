function roundMetric(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return 0;
  return Math.round(num * 100) / 100;
}

function formatLabel(label, fallbackId) {
  if (typeof label === 'string' && label.trim()) {
    return label;
  }
  return String(fallbackId ?? '');
}

import { Canvas2D } from '../editor2d/Canvas2D.js';
import { Toolbar } from './Toolbar.js';
import { Inspector } from './Inspector.js';
import { Scene3D } from '../editor3d/Scene3D.js';
import { getSampleMap } from '../samples/sampleMaps.js';

export { Canvas2D, Toolbar, Inspector, Scene3D, getSampleMap };

export class CollisionModal {
  constructor(modalEl, callbacks = {}) {
    if (!modalEl) {
      throw new Error('CollisionModal requires a root modal element.');
    }
    this.el = modalEl;
    this.callbacks = callbacks;

    this.summaryEl = this.el.querySelector('[data-testid="collision-summary"]');
    this.listEl = this.el.querySelector('[data-testid="collision-list"]');
    this.dismissBtn = this.el.querySelector('[data-testid="collision-dismiss"]');

    this._previousFocus = null;
    this._destroyed = false;

    this._onDismissClick = (e) => {
      e.preventDefault();
      this.dismiss();
    };
    this._onBackdropClick = (e) => {
      if (e.target === this.el) {
        this.dismiss();
      }
    };
    this._onKeyDown = (e) => {
      if (!this.isOpen()) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        this.dismiss();
        return;
      }
      if (e.key === 'Tab') {
        e.preventDefault();
        this.dismissBtn?.focus?.();
      }
    };

    this.dismissBtn?.addEventListener('click', this._onDismissClick);
    this.el.addEventListener('click', this._onBackdropClick);
    this.el.addEventListener('keydown', this._onKeyDown);
  }

  isOpen() {
    return Boolean(this.el && !this.el.hidden);
  }

  show(plane, collisions = []) {
    if (this._destroyed) return;
    const list = Array.isArray(collisions) ? collisions : [];
    const active = document.activeElement;
    this._previousFocus = active && active instanceof HTMLElement ? active : null;

    if (this.summaryEl) {
      const planeLabel = String(plane || 'xy').toUpperCase();
      this.summaryEl.textContent =
        `${list.length} collision(s) prevent squashing onto the ${planeLabel} plane. ` +
        '3D layout has been preserved unchanged.';
    }

    if (this.listEl) {
      this.listEl.innerHTML = '';
      for (const c of list) {
        if (!c) continue;
        const li = document.createElement('li');
        li.className = 'collision-item';
        li.setAttribute('data-collision-item', 'true');
        if (c.boxAId !== undefined && c.boxAId !== null) {
          li.setAttribute('data-box-a-id', String(c.boxAId));
        }
        if (c.boxBId !== undefined && c.boxBId !== null) {
          li.setAttribute('data-box-b-id', String(c.boxBId));
        }
        const labelA = formatLabel(c.boxALabel, c.boxAId);
        const labelB = formatLabel(c.boxBLabel, c.boxBId);
        const ox = roundMetric(c.overlapX);
        const oy = roundMetric(c.overlapY);
        const area = roundMetric(c.overlapArea);
        li.textContent = `${labelA} ↔ ${labelB} (overlap ${ox}×${oy} px, area ${area} px²)`;
        this.listEl.appendChild(li);
      }
    }

    this.el.hidden = false;
    this.dismissBtn?.focus?.();
  }

  hide({ restoreFocus = true } = {}) {
    if (!this.el || this.el.hidden) return;
    this.el.hidden = true;
    const prev = this._previousFocus;
    this._previousFocus = null;
    if (restoreFocus && prev && prev.isConnected && typeof prev.focus === 'function') {
      prev.focus({ preventScroll: true });
    }
  }

  dismiss() {
    if (this._destroyed) return;
    this.hide();
    this.callbacks?.onDismiss?.();
  }

  destroy() {
    if (this._destroyed) return;
    this._destroyed = true;
    this.dismissBtn?.removeEventListener('click', this._onDismissClick);
    this.el.removeEventListener('click', this._onBackdropClick);
    this.el.removeEventListener('keydown', this._onKeyDown);
    this._previousFocus = null;
  }
}
