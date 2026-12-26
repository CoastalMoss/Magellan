import {
  BOX_MIN_HEIGHT,
  BOX_MIN_WIDTH,
  normalizeZero,
} from '../core/model.js';

function toHexColor(color, fallback = '#ffffff') {
  if (typeof color !== 'string') return fallback;
  const trimmed = color.trim();
  if (/^#[0-9a-fA-F]{6}$/.test(trimmed)) return trimmed.toLowerCase();
  if (/^#[0-9a-fA-F]{3}$/.test(trimmed)) {
    const r = trimmed[1];
    const g = trimmed[2];
    const b = trimmed[3];
    return `#${r}${r}${g}${g}${b}${b}`.toLowerCase();
  }
  return fallback;
}

export class Inspector {
  constructor(panelEl, callbacks = {}) {
    if (!panelEl) {
      throw new Error('Inspector requires a root element.');
    }
    this.el = panelEl;
    this.callbacks = callbacks;

    this.emptyEl = this._q('inspector-empty');
    this.boxSection = this._q('inspector-box-section');
    this.connectorSection = this._q('inspector-connector-section');

    this.boxInputs = {
      text: this._q('inspector-text'),
      x: this._q('inspector-x'),
      y: this._q('inspector-y'),
      z: this._q('inspector-z'),
      w: this._q('inspector-w'),
      h: this._q('inspector-h'),
      shape: this._q('inspector-shape'),
      fontSize: this._q('inspector-font-size'),
      fillColor: this._q('inspector-fill-color'),
      fillTransparent: this._q('inspector-fill-transparent'),
      borderColor: this._q('inspector-border-color'),
      borderTransparent: this._q('inspector-border-transparent'),
      textColor: this._q('inspector-text-color'),
    };

    this.connInputs = {
      label: this._q('inspector-connector-label'),
      style: this._q('inspector-connector-style'),
      routing: this._q('inspector-connector-routing'),
      arrow: this._q('inspector-connector-arrow'),
      color: this._q('inspector-connector-color'),
    };

    this._boxId = null;
    this._boxSnapshot = null;
    this._connId = null;
    this._connSnapshot = null;
    this._dirtyBoxEl = null;
    this._dirtyConnEl = null;
    this._flushing = false;
    this._renderDuringFlush = false;

    this._bindEvents();
  }

  _q(testid) {
    return this.el.querySelector(`[data-testid="${testid}"]`);
  }

  _getFocusedInput(controlMap) {
    const active = document.activeElement;
    if (!active) return null;
    for (const el of Object.values(controlMap)) {
      if (el && active === el) return el;
    }
    return null;
  }

  _commitBoxInputElement(el) {
    if (!el) return;
    const b = this.boxInputs;
    if (el === b.text) {
      this._commitBoxText();
    } else if (el === b.x) {
      this._commitNumericBoxField(el, 'x', -Infinity, Infinity);
    } else if (el === b.y) {
      this._commitNumericBoxField(el, 'y', -Infinity, Infinity);
    } else if (el === b.z) {
      this._commitNumericBoxField(el, 'z', -Infinity, Infinity);
    } else if (el === b.w) {
      this._commitNumericBoxField(el, 'width', BOX_MIN_WIDTH, Infinity);
    } else if (el === b.h) {
      this._commitNumericBoxField(el, 'height', BOX_MIN_HEIGHT, Infinity);
    } else if (el === b.fontSize) {
      this._commitNumericBoxField(el, 'fontSize', 8, 72);
    }
  }

  _commitBoxText() {
    if (this._dirtyBoxEl === this.boxInputs.text) {
      this._dirtyBoxEl = null;
    }
    if (!this._boxId || !this._boxSnapshot || !this.boxInputs.text) return;
    const nextText = this.boxInputs.text.value;
    if (nextText !== this._boxSnapshot.text) {
      this._boxSnapshot = { ...this._boxSnapshot, text: nextText };
      this.callbacks.onUpdateBox?.(this._boxId, { text: nextText });
    }
  }

  _commitNumericBoxField(inputEl, propKey, minVal = -Infinity, maxVal = Infinity) {
    if (this._dirtyBoxEl === inputEl) {
      this._dirtyBoxEl = null;
    }
    if (!this._boxId || !this._boxSnapshot || !inputEl) return;
    const raw = String(inputEl.value ?? '').trim();
    const parsed = Number(raw);
    if (raw === '' || !Number.isFinite(parsed)) {
      inputEl.value = String(this._boxSnapshot?.[propKey] ?? '');
      return;
    }
    const clamped = normalizeZero(Math.min(maxVal, Math.max(minVal, parsed)));
    inputEl.value = String(clamped);
    if (clamped !== this._boxSnapshot[propKey]) {
      this._boxSnapshot = { ...this._boxSnapshot, [propKey]: clamped };
      this.callbacks.onUpdateBox?.(this._boxId, { [propKey]: clamped });
    }
  }

  _commitConnLabel() {
    if (this._dirtyConnEl === this.connInputs.label) {
      this._dirtyConnEl = null;
    }
    if (!this._connId || !this._connSnapshot || !this.connInputs.label) return;
    const nextLabel = this.connInputs.label.value;
    if (nextLabel !== this._connSnapshot.label) {
      this._connSnapshot = { ...this._connSnapshot, label: nextLabel };
      this.callbacks.onUpdateConnector?.(this._connId, { label: nextLabel });
    }
  }

  _bindEvents() {
    const b = this.boxInputs;
    b.text?.addEventListener('input', () => {
      this._dirtyBoxEl = b.text;
    });
    b.text?.addEventListener('change', () => this._commitBoxText());
    b.text?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        this._commitBoxText();
      }
    });

    const numBindings = [
      [b.x, 'x', -Infinity, Infinity],
      [b.y, 'y', -Infinity, Infinity],
      [b.z, 'z', -Infinity, Infinity],
      [b.w, 'width', BOX_MIN_WIDTH, Infinity],
      [b.h, 'height', BOX_MIN_HEIGHT, Infinity],
      [b.fontSize, 'fontSize', 8, 72],
    ];
    for (const [el, prop, minV, maxV] of numBindings) {
      el?.addEventListener('input', () => {
        this._dirtyBoxEl = el;
      });
      el?.addEventListener('change', () => this._commitNumericBoxField(el, prop, minV, maxV));
      el?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          this._commitNumericBoxField(el, prop, minV, maxV);
          el.blur();
        }
      });
    }

    b.shape?.addEventListener('change', (e) => {
      if (!this._boxId || !this._boxSnapshot) return;
      const shape = e.target.value;
      if (shape !== this._boxSnapshot.shape) {
        this._boxSnapshot = { ...this._boxSnapshot, shape };
        this.callbacks.onUpdateBox?.(this._boxId, { shape });
      }
    });

    b.fillColor?.addEventListener('change', (e) => {
      if (!this._boxId || !this._boxSnapshot) return;
      const fillColor = e.target.value;
      if (fillColor !== this._boxSnapshot.fillColor) {
        this._boxSnapshot = { ...this._boxSnapshot, fillColor };
        this.callbacks.onUpdateBox?.(this._boxId, { fillColor });
      }
    });

    b.fillTransparent?.addEventListener('click', () => {
      if (!this._boxId || !this._boxSnapshot) return;
      const fillColor = this._boxSnapshot.fillColor === 'transparent' ? '#ffffff' : 'transparent';
      this._boxSnapshot = { ...this._boxSnapshot, fillColor };
      this.callbacks.onUpdateBox?.(this._boxId, { fillColor });
    });

    b.borderColor?.addEventListener('change', (e) => {
      if (!this._boxId || !this._boxSnapshot) return;
      const borderColor = e.target.value;
      if (borderColor !== this._boxSnapshot.borderColor) {
        this._boxSnapshot = { ...this._boxSnapshot, borderColor };
        this.callbacks.onUpdateBox?.(this._boxId, { borderColor });
      }
    });

    b.borderTransparent?.addEventListener('click', () => {
      if (!this._boxId || !this._boxSnapshot) return;
      const borderColor = this._boxSnapshot.borderColor === 'transparent' ? '#1a1a1a' : 'transparent';
      this._boxSnapshot = { ...this._boxSnapshot, borderColor };
      this.callbacks.onUpdateBox?.(this._boxId, { borderColor });
    });

    b.textColor?.addEventListener('change', (e) => {
      if (!this._boxId || !this._boxSnapshot) return;
      const textColor = e.target.value;
      if (textColor !== this._boxSnapshot.textColor) {
        this._boxSnapshot = { ...this._boxSnapshot, textColor };
        this.callbacks.onUpdateBox?.(this._boxId, { textColor });
      }
    });

    const c = this.connInputs;
    c.label?.addEventListener('input', () => {
      this._dirtyConnEl = c.label;
    });
    c.label?.addEventListener('change', () => this._commitConnLabel());
    c.label?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        this._commitConnLabel();
        c.label.blur();
      }
    });

    for (const [el, prop] of [
      [c.style, 'style'],
      [c.routing, 'routing'],
      [c.arrow, 'arrow'],
      [c.color, 'color'],
    ]) {
      el?.addEventListener('change', (e) => {
        if (!this._connId || !this._connSnapshot) return;
        const val = e.target.value;
        if (val !== this._connSnapshot[prop]) {
          this._connSnapshot = { ...this._connSnapshot, [prop]: val };
          this.callbacks.onUpdateConnector?.(this._connId, { [prop]: val });
        }
      });
    }
  }

  _setDisabled(controlMap, disabled) {
    for (const el of Object.values(controlMap)) {
      if (el) el.disabled = disabled;
    }
  }

  _setValueSafe(el, value, force = false) {
    if (!el) return;
    if (!force && document.activeElement === el) return;
    el.value = String(value);
  }

  render(doc, uiState = {}) {
    if (!doc) return;
    if (this._flushing) {
      this._renderDuringFlush = true;
    }

    const selectedBoxIds = uiState.selectedBoxIds || [];
    const selectedConnectorId = uiState.selectedConnectorId || null;

    const singleBox =
      selectedBoxIds.length === 1 && doc.boxes[selectedBoxIds[0]]
        ? doc.boxes[selectedBoxIds[0]]
        : null;
    const selectedConn =
      selectedConnectorId && doc.connectors[selectedConnectorId]
        ? doc.connectors[selectedConnectorId]
        : null;

    const prevBoxId = this._boxId;
    const prevConnId = this._connId;
    const nextBoxId = singleBox ? singleBox.id : null;
    const nextConnId = !singleBox && selectedConn ? selectedConn.id : null;
    const boxChanged = prevBoxId !== nextBoxId;
    const connChanged = prevConnId !== nextConnId;

    if (!this._flushing && boxChanged) {
      const pendingBoxEl = this._getFocusedInput(this.boxInputs) || this._dirtyBoxEl;
      if (pendingBoxEl) {
        if (prevBoxId && doc.boxes[prevBoxId]) {
          this._flushing = true;
          this._renderDuringFlush = false;
          try {
            if (document.activeElement === pendingBoxEl) {
              pendingBoxEl.blur();
            }
            if (!this._renderDuringFlush) {
              this._commitBoxInputElement(pendingBoxEl);
            }
          } finally {
            const didReenter = this._renderDuringFlush;
            this._flushing = false;
            this._renderDuringFlush = false;
            this._dirtyBoxEl = null;
            if (didReenter) return;
          }
        } else {
          this._boxId = null;
          this._boxSnapshot = null;
          this._dirtyBoxEl = null;
          if (document.activeElement === pendingBoxEl) {
            pendingBoxEl.blur();
          }
        }
      } else {
        this._dirtyBoxEl = null;
      }
    }

    if (!this._flushing && connChanged) {
      const pendingConnEl = this._getFocusedInput(this.connInputs) || this._dirtyConnEl;
      if (pendingConnEl) {
        if (prevConnId && doc.connectors[prevConnId]) {
          this._flushing = true;
          this._renderDuringFlush = false;
          try {
            if (document.activeElement === pendingConnEl) {
              pendingConnEl.blur();
            }
            if (!this._renderDuringFlush && pendingConnEl === this.connInputs.label) {
              this._commitConnLabel();
            }
          } finally {
            const didReenter = this._renderDuringFlush;
            this._flushing = false;
            this._renderDuringFlush = false;
            this._dirtyConnEl = null;
            if (didReenter) return;
          }
        } else {
          this._connId = null;
          this._connSnapshot = null;
          this._dirtyConnEl = null;
          if (document.activeElement === pendingConnEl) {
            pendingConnEl.blur();
          }
        }
      } else {
        this._dirtyConnEl = null;
      }
    }

    if (singleBox) {
      this._boxId = singleBox.id;
      this._boxSnapshot = { ...singleBox };
      this._connId = null;
      this._connSnapshot = null;

      this._setDisabled(this.boxInputs, false);
      this._setDisabled(this.connInputs, true);

      if (this.emptyEl) {
        this.emptyEl.textContent = `Editing box (${singleBox.id})`;
      }

      const forceBox = boxChanged;
      this._setValueSafe(this.boxInputs.text, singleBox.text, forceBox);
      this._setValueSafe(this.boxInputs.x, Math.round(singleBox.x * 100) / 100, forceBox);
      this._setValueSafe(this.boxInputs.y, Math.round(singleBox.y * 100) / 100, forceBox);
      this._setValueSafe(this.boxInputs.z, Math.round(singleBox.z * 100) / 100, forceBox);
      this._setValueSafe(this.boxInputs.w, Math.round(singleBox.width * 100) / 100, forceBox);
      this._setValueSafe(this.boxInputs.h, Math.round(singleBox.height * 100) / 100, forceBox);
      this._setValueSafe(this.boxInputs.shape, singleBox.shape, forceBox);
      this._setValueSafe(this.boxInputs.fontSize, singleBox.fontSize, forceBox);
      this._setValueSafe(this.boxInputs.fillColor, toHexColor(singleBox.fillColor, '#ffffff'), forceBox);
      this._setValueSafe(this.boxInputs.borderColor, toHexColor(singleBox.borderColor, '#1a1a1a'), forceBox);
      this._setValueSafe(this.boxInputs.textColor, toHexColor(singleBox.textColor, '#1a1a1a'), forceBox);

      this.boxInputs.fillTransparent?.classList.toggle(
        'is-active',
        singleBox.fillColor === 'transparent',
      );
      this.boxInputs.borderTransparent?.classList.toggle(
        'is-active',
        singleBox.borderColor === 'transparent',
      );
      this._clearConnectorInputs();
      return;
    }

    if (selectedConn) {
      this._boxId = null;
      this._boxSnapshot = null;
      this._connId = selectedConn.id;
      this._connSnapshot = { ...selectedConn };

      this._setDisabled(this.boxInputs, true);
      this._setDisabled(this.connInputs, false);
      this._clearBoxInputs();

      if (this.emptyEl) {
        this.emptyEl.textContent = `Editing connector (${selectedConn.id})`;
      }

      const forceConn = connChanged;
      this._setValueSafe(this.connInputs.label, selectedConn.label, forceConn);
      this._setValueSafe(this.connInputs.style, selectedConn.style, forceConn);
      this._setValueSafe(this.connInputs.routing, selectedConn.routing, forceConn);
      this._setValueSafe(this.connInputs.arrow, selectedConn.arrow, forceConn);
      this._setValueSafe(this.connInputs.color, toHexColor(selectedConn.color, '#1a1a1a'), forceConn);
      return;
    }

    this._boxId = null;
    this._boxSnapshot = null;
    this._connId = null;
    this._connSnapshot = null;

    this._setDisabled(this.boxInputs, true);
    this._setDisabled(this.connInputs, true);
    this._clearBoxInputs();
    this._clearConnectorInputs();

    if (this.emptyEl) {
      if (selectedBoxIds.length > 1) {
        this.emptyEl.textContent = `${selectedBoxIds.length} boxes selected. Drag to move or press Delete.`;
      } else {
        this.emptyEl.textContent = 'Select a text box or connector to edit its properties.';
      }
    }
  }

  _clearBoxInputs() {
    if (this.boxInputs.text) this.boxInputs.text.value = '';
    for (const key of ['x', 'y', 'z', 'w', 'h', 'fontSize']) {
      if (this.boxInputs[key]) this.boxInputs[key].value = '';
    }
    this.boxInputs.fillTransparent?.classList.remove('is-active');
    this.boxInputs.borderTransparent?.classList.remove('is-active');
  }

  _clearConnectorInputs() {
    if (this.connInputs.label) this.connInputs.label.value = '';
  }
}
