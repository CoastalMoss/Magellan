import {
  BOX_MIN_HEIGHT,
  BOX_MIN_WIDTH,
  get2DPosition,
  normalizeZero,
} from './model.js';

export const DEFAULT_SNAP_THRESHOLD_PX = 7;
export const SNAP_EPSILON = 1e-4;
const SPACING_MATCH_TOLERANCE = 0.5;
const MIN_SPACING_GAP = 1;

function roundMetric(val) {
  return normalizeZero(Math.round(val * 1000) / 1000);
}

export function snapValueToGrid(value, gridSize = 20) {
  if (!Number.isFinite(value) || !Number.isFinite(gridSize) || gridSize <= 0) {
    return normalizeZero(value);
  }
  return roundMetric(Math.round(value / gridSize) * gridSize);
}

export function makeRect(id, centerU, centerV, width, height) {
  const hw = width / 2;
  const hh = height / 2;
  return {
    id,
    minU: normalizeZero(centerU - hw),
    maxU: normalizeZero(centerU + hw),
    centerU: normalizeZero(centerU),
    width: normalizeZero(width),
    minV: normalizeZero(centerV - hh),
    maxV: normalizeZero(centerV + hh),
    centerV: normalizeZero(centerV),
    height: normalizeZero(height),
  };
}

export function makeRectFromEdges(id, minU, maxU, minV, maxV) {
  const width = maxU - minU;
  const height = maxV - minV;
  return {
    id,
    minU: normalizeZero(minU),
    maxU: normalizeZero(maxU),
    centerU: normalizeZero((minU + maxU) / 2),
    width: normalizeZero(width),
    minV: normalizeZero(minV),
    maxV: normalizeZero(maxV),
    centerV: normalizeZero((minV + maxV) / 2),
    height: normalizeZero(height),
  };
}

export function getBoxRect2D(box, plane = 'xy') {
  const { u, v } = get2DPosition(box, plane);
  return makeRect(box.id, u, v, box.width, box.height);
}

export function getBoxRect3D(box, plane = 'xy') {
  if (plane === 'xz') {
    return makeRect(box.id, box.x, box.z, box.width, box.depth);
  }
  if (plane === 'yz') {
    return makeRect(box.id, box.z, box.y, box.depth, box.height);
  }
  return makeRect(box.id, box.x, box.y, box.width, box.height);
}

export function getGroupBounds(rects) {
  if (!Array.isArray(rects) || rects.length === 0) {
    return null;
  }
  let minU = Infinity;
  let maxU = -Infinity;
  let minV = Infinity;
  let maxV = -Infinity;
  for (const r of rects) {
    if (r.minU < minU) minU = r.minU;
    if (r.maxU > maxU) maxU = r.maxU;
    if (r.minV < minV) minV = r.minV;
    if (r.maxV > maxV) maxV = r.maxV;
  }
  return makeRectFromEdges('__group__', minU, maxU, minV, maxV);
}

function getAxisBounds(rect, axis) {
  if (axis === 'u') {
    return {
      min: rect.minU,
      max: rect.maxU,
      center: rect.centerU,
      size: rect.width,
      perpMin: rect.minV,
      perpMax: rect.maxV,
      perpCenter: rect.centerV,
    };
  }
  return {
    min: rect.minV,
    max: rect.maxV,
    center: rect.centerV,
    size: rect.height,
    perpMin: rect.minU,
    perpMax: rect.maxU,
    perpCenter: rect.centerU,
  };
}

function getPerpOverlap(a, b) {
  const overlapMin = Math.max(a.perpMin, b.perpMin);
  const overlapMax = Math.min(a.perpMax, b.perpMax);
  const overlap = overlapMax - overlapMin;
  return {
    overlaps: overlap > SNAP_EPSILON,
    min: overlapMin,
    max: overlapMax,
    mid: (overlapMin + overlapMax) / 2,
  };
}

const MOVE_ANCHOR_PAIRS = [
  ['min', 'min', 'edge'],
  ['max', 'max', 'edge'],
  ['min', 'max', 'edge'],
  ['max', 'min', 'edge'],
  ['center', 'center', 'center'],
];

