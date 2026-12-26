import {
  VALID_PLANES,
  cloneDocument,
  get2DPosition,
  normalizeZero,
  set2DPosition,
  validateDocument,
} from './model.js';

export function getNormalAxis(plane) {
  if (!VALID_PLANES.includes(plane)) {
    throw new Error(`Invalid plane "${plane}".`);
  }
  if (plane === 'xy') return 'z';
  if (plane === 'xz') return 'y';
  return 'x';
}

export function convert2DTo3D(doc, { plane = doc.activePlane || 'xy', planeOffset = 0 } = {}) {
  validateDocument(doc);
  if (!VALID_PLANES.includes(plane)) {
    throw new Error(`Invalid plane "${plane}".`);
  }
  if (typeof planeOffset !== 'number' || !Number.isFinite(planeOffset)) {
    throw new Error('planeOffset must be a finite number.');
  }
  const sourcePlane = doc.activePlane || 'xy';
  const normalizedOffset = normalizeZero(planeOffset);
  const nextDoc = cloneDocument(doc);
  nextDoc.mode = '3d';
  nextDoc.activePlane = plane;
  nextDoc.planeOffset = normalizedOffset;

  for (const [id, box] of Object.entries(nextDoc.boxes)) {
    const { u, v } = get2DPosition(box, sourcePlane);
    nextDoc.boxes[id] = set2DPosition(box, u, v, plane, normalizedOffset);
  }
  return nextDoc;
}

export function areBoxesCoplanar(doc, plane = doc.activePlane || 'xy', epsilon = 1e-6) {
  validateDocument(doc);
  if (!VALID_PLANES.includes(plane)) {
    throw new Error(`Invalid plane "${plane}".`);
  }
  if (typeof epsilon !== 'number' || !Number.isFinite(epsilon) || epsilon < 0) {
    throw new Error('epsilon must be a finite non-negative number.');
  }
  const normalAxis = getNormalAxis(plane);
  const boxes = Object.values(doc.boxes);
  if (boxes.length === 0) {
    return {
      coplanar: true,
      plane,
      offset: normalizeZero(doc.planeOffset ?? 0),
      maxDeviation: 0,
    };
  }
  const offset = normalizeZero(boxes[0][normalAxis]);
  let maxDeviation = 0;
  for (const box of boxes) {
    const dev = Math.abs(box[normalAxis] - offset);
    if (dev > maxDeviation) {
      maxDeviation = dev;
    }
  }
  return {
    coplanar: maxDeviation <= epsilon,
    plane,
    offset,
    maxDeviation: normalizeZero(maxDeviation),
  };
}
