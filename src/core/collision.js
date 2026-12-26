import {
  VALID_PLANES,
  cloneDocument,
  get2DPosition,
  normalizeZero,
  set2DPosition,
  validateDocument,
} from './model.js';

export function projectBoxTo2D(box, plane = 'xy') {
  if (!VALID_PLANES.includes(plane)) {
    throw new Error(`Invalid plane "${plane}".`);
  }
  const { u, v } = get2DPosition(box, plane);
  return {
    id: box.id,
    text: box.text,
    cx: u,
    cy: v,
    width: box.width,
    height: box.height,
  };
}

export function check2DCollisions(projectedBoxes, epsilon = 1e-6, minGap = 0) {
  if (!Array.isArray(projectedBoxes)) {
    throw new Error('projectedBoxes must be an array.');
  }
  if (typeof epsilon !== 'number' || !Number.isFinite(epsilon) || epsilon < 0) {
    throw new Error('epsilon must be a finite non-negative number.');
  }
  if (typeof minGap !== 'number' || !Number.isFinite(minGap) || minGap < 0) {
    throw new Error('minGap must be a finite non-negative number.');
  }
  const collisions = [];
  for (let i = 0; i < projectedBoxes.length; i += 1) {
    const a = projectedBoxes[i];
    for (let j = i + 1; j < projectedBoxes.length; j += 1) {
      const b = projectedBoxes[j];
      const overlapX = (a.width / 2 + b.width / 2 + minGap) - Math.abs(a.cx - b.cx);
      const overlapY = (a.height / 2 + b.height / 2 + minGap) - Math.abs(a.cy - b.cy);
      if (overlapX > epsilon && overlapY > epsilon) {
        collisions.push({
          boxAId: a.id,
          boxALabel: a.text,
          boxBId: b.id,
          boxBLabel: b.text,
          overlapX: normalizeZero(overlapX),
          overlapY: normalizeZero(overlapY),
          overlapArea: normalizeZero(overlapX * overlapY),
        });
      }
    }
  }
  return collisions;
}

export function attemptSquash3DTo2D(
  doc,
  { plane = doc.activePlane || 'xy', planeOffset = 0, epsilon = 1e-6, minGap = 0 } = {},
) {
  validateDocument(doc);
  if (!VALID_PLANES.includes(plane)) {
    throw new Error(`Invalid plane "${plane}".`);
  }
  if (typeof planeOffset !== 'number' || !Number.isFinite(planeOffset)) {
    throw new Error('planeOffset must be a finite number.');
  }
  if (typeof epsilon !== 'number' || !Number.isFinite(epsilon) || epsilon < 0) {
    throw new Error('epsilon must be a finite non-negative number.');
  }
  if (typeof minGap !== 'number' || !Number.isFinite(minGap) || minGap < 0) {
    throw new Error('minGap must be a finite non-negative number.');
  }

  const boxes = Object.values(doc.boxes);
  const projected = boxes.map((box) => projectBoxTo2D(box, plane));
  const collisions = check2DCollisions(projected, epsilon, minGap);

  if (collisions.length > 0) {
    return {
      ok: false,
      plane,
      collisions,
      document: undefined,
    };
  }

  const normalizedOffset = normalizeZero(planeOffset);
  const squashed = cloneDocument(doc);
  squashed.mode = '2d';
  squashed.activePlane = plane;
  squashed.planeOffset = normalizedOffset;

  for (const [id, box] of Object.entries(squashed.boxes)) {
    const { u, v } = get2DPosition(box, plane);
    squashed.boxes[id] = set2DPosition(box, u, v, plane, normalizedOffset);
  }

  return {
    ok: true,
    plane,
    collisions: [],
    document: squashed,
  };
}