function findBestAlignmentDelta(movingRect, otherRects, axis, threshold) {
  const m = getAxisBounds(movingRect, axis);
  let bestDelta = null;
  let bestAbs = threshold + SNAP_EPSILON;

  for (const other of otherRects) {
    const o = getAxisBounds(other, axis);
    for (const [mKey, oKey] of MOVE_ANCHOR_PAIRS) {
      const delta = o[oKey] - m[mKey];
      const absDelta = Math.abs(delta);
      if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
        bestAbs = absDelta;
        bestDelta = delta;
      }
    }
  }

  return bestDelta === null ? null : { delta: bestDelta, absDelta: bestAbs };
}

function getRowColumnPeers(movingRect, otherRects, axis) {
  const m = getAxisBounds(movingRect, axis);
  const peers = [];
  for (const other of otherRects) {
    const o = getAxisBounds(other, axis);
    const ov = getPerpOverlap(m, o);
    if (ov.overlaps) {
      peers.push({ rect: other, bounds: o, overlap: ov });
    }
  }
  peers.sort((a, b) => a.bounds.min - b.bounds.min || a.bounds.max - b.bounds.max);
  return peers;
}

function findBestSpacingDelta(movingRect, otherRects, axis, threshold) {
  const m = getAxisBounds(movingRect, axis);
  const peers = getRowColumnPeers(movingRect, otherRects, axis);
  if (peers.length < 2) return null;

  let bestDelta = null;
  let bestAbs = threshold + SNAP_EPSILON;

  const consider = (targetMin, gap) => {
    if (gap < MIN_SPACING_GAP) return;
    const delta = targetMin - m.min;
    const absDelta = Math.abs(delta);
    if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
      bestAbs = absDelta;
      bestDelta = delta;
    }
  };

  // Partition peers into strictly-left and strictly-right candidates (allowing threshold margin)
  const leftPeers = peers.filter((p) => p.bounds.max <= m.min + threshold + SNAP_EPSILON);
  const rightPeers = peers.filter((p) => p.bounds.min >= m.max - threshold - SNAP_EPSILON);

  // Pattern A: Centering between nearest left and nearest right peers (L — [moving] — R)
  if (leftPeers.length > 0 && rightPeers.length > 0) {
    // Pick the rightmost left-peer and leftmost right-peer
    const nearestLeft = leftPeers.reduce((best, p) => (p.bounds.max > best.bounds.max ? p : best));
    const nearestRight = rightPeers.reduce((best, p) => (p.bounds.min < best.bounds.min ? p : best));
    if (nearestLeft.rect.id !== nearestRight.rect.id) {
      const availSpace = nearestRight.bounds.min - nearestLeft.bounds.max;
      const gap = (availSpace - m.size) / 2;
      if (gap >= MIN_SPACING_GAP) {
        consider(nearestLeft.bounds.max + gap, gap);
      }
    }
  }

  // Pattern B1: Extending to the right of a sequence (A — B — [moving])
  if (leftPeers.length >= 2) {
    const sortedLeft = [...leftPeers].sort((a, b) => a.bounds.max - b.bounds.max);
    const nearestB = sortedLeft[sortedLeft.length - 1];
    for (let i = sortedLeft.length - 2; i >= 0; i -= 1) {
      const peerA = sortedLeft[i];
      const gapAB = nearestB.bounds.min - peerA.bounds.max;
      if (gapAB >= MIN_SPACING_GAP) {
        consider(nearestB.bounds.max + gapAB, gapAB);
        break;
      }
    }
  }

  // Pattern B2: Extending to the left of a sequence ([moving] — A — B)
  if (rightPeers.length >= 2) {
    const sortedRight = [...rightPeers].sort((a, b) => a.bounds.min - b.bounds.min);
    const nearestA = sortedRight[0];
    for (let i = 1; i < sortedRight.length; i += 1) {
      const peerB = sortedRight[i];
      const gapAB = peerB.bounds.min - nearestA.bounds.max;
      if (gapAB >= MIN_SPACING_GAP) {
        consider(nearestA.bounds.min - gapAB - m.size, gapAB);
        break;
      }
    }
  }

  return bestDelta === null ? null : { delta: bestDelta, absDelta: bestAbs };
}

