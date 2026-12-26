export const SCHEMA_VERSION = 2;

export const VALID_MODES = Object.freeze(['2d', '3d']);
export const VALID_PLANES = Object.freeze(['xy', 'xz', 'yz']);
export const VALID_GRID_SIZES = Object.freeze([10, 20, 40]);
export const DEFAULT_SNAP = Object.freeze({
  grid: true,
  guides: true,
  gridSize: 20,
});
export const VALID_SHAPES = Object.freeze([
  'rounded',
  'rect',
  'circle',
  'diamond',
  'hexagon',
  'pentagon',
  'cylinder',
  'sticky',
  'text',
]);
export const VALID_CONNECTOR_STYLES = Object.freeze(['solid', 'dashed', 'dotted']);
export const VALID_CONNECTOR_ROUTINGS = Object.freeze(['orthogonal', 'straight']);
export const VALID_CONNECTOR_ARROWS = Object.freeze(['end', 'both', 'none']);

export const BOX_MIN_WIDTH = 40;
export const BOX_MIN_HEIGHT = 32;
export const BOX_MIN_DEPTH = 4;

export const DEFAULT_BOX = Object.freeze({
  text: 'New Box',
  x: 0,
  y: 0,
  z: 0,
  width: 160,
  height: 72,
  depth: 16,
  shape: 'rounded',
  fillColor: '#ffffff',
  borderColor: '#1a1a1a',
  textColor: '#1a1a1a',
  fontSize: 14,
});

export const DEFAULT_CONNECTOR = Object.freeze({
  label: '',
  style: 'solid',
  routing: 'orthogonal',
  arrow: 'end',
  color: '#1a1a1a',
});

function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

export function normalizeZero(n) {
  return n === 0 ? 0 : n;
}

export function cloneValue(val) {
  if (typeof val === 'number') {
    return normalizeZero(val);
  }
  if (val === null || typeof val !== 'object') {
    return val;
  }
  if (Array.isArray(val)) {
    return val.map((item) => cloneValue(item));
  }
  const copy = {};
  for (const [key, value] of Object.entries(val)) {
    copy[key] = cloneValue(value);
  }
  return copy;
}

export function cloneDocument(doc) {
  return cloneValue(doc);
}

export function generateId(prefix = 'id', existingMap = {}) {
  const safePrefix = typeof prefix === 'string' && prefix.trim().length > 0 ? prefix.trim() : 'id';
  let index = 1;
  while (Object.prototype.hasOwnProperty.call(existingMap, `${safePrefix}_${index}`)) {
    index += 1;
  }
  return `${safePrefix}_${index}`;
}

export function validateBox(box) {
  if (!isPlainObject(box)) {
    throw new Error('Box must be a plain object.');
  }
  if (typeof box.id !== 'string' || box.id.trim().length === 0) {
    throw new Error('Box id must be a non-empty string.');
  }
  if (typeof box.text !== 'string') {
    throw new Error(`Box "${box.id}" text must be a string.`);
  }
  for (const axis of ['x', 'y', 'z']) {
    if (typeof box[axis] !== 'number' || !Number.isFinite(box[axis])) {
      throw new Error(`Box "${box.id}" coordinate ${axis} must be a finite number.`);
    }
  }
  if (typeof box.width !== 'number' || !Number.isFinite(box.width) || box.width < BOX_MIN_WIDTH) {
    throw new Error(`Box "${box.id}" width must be >= ${BOX_MIN_WIDTH}.`);
  }
  if (typeof box.height !== 'number' || !Number.isFinite(box.height) || box.height < BOX_MIN_HEIGHT) {
    throw new Error(`Box "${box.id}" height must be >= ${BOX_MIN_HEIGHT}.`);
  }
  if (typeof box.depth !== 'number' || !Number.isFinite(box.depth) || box.depth < BOX_MIN_DEPTH) {
    throw new Error(`Box "${box.id}" depth must be >= ${BOX_MIN_DEPTH}.`);
  }
  if (!VALID_SHAPES.includes(box.shape)) {
    throw new Error(`Box "${box.id}" has invalid shape "${box.shape}".`);
  }
  for (const colorField of ['fillColor', 'borderColor', 'textColor']) {
    if (typeof box[colorField] !== 'string' || box[colorField].trim().length === 0) {
      throw new Error(`Box "${box.id}" ${colorField} must be a non-empty string.`);
    }
  }
  if (typeof box.fontSize !== 'number' || !Number.isFinite(box.fontSize) || box.fontSize <= 0) {
    throw new Error(`Box "${box.id}" fontSize must be a positive finite number.`);
  }
  return true;
}

