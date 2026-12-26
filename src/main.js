import {
  BOX_MIN_DEPTH,
  BOX_MIN_HEIGHT,
  BOX_MIN_WIDTH,
  DEFAULT_BOX,
  DEFAULT_SNAP,
  SCHEMA_VERSION,
  VALID_MODES,
  VALID_PLANES,
  cloneValue,
  createBox,
  createConnector,
  createDocument,
  deleteBox,
  deleteConnector,
  exportDocument,
  get2DPosition,
  importDocument,
  set2DPosition,
  updateBox,
  updateConnector,
  updateSnapSettings,
} from './core/model.js';
import { createHistory } from './core/history.js';
import { convert2DTo3D } from './core/transforms.js';
import { attemptSquash3DTo2D } from './core/collision.js';
import {
  Canvas2D,
  CollisionModal,
  Inspector,
  Scene3D,
  Toolbar,
  getSampleMap,
} from './ui/CollisionModal.js';

const STORAGE_KEY = 'mappa3d_doc';

function isPlainObject(val) {
  return val !== null && typeof val === 'object' && !Array.isArray(val);
}

/**
 * Parses and validates an imported or restored MindMapDocument (v1 auto-migrated to v2).
 * Structurally valid documents with sub-minimum finite box dimensions are
 * clamped to BOX_MIN_*; malformed JSON or invalid schemas throw an Error.
 */
export function safeImportDocument(input) {
  let parsed = input;
  if (typeof input === 'string') {
    parsed = JSON.parse(input);
  }
  if (!isPlainObject(parsed)) {
    throw new Error('Document must be a JSON object.');
  }
  if (parsed.version !== 1 && parsed.version !== SCHEMA_VERSION) {
    throw new Error(`Unsupported document version "${parsed.version}".`);
  }
  if (!VALID_MODES.includes(parsed.mode)) {
    throw new Error(`Invalid mode "${parsed.mode}".`);
  }
  if (!VALID_PLANES.includes(parsed.activePlane)) {
    throw new Error(`Invalid activePlane "${parsed.activePlane}".`);
  }
  if (typeof parsed.planeOffset !== 'number' || !Number.isFinite(parsed.planeOffset)) {
    throw new Error('planeOffset must be a finite number.');
  }
  if (!isPlainObject(parsed.boxes) || !isPlainObject(parsed.connectors)) {
    throw new Error('Document must include boxes and connectors maps.');
  }

  const sanitized = cloneValue(parsed);
  for (const box of Object.values(sanitized.boxes)) {
    if (!isPlainObject(box)) {
      throw new Error('Every box entry must be an object.');
    }
    if (typeof box.width === 'number' && Number.isFinite(box.width)) {
      box.width = Math.max(BOX_MIN_WIDTH, box.width);
    }
    if (typeof box.height === 'number' && Number.isFinite(box.height)) {
      box.height = Math.max(BOX_MIN_HEIGHT, box.height);
    }
    if (typeof box.depth === 'number' && Number.isFinite(box.depth)) {
      box.depth = Math.max(BOX_MIN_DEPTH, box.depth);
    }
  }

  return importDocument(sanitized);
}

function loadInitialDocument() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return createDocument({ mode: '2d' });
    }
    return safeImportDocument(raw);
  } catch {
    return createDocument({ mode: '2d' });
  }
}

function persistDocument(doc) {
  try {
    window.localStorage.setItem(STORAGE_KEY, exportDocument(doc));
  } catch {
    // Ignore quota or private-browsing storage errors
  }
}