function collectAlignmentGuides(rect, otherRects, axis, allowedMovingAnchors = ['min', 'center', 'max']) {
  const m = getAxisBounds(rect, axis);
  const byValue = new Map();

  for (const other of otherRects) {
    const o = getAxisBounds(other, axis);
    for (const [mKey, oKey, anchorType] of MOVE_ANCHOR_PAIRS) {
      if (!allowedMovingAnchors.includes(mKey)) continue;
      if (Math.abs(o[oKey] - m[mKey]) <= SNAP_EPSILON * 10) {
        const val = roundMetric(o[oKey]);
        const mapKey = `${anchorType}:${Math.round(val * 100)}`;
        let entry = byValue.get(mapKey);
        if (!entry) {
          entry = {
            kind: 'alignment',
            axis,
            value: val,
            start: Math.min(m.perpMin, o.perpMin),
            end: Math.max(m.perpMax, o.perpMax),
            anchorType,
            targetIds: [other.id],
          };
          byValue.set(mapKey, entry);
        } else {
          entry.start = Math.min(entry.start, o.perpMin);
          entry.end = Math.max(entry.end, o.perpMax);
          if (!entry.targetIds.includes(other.id)) {
            entry.targetIds.push(other.id);
          }
        }
      }
    }
  }

  // Deduplicate exact same coordinate line (prefer edge over center if somehow identical)
  const dedup = new Map();
  for (const guide of byValue.values()) {
    const coordKey = Math.round(guide.value * 100);
    const existing = dedup.get(coordKey);
    if (!existing) {
      dedup.set(coordKey, guide);
    } else {
      existing.start = Math.min(existing.start, guide.start);
      existing.end = Math.max(existing.end, guide.end);
      for (const tid of guide.targetIds) {
        if (!existing.targetIds.includes(tid)) existing.targetIds.push(tid);
      }
    }
  }

  return [...dedup.values()].map((g) => ({
    ...g,
    start: roundMetric(g.start),
    end: roundMetric(g.end),
  }));
}

function collectSpacingGuides(rect, otherRects, axis) {
  const m = getAxisBounds(rect, axis);
  const peers = getRowColumnPeers(rect, otherRects, axis);
  if (peers.length < 2) return [];

  // Exclude any peer overlapping the moving rect along the primary axis
  const nonOverlapping = peers.filter(
    (p) => p.bounds.max <= m.min + SNAP_EPSILON || p.bounds.min >= m.max - SNAP_EPSILON
  );
  if (nonOverlapping.length < 2) return [];

  // Build ordered sequence including moving rect
  const items = [
    ...nonOverlapping.map((p) => ({
      id: p.rect.id,
      isMoving: false,
      bounds: p.bounds,
    })),
    { id: rect.id, isMoving: true, bounds: m },
  ].sort((a, b) => a.bounds.min - b.bounds.min || a.bounds.max - b.bounds.max);

  // Build non-overlapping chain around the moving item
  const movingIdx = items.findIndex((it) => it.isMoving);
  if (movingIdx === -1) return [];

  // Walk left from movingIdx picking strictly separated neighbors
  const leftChain = [];
  let cursorMin = items[movingIdx].bounds.min;
  for (let i = movingIdx - 1; i >= 0; i -= 1) {
    if (items[i].bounds.max <= cursorMin + SNAP_EPSILON) {
      leftChain.unshift(items[i]);
      cursorMin = items[i].bounds.min;
    }
  }

  // Walk right from movingIdx picking strictly separated neighbors
  const rightChain = [];
  let cursorMax = items[movingIdx].bounds.max;
  for (let i = movingIdx + 1; i < items.length; i += 1) {
    if (items[i].bounds.min >= cursorMax - SNAP_EPSILON) {
      rightChain.push(items[i]);
      cursorMax = items[i].bounds.max;
    }
  }

  const chain = [...leftChain, items[movingIdx], ...rightChain];
  if (chain.length < 3) return [];

  const mChainIdx = leftChain.length;
  const gaps = [];
  for (let i = 0; i < chain.length - 1; i += 1) {
    const a = chain[i];
    const b = chain[i + 1];
    const dist = b.bounds.min - a.bounds.max;
    const ov = getPerpOverlap(a.bounds, b.bounds);
    const cross = ov.overlaps ? ov.mid : (a.bounds.perpCenter + b.bounds.perpCenter) / 2;
    gaps.push({
      index: i,
      start: roundMetric(a.bounds.max),
      end: roundMetric(b.bounds.min),
      dist: roundMetric(dist),
      cross: roundMetric(cross),
      touchesMoving: i === mChainIdx - 1 || i === mChainIdx,
    });
  }

  // Check gaps adjacent to the moving box and find matching contiguous chains
  const guides = [];
  const emittedGapKeys = new Set();

  const tryEmitForGap = (anchorGapIdx) => {
    if (anchorGapIdx < 0 || anchorGapIdx >= gaps.length) return;
    const targetGap = gaps[anchorGapIdx];
    if (targetGap.dist < MIN_SPACING_GAP) return;

    // Expand left and right to include all contiguous matching gaps
    let lo = anchorGapIdx;
    while (
      lo > 0 &&
      Math.abs(gaps[lo - 1].dist - targetGap.dist) <= SPACING_MATCH_TOLERANCE &&
      gaps[lo - 1].dist >= MIN_SPACING_GAP
    ) {
      lo -= 1;
    }
    let hi = anchorGapIdx;
    while (
      hi < gaps.length - 1 &&
      Math.abs(gaps[hi + 1].dist - targetGap.dist) <= SPACING_MATCH_TOLERANCE &&
      gaps[hi + 1].dist >= MIN_SPACING_GAP
    ) {
      hi += 1;
    }

    if (hi - lo + 1 >= 2) {
      const key = `${lo}:${hi}`;
      if (emittedGapKeys.has(key)) return;
      emittedGapKeys.add(key);

      const segments = [];
      for (let k = lo; k <= hi; k += 1) {
        segments.push({
          start: gaps[k].start,
          end: gaps[k].end,
          cross: gaps[k].cross,
        });
      }
      guides.push({
        kind: 'spacing',
        axis,
        gap: roundMetric(targetGap.dist),
        segments,
      });
    }
  };

  tryEmitForGap(mChainIdx - 1);
  tryEmitForGap(mChainIdx);

  return guides;
}

