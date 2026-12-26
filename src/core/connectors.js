import { get2DPosition, normalizeZero, validateDocument } from './model.js';

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function getParallelOffset(parallelIndex, parallelCount, parallelSpacing) {
  if (parallelCount <= 1) {
    return 0;
  }
  return (parallelIndex - (parallelCount - 1) / 2) * parallelSpacing;
}

function groupConnectorIndices(doc) {
  const groups = new Map();
  for (const connector of Object.values(doc.connectors)) {
    const pairKey = [connector.sourceId, connector.targetId].sort().join('::');
    if (!groups.has(pairKey)) {
      groups.set(pairKey, []);
    }
    groups.get(pairKey).push(connector);
  }
  const meta = new Map();
  for (const list of groups.values()) {
    list.sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
    const parallelCount = list.length;
    list.forEach((conn, parallelIndex) => {
      meta.set(conn.id, { parallelIndex, parallelCount });
    });
  }
  return meta;
}

function computeStraightBoundary2D(cx, cy, hw, hh, dx, dy, parallelOffset) {
  const denom = Math.max(Math.abs(dx) / hw, Math.abs(dy) / hh);
  const t = denom > 1e-12 ? 1 / denom : 1;
  let bx = cx + dx * t;
  let by = cy + dy * t;
  let port;
  if (Math.abs(dx) / hw >= Math.abs(dy) / hh) {
    port = dx >= 0 ? 'right' : 'left';
    const clampedOff = clamp(parallelOffset, -0.35 * (hh * 2), 0.35 * (hh * 2));
    by = clamp(by + clampedOff, cy - hh, cy + hh);
  } else {
    port = dy >= 0 ? 'bottom' : 'top';
    const clampedOff = clamp(parallelOffset, -0.35 * (hw * 2), 0.35 * (hw * 2));
    bx = clamp(bx + clampedOff, cx - hw, cx + hw);
  }
  return {
    point: { x: normalizeZero(bx), y: normalizeZero(by) },
    port,
  };
}