export function validateConnector(connector, boxes = null) {
  if (!isPlainObject(connector)) {
    throw new Error('Connector must be a plain object.');
  }
  if (typeof connector.id !== 'string' || connector.id.trim().length === 0) {
    throw new Error('Connector id must be a non-empty string.');
  }
  if (typeof connector.sourceId !== 'string' || connector.sourceId.trim().length === 0) {
    throw new Error(`Connector "${connector.id}" sourceId must be a non-empty string.`);
  }
  if (typeof connector.targetId !== 'string' || connector.targetId.trim().length === 0) {
    throw new Error(`Connector "${connector.id}" targetId must be a non-empty string.`);
  }
  if (boxes !== null) {
    if (!Object.prototype.hasOwnProperty.call(boxes, connector.sourceId)) {
      throw new Error(`Connector "${connector.id}" references missing sourceId "${connector.sourceId}".`);
    }
    if (!Object.prototype.hasOwnProperty.call(boxes, connector.targetId)) {
      throw new Error(`Connector "${connector.id}" references missing targetId "${connector.targetId}".`);
    }
  }
  if (typeof connector.label !== 'string') {
    throw new Error(`Connector "${connector.id}" label must be a string.`);
  }
  if (!VALID_CONNECTOR_STYLES.includes(connector.style)) {
    throw new Error(`Connector "${connector.id}" has invalid style "${connector.style}".`);
  }
  if (!VALID_CONNECTOR_ROUTINGS.includes(connector.routing)) {
    throw new Error(`Connector "${connector.id}" has invalid routing "${connector.routing}".`);
  }
  if (!VALID_CONNECTOR_ARROWS.includes(connector.arrow)) {
    throw new Error(`Connector "${connector.id}" has invalid arrow "${connector.arrow}".`);
  }
  if (typeof connector.color !== 'string' || connector.color.trim().length === 0) {
    throw new Error(`Connector "${connector.id}" color must be a non-empty string.`);
  }
  return true;
}

export function validateSnap(snap) {
  if (!isPlainObject(snap)) {
    throw new Error('Document snap settings must be a plain object.');
  }
  if (typeof snap.grid !== 'boolean') {
    throw new Error('Document snap.grid must be a boolean.');
  }
  if (typeof snap.guides !== 'boolean') {
    throw new Error('Document snap.guides must be a boolean.');
  }
  if (typeof snap.gridSize !== 'number' || !Number.isFinite(snap.gridSize) || snap.gridSize <= 0) {
    throw new Error('Document snap.gridSize must be a positive finite number.');
  }
  return true;
}

export function migrateDocument(input) {
  if (!isPlainObject(input)) {
    throw new Error('Document must be a plain object.');
  }
  const cloned = cloneValue(input);
  if (cloned.version === 1) {
    cloned.version = SCHEMA_VERSION;
    if (cloned.snap === undefined) {
      cloned.snap = cloneValue(DEFAULT_SNAP);
    } else if (isPlainObject(cloned.snap)) {
      cloned.snap = cloneValue({ ...DEFAULT_SNAP, ...cloned.snap });
    }
    return cloned;
  }
  if (cloned.version === SCHEMA_VERSION) {
    return cloned;
  }
  throw new Error(`Unsupported document version "${cloned.version}". Expected ${SCHEMA_VERSION}.`);
}

export function validateDocument(doc) {
  if (!isPlainObject(doc)) {
    throw new Error('Document must be a plain object.');
  }
  if (doc.version !== SCHEMA_VERSION) {
    throw new Error(`Unsupported document version "${doc.version}". Expected ${SCHEMA_VERSION}.`);
  }
  if (!VALID_MODES.includes(doc.mode)) {
    throw new Error(`Invalid document mode "${doc.mode}".`);
  }
  if (!VALID_PLANES.includes(doc.activePlane)) {
    throw new Error(`Invalid document activePlane "${doc.activePlane}".`);
  }
  if (typeof doc.planeOffset !== 'number' || !Number.isFinite(doc.planeOffset)) {
    throw new Error('Document planeOffset must be a finite number.');
  }
  validateSnap(doc.snap);
  if (!isPlainObject(doc.boxes)) {
    throw new Error('Document boxes must be a plain object map.');
  }
  if (!isPlainObject(doc.connectors)) {
    throw new Error('Document connectors must be a plain object map.');
  }
  for (const [key, box] of Object.entries(doc.boxes)) {
    validateBox(box);
    if (key !== box.id) {
      throw new Error(`Box map key "${key}" does not match box.id "${box.id}".`);
    }
  }
  for (const [key, connector] of Object.entries(doc.connectors)) {
    validateConnector(connector, doc.boxes);
    if (key !== connector.id) {
      throw new Error(`Connector map key "${key}" does not match connector.id "${connector.id}".`);
    }
  }
  return true;
}