export function snapMoveRect(
  rawRect,
  otherRects = [],
  {
    snapGrid = true,
    snapGuides = true,
    gridSize = 20,
    threshold = DEFAULT_SNAP_THRESHOLD_PX,
    bypass = false,
  } = {}
) {
  if (bypass || (!snapGrid && !snapGuides)) {
    return {
      du: 0,
      dv: 0,
      rect: rawRect,
      guides: [],
      snappedU: false,
      snappedV: false,
    };
  }

  let du = 0;
  let dv = 0;
  let snappedU = false;
  let snappedV = false;

  const solveAxis = (axis, minVal) => {
    if (snapGuides && otherRects.length > 0) {
      const align = findBestAlignmentDelta(rawRect, otherRects, axis, threshold);
      const spacing = findBestSpacingDelta(rawRect, otherRects, axis, threshold);

      if (align && spacing) {
        if (spacing.absDelta < align.absDelta - SNAP_EPSILON) {
          return { delta: spacing.delta, snapped: true };
        }
        return { delta: align.delta, snapped: true };
      }
      if (align) return { delta: align.delta, snapped: true };
      if (spacing) return { delta: spacing.delta, snapped: true };
    }

    if (snapGrid) {
      const snappedMin = snapValueToGrid(minVal, gridSize);
      return { delta: roundMetric(snappedMin - minVal), snapped: true };
    }

    return { delta: 0, snapped: false };
  };

  const resU = solveAxis('u', rawRect.minU);
  const resV = solveAxis('v', rawRect.minV);
  du = roundMetric(resU.delta);
  dv = roundMetric(resV.delta);
  snappedU = resU.snapped;
  snappedV = resV.snapped;

  const snappedRect = makeRectFromEdges(
    rawRect.id,
    roundMetric(rawRect.minU + du),
    roundMetric(rawRect.maxU + du),
    roundMetric(rawRect.minV + dv),
    roundMetric(rawRect.maxV + dv)
  );

  const guides = [];
  if (snapGuides && otherRects.length > 0) {
    guides.push(
      ...collectAlignmentGuides(snappedRect, otherRects, 'u'),
      ...collectAlignmentGuides(snappedRect, otherRects, 'v'),
      ...collectSpacingGuides(snappedRect, otherRects, 'u'),
      ...collectSpacingGuides(snappedRect, otherRects, 'v')
    );
  }

  return {
    du,
    dv,
    rect: snappedRect,
    guides,
    snappedU,
    snappedV,
  };
}

