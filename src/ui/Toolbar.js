import { listSampleMaps } from '../samples/sampleMaps.js';

export class Toolbar {
  constructor(toolbarEl, callbacks = {}) {
    if (!toolbarEl) {
      throw new Error('Toolbar requires a root element.');
    }
    this.el = toolbarEl;
    this.callbacks = callbacks;

    this.btnMode2d = this._q('btn-mode-2d');
    this.btnMode3d = this._q('btn-mode-3d');
    this.modeIndicator = this._q('mode-indicator');
    this.selectPlane = this._q('select-projection-plane');

    this.toolSelect = this._q('tool-select');
    this.toolAddBox = this._q('tool-add-box');
    this.toolConnect = this._q('tool-connect');
    this.btnDelete = this._q('btn-delete');
    this.btnUndo = this._q('btn-undo');
    this.btnRedo = this._q('btn-redo');
    this.btnFit = this._q('btn-fit');

    this.toggleSnapGrid = this._q('toggle-snap-grid');
    this.toggleSmartGuides = this._q('toggle-smart-guides');
    this.selectGridSize = this._q('select-grid-size');
    this._snap = { grid: true, guides: true, gridSize: 20 };

    this.selectSample = this._q('select-sample-map');
    this.btnLoadSample = this._q('btn-load-sample');
    this.btnExportJson = this._q('btn-export-json');
    this.inputImportJson = this._q('input-import-json');

    this._populateSampleOptions();
    this._bindEvents();
  }

  _q(testid) {
    return this.el.querySelector(`[data-testid="${testid}"]`);
  }

  _populateSampleOptions() {
    if (!this.selectSample) return;
    this.selectSample.innerHTML = '';
    for (const meta of listSampleMaps()) {
      const opt = document.createElement('option');
      opt.value = meta.id;
      opt.textContent = meta.label;
      this.selectSample.appendChild(opt);
    }
  }

  _bindButtonClick(btn, handler) {
    if (!btn) return;
    btn.addEventListener('click', (e) => {
      handler(e);
      if (e.detail > 0) {
        btn.blur();
      }
    });
  }

  _bindEvents() {
    this._bindButtonClick(this.btnMode2d, () => this.callbacks.onModeChange?.('2d'));
    this._bindButtonClick(this.btnMode3d, () => this.callbacks.onModeChange?.('3d'));
    this.selectPlane?.addEventListener('change', (e) => {
      this.callbacks.onPlaneChange?.(e.target.value);
    });

    this._bindButtonClick(this.toolSelect, () => this.callbacks.onToolChange?.('select'));
    this._bindButtonClick(this.toolAddBox, () => this.callbacks.onToolChange?.('add-box'));
    this._bindButtonClick(this.toolConnect, () => this.callbacks.onToolChange?.('connect'));

    this._bindButtonClick(this.btnDelete, () => this.callbacks.onDelete?.());
    this._bindButtonClick(this.btnUndo, () => this.callbacks.onUndo?.());
    this._bindButtonClick(this.btnRedo, () => this.callbacks.onRedo?.());
    this._bindButtonClick(this.btnFit, () => this.callbacks.onFit?.());

    this._bindButtonClick(this.toggleSnapGrid, () => {
      this.callbacks.onSnapChange?.({ grid: !this._snap.grid });
    });
    this._bindButtonClick(this.toggleSmartGuides, () => {
      this.callbacks.onSnapChange?.({ guides: !this._snap.guides });
    });
    this.selectGridSize?.addEventListener('change', (e) => {
      const val = Number(e.target.value);
      if (Number.isFinite(val) && val > 0) {
        this.callbacks.onSnapChange?.({ gridSize: val });
      }
    });

    this._bindButtonClick(this.btnLoadSample, () => {
      if (this.selectSample?.value) {
        this.callbacks.onLoadSample?.(this.selectSample.value);
      }
    });

    this._bindButtonClick(this.btnExportJson, () => this.callbacks.onExportJson?.());

    this.inputImportJson?.addEventListener('change', async (e) => {
      const input = e.target;
      const file = input.files?.[0];
      if (!file) {
        input.value = '';
        return;
      }
      try {
        const text = await file.text();
        input.value = '';
        this.callbacks.onImportJsonFile?.(text, file.name);
      } catch (err) {
        input.value = '';
        this.callbacks.onImportJsonError?.(err);
      }
    });
  }

  update({
    mode = '2d',
    activePlane = 'xy',
    activeTool = 'select',
    canUndo = false,
    canRedo = false,
    hasSelection = false,
    snap = { grid: true, guides: true, gridSize: 20 },
  } = {}) {
    if (this.modeIndicator) {
      this.modeIndicator.textContent = mode === '3d' ? '3D' : '2D';
    }
    this.btnMode2d?.classList.toggle('is-active', mode === '2d');
    this.btnMode3d?.classList.toggle('is-active', mode === '3d');

    if (this.selectPlane && this.selectPlane.value !== activePlane) {
      this.selectPlane.value = activePlane;
    }

    this.toolSelect?.classList.toggle('is-active', activeTool === 'select');
    this.toolAddBox?.classList.toggle('is-active', activeTool === 'add-box');
    this.toolConnect?.classList.toggle('is-active', activeTool === 'connect');

    if (this.btnUndo) this.btnUndo.disabled = !canUndo;
    if (this.btnRedo) this.btnRedo.disabled = !canRedo;
    if (this.btnDelete) this.btnDelete.disabled = !hasSelection;

    const nextSnap = {
      grid: snap?.grid !== false,
      guides: snap?.guides !== false,
      gridSize: Number.isFinite(snap?.gridSize) && snap.gridSize > 0 ? snap.gridSize : 20,
    };
    this._snap = nextSnap;

    if (this.toggleSnapGrid) {
      this.toggleSnapGrid.classList.toggle('is-active', nextSnap.grid);
      this.toggleSnapGrid.setAttribute('aria-pressed', String(nextSnap.grid));
    }
    if (this.toggleSmartGuides) {
      this.toggleSmartGuides.classList.toggle('is-active', nextSnap.guides);
      this.toggleSmartGuides.setAttribute('aria-pressed', String(nextSnap.guides));
    }
    if (this.selectGridSize) {
      const strVal = String(nextSnap.gridSize);
      const hasOption = [...this.selectGridSize.options].some((o) => o.value === strVal);
      if (!hasOption) {
        const opt = document.createElement('option');
        opt.value = strVal;
        opt.textContent = `${nextSnap.gridSize} px`;
        this.selectGridSize.appendChild(opt);
      }
      if (this.selectGridSize.value !== strVal) {
        this.selectGridSize.value = strVal;
      }
    }
  }
}