export function createDocument({
  mode = '2d',
  activePlane = 'xy',
  planeOffset = 0,
  snap = DEFAULT_SNAP,
  boxes = {},
  connectors = {},
} = {}) {
  if (!isPlainObject(boxes)) {
    throw new Error('boxes must be a plain object.');
  }
  if (!isPlainObject(connectors)) {
    throw new Error('connectors must be a plain object.');
  }
  const normalizedSnap = isPlainObject(snap)
    ? cloneValue({ ...DEFAULT_SNAP, ...snap })
    : cloneValue(snap);
  const doc = {
    version: SCHEMA_VERSION,
    mode,
    activePlane,
    planeOffset: normalizeZero(planeOffset),
    snap: normalizedSnap,
    boxes: cloneValue(boxes),
    connectors: cloneValue(connectors),
  };
  validateDocument(doc);
  return doc;
}

export function updateSnapSettings(doc, patch) {
  validateDocument(doc);
  if (!isPlainObject(patch)) {
    throw new Error('Snap settings patch must be a plain object.');
  }
  const nextDoc = cloneDocument(doc);
  nextDoc.snap = cloneValue({
    ...nextDoc.snap,
    ...cloneValue(patch),
  });
  validateDocument(nextDoc);
  return nextDoc;
}

export function createBox(doc, boxInput = {}) {
  validateDocument(doc);
  if (!isPlainObject(boxInput)) {
    throw new Error('boxInput must be a plain object.');
  }
  const nextDoc = cloneDocument(doc);
  const id = boxInput.id !== undefined ? boxInput.id : generateId('box', nextDoc.boxes);
  if (typeof id !== 'string' || id.trim().length === 0) {
    throw new Error('Box id must be a non-empty string.');
  }
  if (Object.prototype.hasOwnProperty.call(nextDoc.boxes, id)) {
    throw new Error(`Box with id "${id}" already exists.`);
  }
  const inputClone = cloneValue(boxInput);
  const box = {
    ...DEFAULT_BOX,
    ...inputClone,
    id,
  };
  if (inputClone.z === undefined && nextDoc.mode === '2d' && nextDoc.activePlane === 'xy') {
    box.z = nextDoc.planeOffset;
  } else if (inputClone.y === undefined && nextDoc.mode === '2d' && nextDoc.activePlane === 'xz') {
    box.y = nextDoc.planeOffset;
  } else if (inputClone.x === undefined && nextDoc.mode === '2d' && nextDoc.activePlane === 'yz') {
    box.x = nextDoc.planeOffset;
  }
  const normalizedBox = cloneValue(box);
  validateBox(normalizedBox);
  nextDoc.boxes[id] = normalizedBox;
  return nextDoc;
}

export function updateBox(doc, boxId, patch) {
  validateDocument(doc);
  if (typeof boxId !== 'string' || !Object.prototype.hasOwnProperty.call(doc.boxes, boxId)) {
    throw new Error(`Box "${boxId}" does not exist.`);
  }
  if (!isPlainObject(patch)) {
    throw new Error('Box patch must be a plain object.');
  }
  if (patch.id !== undefined && patch.id !== boxId) {
    throw new Error(`Cannot change box id from "${boxId}" to "${patch.id}".`);
  }
  const nextDoc = cloneDocument(doc);
  const updatedBox = cloneValue({
    ...nextDoc.boxes[boxId],
    ...cloneValue(patch),
    id: boxId,
  });
  validateBox(updatedBox);
  nextDoc.boxes[boxId] = updatedBox;
  return nextDoc;
}

export function deleteBox(doc, boxId) {
  validateDocument(doc);
  if (typeof boxId !== 'string' || !Object.prototype.hasOwnProperty.call(doc.boxes, boxId)) {
    throw new Error(`Box "${boxId}" does not exist.`);
  }
  const nextDoc = cloneDocument(doc);
  delete nextDoc.boxes[boxId];
  for (const [connId, conn] of Object.entries(nextDoc.connectors)) {
    if (conn.sourceId === boxId || conn.targetId === boxId) {
      delete nextDoc.connectors[connId];
    }
  }
  return nextDoc;
}