function findBestResizeEdgeDelta(rawRect, otherRects, axis, edgeSide, threshold) {
  const m = getAxisBounds(rawRect, axis);
  const edgeVal = edgeSide === 'min' ? m.min : m.max;
  let bestDelta = null;
  let bestAbs = threshold + SNAP_EPSILON;

  // 1. Alignment to other boxes' min/max edges
  for (const other of otherRects) {
    const o = getAxisBounds(other, axis);
    for (const targetVal of [o.min, o.max]) {
      const delta = targetVal - edgeVal;
      const absDelta = Math.abs(delta);
      if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
        bestAbs = absDelta;
        bestDelta = delta;
      }
    }
  }

  // 2. Equal-spacing gap match when resizing an edge toward a row/column peer
  const peers = getRowColumnPeers(rawRect, otherRects, axis);
  if (peers.length >= 2) {
    if (edgeSide === 'max') {
      const rightPeers = peers
        .filter((p) => p.bounds.min >= m.max - threshold - SNAP_EPSILON)
        .sort((a, b) => a.bounds.min - b.bounds.min);
      if (rightPeers.length >= 2) {
        const peerA = rightPeers[0];
        const peerB = rightPeers[1];
        const gapAB = peerB.bounds.min - peerA.bounds.max;
        if (gapAB >= MIN_SPACING_GAP) {
          const targetMax = peerA.bounds.min - gapAB;
          const delta = targetMax - edgeVal;
          const absDelta = Math.abs(delta);
          if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
            bestAbs = absDelta;
            bestDelta = delta;
          }
        }
      }
    } else {
      const leftPeers = peers
        .filter((p) => p.bounds.max <= m.min + threshold + SNAP_EPSILON)
        .sort((a, b) => a.bounds.max - b.bounds.max);
      if (leftPeers.length >= 2) {
        const peerB = leftPeers[leftPeers.length - 1];
        const peerA = leftPeers[leftPeers.length - 2];
        const gapAB = peerB.bounds.min - peerA.bounds.max;
        if (gapAB >= MIN_SPACING_GAP) {
          const targetMin = peerB.bounds.max + gapAB;
          const delta = targetMin - edgeVal;
          const absDelta = Math.abs(delta);
          if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
            bestAbs = absDelta;
            bestDelta = delta;
          }
        }
      }
    }
  }

  return bestDelta === null ? null : { delta: bestDelta, absDelta: bestAbs };
}

export function snapResizeRect(
  rawEdges,
  activeEdges,
  otherRects = [],
  {
    id = '__resize__',
    minWidth = BOX_MIN_WIDTH,
    minHeight = BOX_MIN_HEIGHT,
    snapGrid = true,
    snapGuides = true,
    gridSize = 20,
    threshold = DEFAULT_SNAP_THRESHOLD_PX,
    bypass = false,
  } = {}
) {
  let { minU, maxU, minV, maxV } = rawEdges;
  const rawRect = makeRectFromEdges(id, minU, maxU, minV, maxV);

  if (!bypass && (snapGrid || snapGuides)) {
    const snapEdge = (axis, side, val) => {
      if (snapGuides && otherRects.length > 0) {
        const guideMatch = findBestResizeEdgeDelta(rawRect, otherRects, axis, side, threshold);
        if (guideMatch) {
          return roundMetric(val + guideMatch.delta);
        }
      }
      if (snapGrid) {
        return snapValueToGrid(val, gridSize);
      }
      return roundMetric(val);
    };

    if (activeEdges.minU) {
      minU = Math.min(snapEdge('u', 'min', minU), maxU - minWidth);
    }
    if (activeEdges.maxU) {
      maxU = Math.max(snapEdge('u', 'max', maxU), minU + minWidth);
    }
    if (activeEdges.minV) {
      minV = Math.min(snapEdge('v', 'min', minV), maxV - minHeight);
    }
    if (activeEdges.maxV) {
      maxV = Math.max(snapEdge('v', 'max', maxV), minV + minHeight);
    }
  }

  minU = roundMetric(minU);
  maxU = roundMetric(maxU);
  minV = roundMetric(minV);
  maxV = roundMetric(maxV);
  const snappedRect = makeRectFromEdges(id, minU, maxU, minV, maxV);

  const guides = [];
  if (!bypass && snapGuides && otherRects.length > 0) {
    const allowedU = [];
    if (activeEdges.minU) allowedU.push('min');
    if (activeEdges.maxU) allowedU.push('max');
    const allowedV = [];
    if (activeEdges.minV) allowedV.push('min');
    if (activeEdges.maxV) allowedV.push('max');

    if (allowedU.length > 0) {
      guides.push(...collectAlignmentGuides(snappedRect, otherRects, 'u', allowedU));
      guides.push(...collectSpacingGuides(snappedRect, otherRects, 'u'));
    }
    if (allowedV.length > 0) {
      guides.push(...collectAlignmentGuides(snappedRect, otherRects, 'v', allowedV));
      guides.push(...collectSpacingGuides(snappedRect, otherRects, 'v'));
    }
  }

  return {
    ...snappedRect,
    guides,
  };
}