export function createApp() {
  const toolbarEl = document.getElementById('toolbar');
  const inspectorEl = document.getElementById('inspector');
  const canvas2dEl = document.querySelector('[data-testid="canvas-2d"]');
  const canvas3dEl = document.querySelector('[data-testid="canvas-3d"]');
  const errorBannerEl = document.querySelector('[data-testid="error-banner"]');
  const errorMessageEl = document.querySelector('[data-testid="error-banner-message"]');
  const errorDismissEl = document.querySelector('[data-testid="error-banner-dismiss"]');
  const collisionModalEl = document.querySelector('[data-testid="collision-modal"]');
  const collisionSummaryEl = document.querySelector('[data-testid="collision-summary"]');
  const collisionListEl = document.querySelector('[data-testid="collision-list"]');
  const collisionDismissEl = document.querySelector('[data-testid="collision-dismiss"]');

  let doc = loadInitialDocument();
  const history = createHistory(doc, { maxDepth: 100 });

  const uiState = {
    selectedBoxIds: [],
    selectedConnectorId: null,
    activeTool: 'select',
    connectSourceId: null,
    collidingBoxIds: [],
    editingBoxId: null,
  };

  let scene3dAdapter = null;
  let scene3dFactory = (containerEl, callbacks) => new Scene3D(containerEl, callbacks);
  let collisionModalController = collisionModalEl
    ? new CollisionModal(collisionModalEl, {
        onDismiss: () => hideCollisionModal(),
      })
    : null;

  function showError(msg) {
    if (!errorBannerEl || !errorMessageEl) return;
    errorMessageEl.textContent = String(msg || 'An unexpected error occurred.');
    errorBannerEl.hidden = false;
  }

  function hideError() {
    if (!errorBannerEl) return;
    errorBannerEl.hidden = true;
    if (errorMessageEl) errorMessageEl.textContent = '';
  }

  function showCollisionModal(plane, collisions) {
    if (collisionModalController && typeof collisionModalController.show === 'function') {
      collisionModalController.show(plane, collisions);
      return;
    }
    if (!collisionModalEl || !collisionSummaryEl || !collisionListEl) return;
    collisionSummaryEl.textContent =
      `${collisions.length} collision(s) prevent squashing onto the ${plane.toUpperCase()} plane. ` +
      '3D layout has been preserved unchanged.';
    collisionListEl.innerHTML = '';
    for (const c of collisions) {
      const li = document.createElement('li');
      const labelA = c.boxALabel || c.boxAId;
      const labelB = c.boxBLabel || c.boxBId;
      li.textContent = `${labelA} ↔ ${labelB} (overlap ${Math.round(c.overlapX)}×${Math.round(c.overlapY)} px)`;
      collisionListEl.appendChild(li);
    }
    collisionModalEl.hidden = false;
  }

  function isCollisionModalOpen() {
    if (collisionModalController && typeof collisionModalController.isOpen === 'function') {
      return Boolean(collisionModalController.isOpen());
    }
    return Boolean(collisionModalEl && !collisionModalEl.hidden);
  }

  function hideCollisionModal({ render = true } = {}) {
    if (collisionModalController && typeof collisionModalController.hide === 'function') {
      if (typeof collisionModalController.isOpen !== 'function' || collisionModalController.isOpen()) {
        collisionModalController.hide();
      }
    } else if (collisionModalEl) {
      collisionModalEl.hidden = true;
    }
    uiState.collidingBoxIds = [];
    if (render) {
      renderAll();
    }
  }

  function reconcileSelection() {
    uiState.selectedBoxIds = uiState.selectedBoxIds.filter((id) =>
      Object.prototype.hasOwnProperty.call(doc.boxes, id),
    );
    if (
      uiState.selectedConnectorId &&
      !Object.prototype.hasOwnProperty.call(doc.connectors, uiState.selectedConnectorId)
    ) {
      uiState.selectedConnectorId = null;
    }
    if (
      uiState.activeTool !== 'connect' ||
      (uiState.connectSourceId &&
        !Object.prototype.hasOwnProperty.call(doc.boxes, uiState.connectSourceId))
    ) {
      uiState.connectSourceId = null;
    }
  }

  function ensure3DAdapter() {
    if (!scene3dAdapter && scene3dFactory && canvas3dEl) {
      canvas3dEl.querySelector('[data-testid="canvas-3d-placeholder"]')?.remove();
      scene3dAdapter = scene3dFactory(canvas3dEl, viewportCallbacks);
    }
    return scene3dAdapter;
  }

  function syncViewportVisibility() {
    const is3d = doc.mode === '3d';
    if (canvas2dEl) canvas2dEl.hidden = is3d;
    if (canvas3dEl) canvas3dEl.hidden = !is3d;
  }

  function renderAll() {
    syncViewportVisibility();
    toolbar.update({
      mode: doc.mode,
      activePlane: doc.activePlane,
      activeTool: uiState.activeTool,
      canUndo: history.canUndo(),
      canRedo: history.canRedo(),
      hasSelection: uiState.selectedBoxIds.length > 0 || Boolean(uiState.selectedConnectorId),
      snap: doc.snap || DEFAULT_SNAP,
    });
    inspector.render(doc, uiState);

    const emptyUiState = {
      selectedBoxIds: [],
      selectedConnectorId: null,
      activeTool: 'select',
      connectSourceId: null,
      collidingBoxIds: [],
      editingBoxId: null,
    };

    if (doc.mode === '2d') {
      if (scene3dAdapter) {
        scene3dAdapter.setHitLayerActive?.(false);
        scene3dAdapter.render({ ...doc, boxes: {}, connectors: {} }, emptyUiState);
      }
      canvas2d.render(doc, uiState);
    } else {
      const active = document.activeElement;
      if (
        canvas2dEl &&
        active &&
        canvas2dEl.contains(active) &&
        ['INPUT', 'TEXTAREA'].includes(active.tagName)
      ) {
        active.blur();
      }
      canvas2d.render({ ...doc, boxes: {}, connectors: {} }, emptyUiState);
      const adapter = ensure3DAdapter();
      adapter?.setHitLayerActive?.(true);
      adapter?.render(doc, uiState);
    }
  }

  function commitDocument(nextDoc, { pushHistory = true, persist = true } = {}) {
    doc = nextDoc;
    reconcileSelection();
    if (pushHistory) {
      history.push(doc);
    }
    if (persist) {
      persistDocument(doc);
    }
    renderAll();
  }

  function handleSelect({ boxIds = [], connectorId = null, connectSourceId } = {}) {
    uiState.selectedBoxIds = [...boxIds];
    uiState.selectedConnectorId = connectorId;
    if (connectSourceId !== undefined) {
      uiState.connectSourceId = connectSourceId;
    }
    renderAll();
  }

  function handleCreateBox({ u = 0, v = 0, x, y, z } = {}) {
    hideError();
    hideCollisionModal({ render: false });
    let boxInput = { ...DEFAULT_BOX };
    if (typeof x === 'number' && typeof y === 'number') {
      boxInput.x = x;
      boxInput.y = y;
      boxInput.z = typeof z === 'number' ? z : doc.planeOffset;
    } else {
      boxInput = set2DPosition(boxInput, u, v, doc.activePlane, doc.planeOffset);
    }
    const prevIds = new Set(Object.keys(doc.boxes));
    const nextDoc = createBox(doc, boxInput);
    const createdId = Object.keys(nextDoc.boxes).find((id) => !prevIds.has(id)) || null;
    uiState.selectedBoxIds = createdId ? [createdId] : [];
    uiState.selectedConnectorId = null;
    uiState.connectSourceId = null;
    uiState.activeTool = 'select';
    commitDocument(nextDoc, { pushHistory: true, persist: true });
  }

  function handleMoveBox(movesOrId, posOrOpts, maybeOpts) {
    let updates;
    let opts;
    if (Array.isArray(movesOrId)) {
      updates = movesOrId;
      opts = posOrOpts || {};
    } else {
      updates = [{ id: movesOrId, ...posOrOpts }];
      opts = maybeOpts || {};
    }
    const commit = opts.commit !== false;
    if (commit) {
      hideCollisionModal({ render: false });
    }
    let nextDoc = doc;
    for (const item of updates) {
      if (nextDoc.boxes[item.id]) {
        nextDoc = updateBox(nextDoc, item.id, {
          x: item.x,
          y: item.y,
          z: item.z,
        });
      }
    }
    commitDocument(nextDoc, { pushHistory: commit, persist: commit });
  }

  function handleResizeBox(boxId, patch, { commit = true } = {}) {
    if (!doc.boxes[boxId]) return;
    if (commit) {
      hideCollisionModal({ render: false });
    }
    const clampedPatch = { ...patch };
    if (typeof clampedPatch.width === 'number') {
      clampedPatch.width = Math.max(BOX_MIN_WIDTH, clampedPatch.width);
    }
    if (typeof clampedPatch.height === 'number') {
      clampedPatch.height = Math.max(BOX_MIN_HEIGHT, clampedPatch.height);
    }
    if (typeof clampedPatch.depth === 'number') {
      clampedPatch.depth = Math.max(BOX_MIN_DEPTH, clampedPatch.depth);
    }
    const nextDoc = updateBox(doc, boxId, clampedPatch);
    commitDocument(nextDoc, { pushHistory: commit, persist: commit });
  }

  function handleEditText(boxId, newText, { editing = false } = {}) {
    if (editing) {
      if (!boxId || !doc.boxes[boxId]) return;
      uiState.editingBoxId = boxId;
      renderAll();
      return;
    }
    uiState.editingBoxId = null;
    if (!boxId || !doc.boxes[boxId]) {
      renderAll();
      return;
    }
    if (typeof newText === 'string' && newText !== doc.boxes[boxId].text) {
      const nextDoc = updateBox(doc, boxId, { text: newText });
      commitDocument(nextDoc, { pushHistory: true, persist: true });
    } else {
      renderAll();
    }
  }

  function handleCreateConnector(sourceId, targetId) {
    if (!doc.boxes[sourceId] || !doc.boxes[targetId]) {
      uiState.connectSourceId = null;
      renderAll();
      return;
    }
    const prevIds = new Set(Object.keys(doc.connectors));
    const nextDoc = createConnector(doc, { sourceId, targetId });
    const createdId = Object.keys(nextDoc.connectors).find((id) => !prevIds.has(id)) || null;
    uiState.connectSourceId = null;
    uiState.selectedBoxIds = [];
    uiState.selectedConnectorId = createdId;
    uiState.activeTool = 'select';
    commitDocument(nextDoc, { pushHistory: true, persist: true });
  }

  function handleDelete(payload = null) {
    const targetConnectorId =
      payload && Object.prototype.hasOwnProperty.call(payload, 'connectorId')
        ? payload.connectorId
        : uiState.selectedConnectorId;
    const targetBoxIds =
      payload && Array.isArray(payload.boxIds)
        ? payload.boxIds
        : uiState.selectedBoxIds;

    uiState.editingBoxId = null;
    hideCollisionModal({ render: false });

    if (targetConnectorId && doc.connectors[targetConnectorId]) {
      const nextDoc = deleteConnector(doc, targetConnectorId);
      uiState.selectedConnectorId = null;
      commitDocument(nextDoc, { pushHistory: true, persist: true });
      return;
    }
    if (targetBoxIds.length > 0) {
      let nextDoc = doc;
      for (const boxId of targetBoxIds) {
        if (nextDoc.boxes[boxId]) {
          nextDoc = deleteBox(nextDoc, boxId);
        }
      }
      if (nextDoc !== doc) {
        uiState.selectedBoxIds = [];
        uiState.selectedConnectorId = null;
        commitDocument(nextDoc, { pushHistory: true, persist: true });
      }
    }
  }

  function cancelActiveTextEdits() {
    canvas2d.cancelTextEdit?.();
    scene3dAdapter?.cancelTextEdit?.();
  }

  function handleUndo() {
    const prevDoc = history.undo();
    if (!prevDoc) return;
    cancelActiveTextEdits();
    uiState.connectSourceId = null;
    uiState.editingBoxId = null;
    hideCollisionModal({ render: false });
    const restored = { ...prevDoc, snap: cloneValue(doc.snap || DEFAULT_SNAP) };
    commitDocument(restored, { pushHistory: false, persist: true });
  }

  function handleRedo() {
    const nextDoc = history.redo();
    if (!nextDoc) return;
    cancelActiveTextEdits();
    uiState.connectSourceId = null;
    uiState.editingBoxId = null;
    hideCollisionModal({ render: false });
    const restored = { ...nextDoc, snap: cloneValue(doc.snap || DEFAULT_SNAP) };
    commitDocument(restored, { pushHistory: false, persist: true });
  }

  function handleSnapChange(patch) {
    if (!isPlainObject(patch)) return;
    const nextDoc = updateSnapSettings(doc, patch);
    commitDocument(nextDoc, { pushHistory: false, persist: true });
  }

  function handleFit() {
    if (doc.mode === '2d') {
      canvas2d.fitToContent();
    } else {
      ensure3DAdapter()?.fitToContent();
    }
  }

  function handleModeChange(targetMode) {
    hideError();
    if (targetMode === doc.mode) return;
    if (doc.mode === '2d' && canvas2d.textOverlay?.isOpen()) {
      canvas2d.textOverlay.commit();
    } else if (doc.mode === '3d' && scene3dAdapter?.textOverlay?.isOpen()) {
      scene3dAdapter.textOverlay.commit();
    }
    uiState.connectSourceId = null;
    uiState.editingBoxId = null;
    uiState.activeTool = 'select';

    if (targetMode === '3d') {
      hideCollisionModal({ render: false });
      const nextDoc = convert2DTo3D(doc, {
        plane: doc.activePlane || 'xy',
        planeOffset: doc.planeOffset ?? 0,
      });
      commitDocument(nextDoc, { pushHistory: true, persist: true });
      ensure3DAdapter()?.fitToContent();
      return;
    }

    if (targetMode === '2d') {
      const plane = doc.activePlane || 'xy';
      const result = attemptSquash3DTo2D(doc, {
        plane,
        planeOffset: doc.planeOffset ?? 0,
      });
      if (!result.ok) {
        const collidingIds = new Set();
        for (const c of result.collisions) {
          collidingIds.add(c.boxAId);
          collidingIds.add(c.boxBId);
        }
        uiState.collidingBoxIds = [...collidingIds];
        renderAll();
        showCollisionModal(result.plane, result.collisions);
        return;
      }

      hideCollisionModal({ render: false });
      commitDocument(result.document, { pushHistory: true, persist: true });
      canvas2d.fitToContent();
    }
  }

  function handlePlaneChange(nextPlane) {
    if (!VALID_PLANES.includes(nextPlane) || nextPlane === doc.activePlane) return;
    uiState.editingBoxId = null;
    hideCollisionModal({ render: false });
    const prevPlane = doc.activePlane || 'xy';
    const offset = doc.planeOffset ?? 0;
    let nextBoxes = doc.boxes;
    if (doc.mode === '2d') {
      nextBoxes = {};
      for (const [id, box] of Object.entries(doc.boxes)) {
        const { u, v } = get2DPosition(box, prevPlane);
        nextBoxes[id] = set2DPosition(box, u, v, nextPlane, offset);
      }
    }
    const nextDoc = createDocument({
      mode: doc.mode,
      activePlane: nextPlane,
      planeOffset: doc.planeOffset,
      snap: doc.snap || DEFAULT_SNAP,
      boxes: nextBoxes,
      connectors: doc.connectors,
    });
    commitDocument(nextDoc, { pushHistory: true, persist: true });
    if (doc.mode === '2d') {
      canvas2d.fitToContent();
    }
  }

  function handleUpdateBox(boxId, patch) {
    if (!doc.boxes[boxId]) return;
    hideCollisionModal({ render: false });
    const sanitizedPatch = { ...patch };
    if (typeof sanitizedPatch.width === 'number') {
      sanitizedPatch.width = Math.max(BOX_MIN_WIDTH, sanitizedPatch.width);
    }
    if (typeof sanitizedPatch.height === 'number') {
      sanitizedPatch.height = Math.max(BOX_MIN_HEIGHT, sanitizedPatch.height);
    }
    if (typeof sanitizedPatch.depth === 'number') {
      sanitizedPatch.depth = Math.max(BOX_MIN_DEPTH, sanitizedPatch.depth);
    }
    const nextDoc = updateBox(doc, boxId, sanitizedPatch);
    commitDocument(nextDoc, { pushHistory: true, persist: true });
  }

  function handleUpdateConnector(connId, patch) {
    if (!doc.connectors[connId]) return;
    const nextDoc = updateConnector(doc, connId, patch);
    commitDocument(nextDoc, { pushHistory: true, persist: true });
  }

  function handleLoadSample(sampleId) {
    hideError();
    try {
      const sampleDoc = getSampleMap(sampleId);
      cancelActiveTextEdits();
      uiState.selectedBoxIds = [];
      uiState.selectedConnectorId = null;
      uiState.connectSourceId = null;
      uiState.editingBoxId = null;
      uiState.activeTool = 'select';
      hideCollisionModal({ render: false });

      history.clear(sampleDoc);
      commitDocument(sampleDoc, { pushHistory: false, persist: true });
      handleFit();
    } catch (err) {
      showError(`Failed to load sample map: ${err.message}`);
    }
  }

  function handleExportJson() {
    hideError();
    const json = exportDocument(doc);
    const blob = new Blob([json], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'mappa3d-map.json';
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => {
      URL.revokeObjectURL(url);
    }, 1500);
  }

  function handleImportJsonText(rawText) {
    try {
      const imported = safeImportDocument(rawText);
      hideError();
      cancelActiveTextEdits();
      uiState.selectedBoxIds = [];
      uiState.selectedConnectorId = null;
      uiState.connectSourceId = null;
      uiState.editingBoxId = null;
      uiState.activeTool = 'select';
      hideCollisionModal({ render: false });

      history.clear(imported);
      commitDocument(imported, { pushHistory: false, persist: true });
      handleFit();
    } catch (err) {
      showError(`Invalid JSON map file: ${err.message}`);
    }
  }

  const viewportCallbacks = {
    onSelect: handleSelect,
    onMoveBox: handleMoveBox,
    onResizeBox: handleResizeBox,
    onEditText: handleEditText,
    onCreateBox: handleCreateBox,
    onCreateConnector: handleCreateConnector,
    onDelete: handleDelete,
    onModeReady: () => {},
  };

  const toolbar = new Toolbar(toolbarEl, {
    onModeChange: handleModeChange,
    onPlaneChange: handlePlaneChange,
    onToolChange: (tool) => {
      uiState.activeTool = tool;
      if (tool !== 'connect') {
        uiState.connectSourceId = null;
      }
      renderAll();
    },
    onDelete: handleDelete,
    onUndo: handleUndo,
    onRedo: handleRedo,
    onFit: handleFit,
    onSnapChange: handleSnapChange,
    onLoadSample: handleLoadSample,
    onExportJson: handleExportJson,
    onImportJsonFile: (text) => handleImportJsonText(text),
    onImportJsonError: (err) => showError(`Could not read JSON file: ${err.message}`),
  });

  const inspector = new Inspector(inspectorEl, {
    onUpdateBox: handleUpdateBox,
    onUpdateConnector: handleUpdateConnector,
  });

  const canvas2d = new Canvas2D(canvas2dEl, viewportCallbacks);

  errorDismissEl?.addEventListener('click', hideError);
  if (!collisionModalController) {
    collisionDismissEl?.addEventListener('click', () => hideCollisionModal());
  }

  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (isCollisionModalOpen()) {
        e.preventDefault();
        hideCollisionModal();
        return;
      }
      if (uiState.connectSourceId || uiState.activeTool !== 'select') {
        uiState.connectSourceId = null;
        uiState.activeTool = 'select';
        renderAll();
      }
      return;
    }

    if (isCollisionModalOpen()) return;

    const active = document.activeElement;
    const isFormEl =
      active && ['INPUT', 'TEXTAREA', 'SELECT'].includes(active.tagName);

    if (isFormEl) return;

    const isMod = e.ctrlKey || e.metaKey;
    if ((e.key === 'Delete' || e.key === 'Backspace') && !isMod) {
      if (uiState.selectedBoxIds.length > 0 || uiState.selectedConnectorId) {
        e.preventDefault();
        handleDelete();
      }
      return;
    }

    if (isMod && e.key.toLowerCase() === 'z' && !e.shiftKey) {
      e.preventDefault();
      handleUndo();
      return;
    }

    if (isMod && (e.key.toLowerCase() === 'y' || (e.key.toLowerCase() === 'z' && e.shiftKey))) {
      e.preventDefault();
      handleRedo();
    }
  });

  renderAll();
  handleFit();

  return {
    getDoc: () => doc,
    getUiState: () => ({ ...uiState }),
    setDoc: (nextDoc, opts = {}) => {
      const validated = safeImportDocument(nextDoc);
      cancelActiveTextEdits();
      uiState.editingBoxId = null;
      uiState.connectSourceId = null;
      hideCollisionModal({ render: false });
      if (opts.clearHistory) history.clear(validated);
      commitDocument(validated, {
        pushHistory: Boolean(opts.pushHistory),
        persist: opts.persist !== false,
      });
    },
    register3DAdapter: (factory) => {
      if (scene3dAdapter) {
        scene3dAdapter.destroy?.();
        scene3dAdapter = null;
      }
      scene3dFactory = factory;
      if (doc.mode === '3d') {
        renderAll();
        ensure3DAdapter()?.fitToContent();
      }
    },
    registerCollisionModal: (modalCtrl) => {
      if (collisionModalController && collisionModalController !== modalCtrl) {
        collisionModalController.destroy?.();
      }
      collisionModalController = modalCtrl;
    },
  };
}

if (typeof document !== 'undefined') {
  const bootstrap = () => {
    const app = createApp();
    window.__mappa3dApp = app;
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootstrap, { once: true });
  } else {
    bootstrap();
  }
}