export function computeConnectorEndpoints2D(sourceBox, targetBox, connector, options = {}) {
  const {
    plane = 'xy',
    parallelIndex = 0,
    parallelCount = 1,
    parallelSpacing = 14,
  } = options;

  const { u: sx, v: sy } = get2DPosition(sourceBox, plane);
  const { u: tx, v: ty } = get2DPosition(targetBox, plane);
  const hwA = sourceBox.width / 2;
  const hhA = sourceBox.height / 2;
  const hwB = targetBox.width / 2;
  const hhB = targetBox.height / 2;
  const routing = connector.routing || 'orthogonal';

  if (sourceBox.id === targetBox.id) {
    const loopOffset = 28 + parallelIndex * parallelSpacing;
    const start = { x: normalizeZero(sx + hwA * 0.4), y: normalizeZero(sy - hhA) };
    const p1 = { x: start.x, y: normalizeZero(sy - hhA - loopOffset) };
    const p2 = { x: normalizeZero(sx + hwA + loopOffset), y: p1.y };
    const p3 = { x: p2.x, y: normalizeZero(sy - hhA * 0.4) };
    const end = { x: normalizeZero(sx + hwA), y: p3.y };
    return {
      id: connector.id,
      sourceId: sourceBox.id,
      targetId: targetBox.id,
      routing,
      start,
      end,
      points: [start, p1, p2, p3, end],
      labelPosition: { x: normalizeZero((p1.x + p2.x) / 2), y: p1.y },
      sourcePort: 'top',
      targetPort: 'right',
      isSelfLoop: true,
    };
  }

  const dx = tx - sx;
  const dy = ty - sy;
  const parallelOffset = getParallelOffset(parallelIndex, parallelCount, parallelSpacing);

  if (Math.abs(dx) < 1e-9 && Math.abs(dy) < 1e-9) {
    const offA = clamp(parallelOffset, -0.35 * sourceBox.height, 0.35 * sourceBox.height);
    const offB = clamp(parallelOffset, -0.35 * targetBox.height, 0.35 * targetBox.height);
    const start = { x: normalizeZero(sx + hwA), y: normalizeZero(sy + offA) };
    const end = { x: normalizeZero(tx - hwB), y: normalizeZero(ty + offB) };
    return {
      id: connector.id,
      sourceId: sourceBox.id,
      targetId: targetBox.id,
      routing,
      start,
      end,
      points: [start, end],
      labelPosition: {
        x: normalizeZero((start.x + end.x) / 2),
        y: normalizeZero((start.y + end.y) / 2),
      },
      sourcePort: 'right',
      targetPort: 'left',
      isSelfLoop: false,
    };
  }

  if (routing === 'straight') {
    const srcHit = computeStraightBoundary2D(sx, sy, hwA, hhA, dx, dy, parallelOffset);
    const dstHit = computeStraightBoundary2D(tx, ty, hwB, hhB, -dx, -dy, parallelOffset);
    return {
      id: connector.id,
      sourceId: sourceBox.id,
      targetId: targetBox.id,
      routing: 'straight',
      start: srcHit.point,
      end: dstHit.point,
      points: [srcHit.point, dstHit.point],
      labelPosition: {
        x: normalizeZero((srcHit.point.x + dstHit.point.x) / 2),
        y: normalizeZero((srcHit.point.y + dstHit.point.y) / 2),
      },
      sourcePort: srcHit.port,
      targetPort: dstHit.port,
      isSelfLoop: false,
    };
  }

  const normX = Math.abs(dx) / (hwA + hwB);
  const normY = Math.abs(dy) / (hhA + hhB);
  let start;
  let end;
  let points;
  let sourcePort;
  let targetPort;
  let labelPosition;

  if (normX >= normY) {
    const sign = dx >= 0 ? 1 : -1;
    sourcePort = sign > 0 ? 'right' : 'left';
    targetPort = sign > 0 ? 'left' : 'right';
    const offA = clamp(parallelOffset, -0.35 * sourceBox.height, 0.35 * sourceBox.height);
    const offB = clamp(parallelOffset, -0.35 * targetBox.height, 0.35 * targetBox.height);
    start = { x: normalizeZero(sx + sign * hwA), y: normalizeZero(sy + offA) };
    end = { x: normalizeZero(tx - sign * hwB), y: normalizeZero(ty + offB) };
    if (Math.abs(start.y - end.y) < 1e-6) {
      points = [start, end];
      labelPosition = {
        x: normalizeZero((start.x + end.x) / 2),
        y: normalizeZero((start.y + end.y) / 2),
      };
    } else {
      const midX = normalizeZero((start.x + end.x) / 2);
      const mid1 = { x: midX, y: start.y };
      const mid2 = { x: midX, y: end.y };
      points = [start, mid1, mid2, end];
      labelPosition = { x: midX, y: normalizeZero((mid1.y + mid2.y) / 2) };
    }
  } else {
    const sign = dy >= 0 ? 1 : -1;
    sourcePort = sign > 0 ? 'bottom' : 'top';
    targetPort = sign > 0 ? 'top' : 'bottom';
    const offA = clamp(parallelOffset, -0.35 * sourceBox.width, 0.35 * sourceBox.width);
    const offB = clamp(parallelOffset, -0.35 * targetBox.width, 0.35 * targetBox.width);
    start = { x: normalizeZero(sx + offA), y: normalizeZero(sy + sign * hhA) };
    end = { x: normalizeZero(tx + offB), y: normalizeZero(ty - sign * hhB) };
    if (Math.abs(start.x - end.x) < 1e-6) {
      points = [start, end];
      labelPosition = {
        x: normalizeZero((start.x + end.x) / 2),
        y: normalizeZero((start.y + end.y) / 2),
      };
    } else {
      const midY = normalizeZero((start.y + end.y) / 2);
      const mid1 = { x: start.x, y: midY };
      const mid2 = { x: end.x, y: midY };
      points = [start, mid1, mid2, end];
      labelPosition = { x: normalizeZero((mid1.x + mid2.x) / 2), y: midY };
    }
  }

  return {
    id: connector.id,
    sourceId: sourceBox.id,
    targetId: targetBox.id,
    routing: 'orthogonal',
    start,
    end,
    points,
    labelPosition,
    sourcePort,
    targetPort,
    isSelfLoop: false,
  };
}