/**
 * 1D depth/normal-axis snapping for 3D depth dragging.
 * otherIntervals: Array<{ id, center, size }>
 */
export function snapDepth1D(
  rawCenter,
  size,
  otherIntervals = [],
  {
    snapGrid = true,
    snapGuides = true,
    gridSize = 20,
    threshold = DEFAULT_SNAP_THRESHOLD_PX,
    bypass = false,
  } = {}
) {
  if (bypass || (!snapGrid && !snapGuides)) {
    return {
      value: roundMetric(rawCenter),
      delta: 0,
      snapped: false,
      guides: [],
    };
  }

  let bestDelta = null;
  let bestAbs = threshold + SNAP_EPSILON;
  const half = size / 2;
  const rawMin = rawCenter - half;
  const rawMax = rawCenter + half;

  if (snapGuides && otherIntervals.length > 0) {
    // 1. Align center-to-center or face-to-face with other boxes along normal axis
    for (const other of otherIntervals) {
      const oHalf = other.size / 2;
      const candidates = [
        other.center - rawCenter,
        other.center - oHalf - rawMin,
        other.center + oHalf - rawMax,
      ];
      for (const delta of candidates) {
        const absDelta = Math.abs(delta);
        if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
          bestAbs = absDelta;
          bestDelta = delta;
        }
      }
    }

    // 2. Equal depth-layer spacing between flanking or adjacent depth layers
    const uniqueCenters = [
      ...new Set(otherIntervals.map((o) => roundMetric(o.center))),
    ].sort((a, b) => a - b);

    if (uniqueCenters.length >= 2) {
      const leftC = uniqueCenters.filter((c) => c < rawCenter - MIN_SPACING_GAP);
      const rightC = uniqueCenters.filter((c) => c > rawCenter + MIN_SPACING_GAP);

      if (leftC.length > 0 && rightC.length > 0) {
        const mid = (leftC[leftC.length - 1] + rightC[0]) / 2;
        const delta = mid - rawCenter;
        const absDelta = Math.abs(delta);
        if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
          bestAbs = absDelta;
          bestDelta = delta;
        }
      }

      if (leftC.length >= 2) {
        const step = leftC[leftC.length - 1] - leftC[leftC.length - 2];
        const target = leftC[leftC.length - 1] + step;
        const delta = target - rawCenter;
        const absDelta = Math.abs(delta);
        if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
          bestAbs = absDelta;
          bestDelta = delta;
        }
      }

      if (rightC.length >= 2) {
        const step = rightC[1] - rightC[0];
        const target = rightC[0] - step;
        const delta = target - rawCenter;
        const absDelta = Math.abs(delta);
        if (absDelta <= threshold + SNAP_EPSILON && absDelta < bestAbs - SNAP_EPSILON) {
          bestAbs = absDelta;
          bestDelta = delta;
        }
      }
    }
  }

  let value = roundMetric(rawCenter);
  let snapped = false;

  if (bestDelta !== null) {
    value = roundMetric(rawCenter + bestDelta);
    snapped = true;
  } else if (snapGrid) {
    value = snapValueToGrid(rawCenter, gridSize);
    snapped = true;
  }

  const guides = [];
  if (snapGuides && otherIntervals.length > 0) {
    const alignedIds = otherIntervals
      .filter((o) => Math.abs(o.center - value) <= SNAP_EPSILON * 10)
      .map((o) => o.id);
    if (alignedIds.length > 0) {
      guides.push({
        kind: 'depth-alignment',
        value,
        targetIds: alignedIds,
      });
    }
  }

  return {
    value,
    delta: roundMetric(value - rawCenter),
    snapped,
    guides,
  };
}