export function createConnector(doc, connInput = {}) {
  validateDocument(doc);
  if (!isPlainObject(connInput)) {
    throw new Error('connInput must be a plain object.');
  }
  const nextDoc = cloneDocument(doc);
  const id = connInput.id !== undefined ? connInput.id : generateId('conn', nextDoc.connectors);
  if (typeof id !== 'string' || id.trim().length === 0) {
    throw new Error('Connector id must be a non-empty string.');
  }
  if (Object.prototype.hasOwnProperty.call(nextDoc.connectors, id)) {
    throw new Error(`Connector with id "${id}" already exists.`);
  }
  const connector = cloneValue({
    ...DEFAULT_CONNECTOR,
    ...cloneValue(connInput),
    id,
  });
  validateConnector(connector, nextDoc.boxes);
  nextDoc.connectors[id] = connector;
  return nextDoc;
}

export function updateConnector(doc, connId, patch) {
  validateDocument(doc);
  if (typeof connId !== 'string' || !Object.prototype.hasOwnProperty.call(doc.connectors, connId)) {
    throw new Error(`Connector "${connId}" does not exist.`);
  }
  if (!isPlainObject(patch)) {
    throw new Error('Connector patch must be a plain object.');
  }
  if (patch.id !== undefined && patch.id !== connId) {
    throw new Error(`Cannot change connector id from "${connId}" to "${patch.id}".`);
  }
  const nextDoc = cloneDocument(doc);
  const updatedConnector = cloneValue({
    ...nextDoc.connectors[connId],
    ...cloneValue(patch),
    id: connId,
  });
  validateConnector(updatedConnector, nextDoc.boxes);
  nextDoc.connectors[connId] = updatedConnector;
  return nextDoc;
}

export function deleteConnector(doc, connId) {
  validateDocument(doc);
  if (typeof connId !== 'string' || !Object.prototype.hasOwnProperty.call(doc.connectors, connId)) {
    throw new Error(`Connector "${connId}" does not exist.`);
  }
  const nextDoc = cloneDocument(doc);
  delete nextDoc.connectors[connId];
  return nextDoc;
}

export function get2DPosition(box, plane = 'xy') {
  if (!isPlainObject(box)) {
    throw new Error('Box must be a plain object.');
  }
  if (!VALID_PLANES.includes(plane)) {
    throw new Error(`Invalid plane "${plane}".`);
  }
  for (const axis of ['x', 'y', 'z']) {
    if (typeof box[axis] !== 'number' || !Number.isFinite(box[axis])) {
      throw new Error(`Box coordinate ${axis} must be a finite number.`);
    }
  }
  if (plane === 'xy') {
    return { u: normalizeZero(box.x), v: normalizeZero(-box.y) };
  }
  if (plane === 'xz') {
    return { u: normalizeZero(box.x), v: normalizeZero(box.z) };
  }
  return { u: normalizeZero(box.z), v: normalizeZero(-box.y) };
}

export function set2DPosition(box, u, v, plane = 'xy', planeOffset = undefined) {
  if (!isPlainObject(box)) {
    throw new Error('Box must be a plain object.');
  }
  if (!VALID_PLANES.includes(plane)) {
    throw new Error(`Invalid plane "${plane}".`);
  }
  if (typeof u !== 'number' || !Number.isFinite(u) || typeof v !== 'number' || !Number.isFinite(v)) {
    throw new Error('2D coordinates u and v must be finite numbers.');
  }
  if (planeOffset !== undefined && (typeof planeOffset !== 'number' || !Number.isFinite(planeOffset))) {
    throw new Error('planeOffset must be a finite number when provided.');
  }
  const nextBox = cloneValue(box);
  if (plane === 'xy') {
    nextBox.x = normalizeZero(u);
    nextBox.y = normalizeZero(-v);
    if (planeOffset !== undefined) {
      nextBox.z = normalizeZero(planeOffset);
    }
  } else if (plane === 'xz') {
    nextBox.x = normalizeZero(u);
    nextBox.z = normalizeZero(v);
    if (planeOffset !== undefined) {
      nextBox.y = normalizeZero(planeOffset);
    }
  } else {
    nextBox.z = normalizeZero(u);
    nextBox.y = normalizeZero(-v);
    if (planeOffset !== undefined) {
      nextBox.x = normalizeZero(planeOffset);
    }
  }
  return nextBox;
}

export function exportDocument(doc) {
  validateDocument(doc);
  return JSON.stringify(cloneDocument(doc), null, 2);
}

export function importDocument(input) {
  let parsed;
  if (typeof input === 'string') {
    parsed = JSON.parse(input);
  } else if (isPlainObject(input)) {
    parsed = input;
  } else {
    throw new Error('importDocument expects a JSON string or plain object.');
  }
  const migrated = migrateDocument(parsed);
  validateDocument(migrated);
  return migrated;
}