function computeStraightBoundary3D(cx, cy, cz, hw, hh, hd, dx, dy, dz, parallelOffset) {
  const rx = Math.abs(dx) / hw;
  const ry = Math.abs(dy) / hh;
  const rz = Math.abs(dz) / hd;
  const denom = Math.max(rx, ry, rz);
  const t = denom > 1e-12 ? 1 / denom : 1;
  let bx = cx + dx * t;
  let by = cy + dy * t;
  let bz = cz + dz * t;
  let port;

  if (rx >= ry && rx >= rz) {
    port = dx >= 0 ? '+x' : '-x';
    const off = clamp(parallelOffset, -0.35 * (hh * 2), 0.35 * (hh * 2));
    by = clamp(by + off, cy - hh, cy + hh);
  } else if (ry >= rx && ry >= rz) {
    port = dy >= 0 ? '+y' : '-y';
    const off = clamp(parallelOffset, -0.35 * (hw * 2), 0.35 * (hw * 2));
    bx = clamp(bx + off, cx - hw, cx + hw);
  } else {
    port = dz >= 0 ? '+z' : '-z';
    const off = clamp(parallelOffset, -0.35 * (hw * 2), 0.35 * (hw * 2));
    bx = clamp(bx + off, cx - hw, cx + hw);
  }

  return {
    point: { x: normalizeZero(bx), y: normalizeZero(by), z: normalizeZero(bz) },
    port,
  };
}

function pointsEqual3D(a, b) {
  return (
    Math.abs(a.x - b.x) < 1e-6 &&
    Math.abs(a.y - b.y) < 1e-6 &&
    Math.abs(a.z - b.z) < 1e-6
  );
}

function dedupePolyline3D(rawPoints) {
  const result = [];
  for (const pt of rawPoints) {
    if (result.length === 0 || !pointsEqual3D(result[result.length - 1], pt)) {
      result.push(pt);
    }
  }
  return result;
}

export function computeConnectorEndpoints3D(sourceBox, targetBox, connector, options = {}) {
  const {
    parallelIndex = 0,
    parallelCount = 1,
    parallelSpacing = 14,
  } = options;

  const sx = sourceBox.x;
  const sy = sourceBox.y;
  const sz = sourceBox.z;
  const tx = targetBox.x;
  const ty = targetBox.y;
  const tz = targetBox.z;
  const hwA = sourceBox.width / 2;
  const hhA = sourceBox.height / 2;
  const hdA = sourceBox.depth / 2;
  const hwB = targetBox.width / 2;
  const hhB = targetBox.height / 2;
  const hdB = targetBox.depth / 2;
  const routing = connector.routing || 'orthogonal';

  if (sourceBox.id === targetBox.id) {
    const loopOffset = 28 + parallelIndex * parallelSpacing;
    const start = { x: normalizeZero(sx + hwA * 0.4), y: normalizeZero(sy + hhA), z: normalizeZero(sz) };
    const p1 = { x: start.x, y: normalizeZero(sy + hhA + loopOffset), z: normalizeZero(sz) };
    const p2 = { x: normalizeZero(sx + hwA + loopOffset), y: p1.y, z: normalizeZero(sz) };
    const p3 = { x: p2.x, y: normalizeZero(sy + hhA * 0.4), z: normalizeZero(sz) };
    const end = { x: normalizeZero(sx + hwA), y: p3.y, z: normalizeZero(sz) };
    return {
      id: connector.id,
      sourceId: sourceBox.id,
      targetId: targetBox.id,
      routing,
      start,
      end,
      points: [start, p1, p2, p3, end],
      labelPosition: {
        x: normalizeZero((p1.x + p2.x) / 2),
        y: p1.y,
        z: normalizeZero(sz),
      },
      sourcePort: '+y',
      targetPort: '+x',
      isSelfLoop: true,
    };
  }

  const dx = tx - sx;
  const dy = ty - sy;
  const dz = tz - sz;
  const parallelOffset = getParallelOffset(parallelIndex, parallelCount, parallelSpacing);

  if (Math.abs(dx) < 1e-9 && Math.abs(dy) < 1e-9 && Math.abs(dz) < 1e-9) {
    const offA = clamp(parallelOffset, -0.35 * sourceBox.height, 0.35 * sourceBox.height);
    const offB = clamp(parallelOffset, -0.35 * targetBox.height, 0.35 * targetBox.height);
    const start = { x: normalizeZero(sx + hwA), y: normalizeZero(sy + offA), z: normalizeZero(sz) };
    const end = { x: normalizeZero(tx - hwB), y: normalizeZero(ty + offB), z: normalizeZero(tz) };
    return {
      id: connector.id,
      sourceId: sourceBox.id,
      targetId: targetBox.id,
      routing,
      start,
      end,
      points: [start, end],
      labelPosition: {
        x: normalizeZero((start.x + end.x) / 2),
        y: normalizeZero((start.y + end.y) / 2),
        z: normalizeZero((start.z + end.z) / 2),
      },
      sourcePort: '+x',
      targetPort: '-x',
      isSelfLoop: false,
    };
  }

  if (routing === 'straight') {
    const srcHit = computeStraightBoundary3D(sx, sy, sz, hwA, hhA, hdA, dx, dy, dz, parallelOffset);
    const dstHit = computeStraightBoundary3D(tx, ty, tz, hwB, hhB, hdB, -dx, -dy, -dz, parallelOffset);
    return {
      id: connector.id,
      sourceId: sourceBox.id,
      targetId: targetBox.id,
      routing: 'straight',
      start: srcHit.point,
      end: dstHit.point,
      points: [srcHit.point, dstHit.point],
      labelPosition: {
        x: normalizeZero((srcHit.point.x + dstHit.point.x) / 2),
        y: normalizeZero((srcHit.point.y + dstHit.point.y) / 2),
        z: normalizeZero((srcHit.point.z + dstHit.point.z) / 2),
      },
      sourcePort: srcHit.port,
      targetPort: dstHit.port,
      isSelfLoop: false,
    };
  }

  const normX = Math.abs(dx) / (hwA + hwB);
  const normY = Math.abs(dy) / (hhA + hhB);
  const normZ = Math.abs(dz) / (hdA + hdB);

  let start;
  let end;
  let sourcePort;
  let targetPort;
  let rawPoints;

  if (normX >= normY && normX >= normZ) {
    const sign = dx >= 0 ? 1 : -1;
    sourcePort = sign > 0 ? '+x' : '-x';
    targetPort = sign > 0 ? '-x' : '+x';
    const offA = clamp(parallelOffset, -0.35 * sourceBox.height, 0.35 * sourceBox.height);
    const offB = clamp(parallelOffset, -0.35 * targetBox.height, 0.35 * targetBox.height);
    start = { x: normalizeZero(sx + sign * hwA), y: normalizeZero(sy + offA), z: normalizeZero(sz) };
    end = { x: normalizeZero(tx - sign * hwB), y: normalizeZero(ty + offB), z: normalizeZero(tz) };
    const midX = normalizeZero((start.x + end.x) / 2);
    rawPoints = [
      start,
      { x: midX, y: start.y, z: start.z },
      { x: midX, y: end.y, z: start.z },
      { x: midX, y: end.y, z: end.z },
      end,
    ];
  } else if (normY >= normX && normY >= normZ) {
    const sign = dy >= 0 ? 1 : -1;
    sourcePort = sign > 0 ? '+y' : '-y';
    targetPort = sign > 0 ? '-y' : '+y';
    const offA = clamp(parallelOffset, -0.35 * sourceBox.width, 0.35 * sourceBox.width);
    const offB = clamp(parallelOffset, -0.35 * targetBox.width, 0.35 * targetBox.width);
    start = { x: normalizeZero(sx + offA), y: normalizeZero(sy + sign * hhA), z: normalizeZero(sz) };
    end = { x: normalizeZero(tx + offB), y: normalizeZero(ty - sign * hhB), z: normalizeZero(tz) };
    const midY = normalizeZero((start.y + end.y) / 2);
    rawPoints = [
      start,
      { x: start.x, y: midY, z: start.z },
      { x: end.x, y: midY, z: start.z },
      { x: end.x, y: midY, z: end.z },
      end,
    ];
  } else {
    const sign = dz >= 0 ? 1 : -1;
    sourcePort = sign > 0 ? '+z' : '-z';
    targetPort = sign > 0 ? '-z' : '+z';
    const offA = clamp(parallelOffset, -0.35 * sourceBox.width, 0.35 * sourceBox.width);
    const offB = clamp(parallelOffset, -0.35 * targetBox.width, 0.35 * targetBox.width);
    start = { x: normalizeZero(sx + offA), y: normalizeZero(sy), z: normalizeZero(sz + sign * hdA) };
    end = { x: normalizeZero(tx + offB), y: normalizeZero(ty), z: normalizeZero(tz - sign * hdB) };
    const midZ = normalizeZero((start.z + end.z) / 2);
    rawPoints = [
      start,
      { x: start.x, y: start.y, z: midZ },
      { x: end.x, y: start.y, z: midZ },
      { x: end.x, y: end.y, z: midZ },
      end,
    ];
  }

  const points = dedupePolyline3D(rawPoints);
  if (points.length === 1) {
    points.push({ ...end });
  }
  const midIdx = Math.floor(points.length / 2);
  const labelPosition =
    points.length % 2 === 1
      ? { ...points[midIdx] }
      : {
          x: normalizeZero((points[midIdx - 1].x + points[midIdx].x) / 2),
          y: normalizeZero((points[midIdx - 1].y + points[midIdx].y) / 2),
          z: normalizeZero((points[midIdx - 1].z + points[midIdx].z) / 2),
        };

  return {
    id: connector.id,
    sourceId: sourceBox.id,
    targetId: targetBox.id,
    routing: 'orthogonal',
    start,
    end,
    points,
    labelPosition,
    sourcePort,
    targetPort,
    isSelfLoop: false,
  };
}

export function computeAllConnectors2D(doc, plane = doc.activePlane || 'xy') {
  validateDocument(doc);
  const meta = groupConnectorIndices(doc);
  const result = {};
  for (const connector of Object.values(doc.connectors)) {
    const sourceBox = doc.boxes[connector.sourceId];
    const targetBox = doc.boxes[connector.targetId];
    const { parallelIndex, parallelCount } = meta.get(connector.id);
    result[connector.id] = computeConnectorEndpoints2D(sourceBox, targetBox, connector, {
      plane,
      parallelIndex,
      parallelCount,
    });
  }
  return result;
}

export function computeAllConnectors3D(doc) {
  validateDocument(doc);
  const meta = groupConnectorIndices(doc);
  const result = {};
  for (const connector of Object.values(doc.connectors)) {
    const sourceBox = doc.boxes[connector.sourceId];
    const targetBox = doc.boxes[connector.targetId];
    const { parallelIndex, parallelCount } = meta.get(connector.id);
    result[connector.id] = computeConnectorEndpoints3D(sourceBox, targetBox, connector, {
      parallelIndex,
      parallelCount,
    });
  }
  return result;
}
