import {
  BOX_MIN_HEIGHT,
  BOX_MIN_WIDTH,
  DEFAULT_SNAP,
  get2DPosition,
  normalizeZero,
  set2DPosition,
} from '../core/model.js';
import { computeAllConnectors2D } from '../core/connectors.js';
import {
  DEFAULT_SNAP_THRESHOLD_PX,
  getBoxRect2D,
  getGroupBounds,
  makeRect,
  snapMoveRect,
  snapResizeRect,
} from '../core/snapping.js';
import { TextEditOverlay } from './TextEditOverlay.js';

const SVG_NS = 'http://www.w3.org/2000/svg';
const MIN_ZOOM = 0.1;
const MAX_ZOOM = 4.0;
const RESIZE_DIRS = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'];

function clamp(val, min, max) {
  return Math.max(min, Math.min(max, val));
}

function sanitizeColorKey(color) {
  return String(color || '#1a1a1a').replace(/[^a-zA-Z0-9_-]/g, '_');
}

function createSvgEl(tag, attrs = {}) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== undefined && v !== null) {
      el.setAttribute(k, String(v));
    }
  }
  return el;
}

function buildShapeSvg(box) {
  const w = Math.max(BOX_MIN_WIDTH, box.width);
  const h = Math.max(BOX_MIN_HEIGHT, box.height);
  const fill = box.fillColor === 'transparent' ? 'none' : box.fillColor || '#ffffff';
  const border = box.borderColor === 'transparent' ? 'none' : box.borderColor || '#1a1a1a';

  const svg = createSvgEl('svg', {
    class: 'box-node-svg',
    viewBox: `0 0 ${w} ${h}`,
    preserveAspectRatio: 'none',
    'aria-hidden': 'true',
  });

  switch (box.shape) {
    case 'rect': {
      svg.appendChild(
        createSvgEl('rect', {
          x: 1,
          y: 1,
          width: Math.max(1, w - 2),
          height: Math.max(1, h - 2),
          rx: 0,
          ry: 0,
          fill,
          stroke: border,
          'stroke-width': 1.75,
        }),
      );
      break;
    }
    case 'circle': {
      svg.appendChild(
        createSvgEl('ellipse', {
          cx: w / 2,
          cy: h / 2,
          rx: Math.max(1, w / 2 - 1),
          ry: Math.max(1, h / 2 - 1),
          fill,
          stroke: border,
          'stroke-width': 1.75,
        }),
      );
      break;
    }
    case 'diamond': {
      const pts = `${w / 2},1 ${w - 1},${h / 2} ${w / 2},${h - 1} 1,${h / 2}`;
      svg.appendChild(
        createSvgEl('polygon', {
          points: pts,
          fill,
          stroke: border,
          'stroke-width': 1.75,
          'stroke-linejoin': 'round',
        }),
      );
      break;
    }
    case 'hexagon': {
      const x1 = (w * 0.2).toFixed(2);
      const x2 = (w * 0.8).toFixed(2);
      const pts = `${x1},1 ${x2},1 ${w - 1},${h / 2} ${x2},${h - 1} ${x1},${h - 1} 1,${h / 2}`;
      svg.appendChild(
        createSvgEl('polygon', {
          points: pts,
          fill,
          stroke: border,
          'stroke-width': 1.75,
          'stroke-linejoin': 'round',
        }),
      );
      break;
    }
    case 'pentagon': {
      const tip = Math.min(28, w * 0.22);
      const xBody = (w - tip).toFixed(2);
      const pts = `1,1 ${xBody},1 ${w - 1},${h / 2} ${xBody},${h - 1} 1,${h - 1}`;
      svg.appendChild(
        createSvgEl('polygon', {
          points: pts,
          fill,
          stroke: border,
          'stroke-width': 1.75,
          'stroke-linejoin': 'round',
        }),
      );
      break;
    }
    case 'cylinder': {
      const ry = Math.min(13, h * 0.16);
      const rx = Math.max(1, w / 2 - 1);
      const bodyD = `M 1 ${ry} L 1 ${h - ry} A ${rx} ${ry} 0 0 0 ${w - 1} ${h - ry} L ${w - 1} ${ry} Z`;
      svg.appendChild(
        createSvgEl('path', {
          d: bodyD,
          fill,
          stroke: border,
          'stroke-width': 1.75,
          'stroke-linejoin': 'round',
        }),
      );
      svg.appendChild(
        createSvgEl('ellipse', {
          cx: w / 2,
          cy: ry,
          rx,
          ry,
          fill,
          stroke: border,
          'stroke-width': 1.75,
        }),
      );
      break;
    }
    case 'sticky': {
      const fold = Math.min(14, Math.min(w, h) * 0.22);
      svg.appendChild(
        createSvgEl('rect', {
          x: 1,
          y: 1,
          width: Math.max(1, w - 2),
          height: Math.max(1, h - 2),
          rx: 3,
          ry: 3,
          fill,
          stroke: border,
          'stroke-width': 1.5,
        }),
      );
      svg.appendChild(
        createSvgEl('path', {
          d: `M ${w - fold - 1} ${h - 1} L ${w - 1} ${h - fold - 1} L ${w - fold - 1} ${h - fold - 1} Z`,
          fill: 'rgba(15, 23, 42, 0.12)',
          stroke: border,
          'stroke-width': 1,
          'stroke-linejoin': 'round',
        }),
      );
      break;
    }
    case 'text': {
      svg.appendChild(
        createSvgEl('rect', {
          x: 1,
          y: 1,
          width: Math.max(1, w - 2),
          height: Math.max(1, h - 2),
          rx: 4,
          ry: 4,
          fill,
          stroke: border,
          'stroke-width': 1.5,
        }),
      );
      break;
    }
    case 'rounded':
    default: {
      svg.appendChild(
        createSvgEl('rect', {
          x: 1,
          y: 1,
          width: Math.max(1, w - 2),
          height: Math.max(1, h - 2),
          rx: 12,
          ry: 12,
          fill,
          stroke: border,
          'stroke-width': 1.75,
        }),
      );
      break;
    }
  }

  return svg;
}

export class Canvas2D {
  constructor(containerEl, callbacks = {}) {
    if (!containerEl) {
      throw new Error('Canvas2D requires a container element.');
    }
    this.containerEl = containerEl;
    this.callbacks = callbacks;

    this.doc = null;
    this.uiState = {
      selectedBoxIds: [],
      selectedConnectorId: null,
      activeTool: 'select',
      connectSourceId: null,
      collidingBoxIds: [],
      editingBoxId: null,
    };

    this.viewport = {
      panX: 0,
      panY: 0,
      zoom: 1,
    };
    this._viewportInitialized = false;
    this._spacePressed = false;
    this._interaction = null;
    this._activeGuides = [];
    this._lastGridSize = DEFAULT_SNAP.gridSize;
    this._destroyed = false;

    this._buildDom();
    this._bindEvents();
    this._initViewportCenter();
    this._applyViewportTransform();

    this.callbacks.onModeReady?.({ mode: '2d' });
  }

  _buildDom() {
    this.containerEl.innerHTML = '';
    if (!this.containerEl.hasAttribute('tabindex')) {
      this.containerEl.setAttribute('tabindex', '0');
    }

    this.svgEl = createSvgEl('svg', { class: 'canvas2d-svg-layer' });
    this.defsEl = createSvgEl('defs');
    this.svgWorld = createSvgEl('g', { class: 'canvas2d-svg-world' });
    this.connectorsLayer = createSvgEl('g', { class: 'connectors-layer' });
    this.connectPreviewPath = createSvgEl('path', {
      class: 'connect-preview-line',
      hidden: 'hidden',
    });
    this.connectPreviewPath.hidden = true;

    this.svgWorld.appendChild(this.connectorsLayer);
    this.svgWorld.appendChild(this.connectPreviewPath);
    this.svgEl.appendChild(this.defsEl);
    this.svgEl.appendChild(this.svgWorld);

    this.htmlLayer = document.createElement('div');
    this.htmlLayer.className = 'canvas2d-html-layer';

    this.guidesSvgEl = createSvgEl('svg', {
      class: 'canvas2d-guides-svg',
      'data-testid': 'canvas2d-guides',
      'aria-hidden': 'true',
    });
    this.guidesLayer = createSvgEl('g', { class: 'guides-layer' });
    this.guidesSvgEl.appendChild(this.guidesLayer);

    this.containerEl.appendChild(this.svgEl);
    this.containerEl.appendChild(this.htmlLayer);
    this.containerEl.appendChild(this.guidesSvgEl);

    this.textOverlay = new TextEditOverlay(this.containerEl, {
      onCommit: (boxId, newText) => {
        if (boxId) {
          this.callbacks.onEditText?.(boxId, newText, { editing: false });
        }
      },
    });
  }

  _initViewportCenter() {
    const rect = this.containerEl.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0) {
      this.viewport.panX = rect.width / 2;
      this.viewport.panY = rect.height / 2;
      this._viewportInitialized = true;
    } else {
      this.viewport.panX = 480;
      this.viewport.panY = 360;
    }
  }

  _bindEvents() {
    this._onPointerDown = this._handlePointerDown.bind(this);
    this._onPointerMove = this._handlePointerMove.bind(this);
    this._onPointerUp = this._handlePointerUp.bind(this);
    this._onWheel = this._handleWheel.bind(this);
    this._onDblClick = this._handleDblClick.bind(this);
    this._onKeyDown = this._handleKeyDown.bind(this);
    this._onKeyUp = this._handleKeyUp.bind(this);
    this._onWindowBlur = () => {
      if (this._spacePressed) {
        this._spacePressed = false;
        this.containerEl.classList.remove('is-space-pressed');
      }
    };
    this._onAuxClick = (e) => {
      if (e.button === 1) e.preventDefault();
    };

    this.containerEl.addEventListener('pointerdown', this._onPointerDown);
    this.containerEl.addEventListener('wheel', this._onWheel, { passive: false });
    this.containerEl.addEventListener('dblclick', this._onDblClick);
    this.containerEl.addEventListener('auxclick', this._onAuxClick);

    window.addEventListener('pointermove', this._onPointerMove);
    window.addEventListener('pointerup', this._onPointerUp);
    window.addEventListener('pointercancel', this._onPointerUp);
    window.addEventListener('keydown', this._onKeyDown);
    window.addEventListener('keyup', this._onKeyUp);
    window.addEventListener('blur', this._onWindowBlur);

    if (typeof ResizeObserver !== 'undefined') {
      this._resizeObserver = new ResizeObserver((entries) => {
        for (const entry of entries) {
          const { width, height } = entry.contentRect;
          if (!this._viewportInitialized && width > 0 && height > 0) {
            this.viewport.panX = width / 2;
            this.viewport.panY = height / 2;
            this._viewportInitialized = true;
            this._applyViewportTransform();
          }
        }
      });
      this._resizeObserver.observe(this.containerEl);
    }
  }

  clientToLocal(clientX, clientY) {
    const rect = this.containerEl.getBoundingClientRect();
    return {
      sx: clientX - rect.left,
      sy: clientY - rect.top,
    };
  }

  screenToWorld(sx, sy) {
    return {
      u: (sx - this.viewport.panX) / this.viewport.zoom,
      v: (sy - this.viewport.panY) / this.viewport.zoom,
    };
  }

  worldToScreen(u, v) {
    return {
      sx: u * this.viewport.zoom + this.viewport.panX,
      sy: v * this.viewport.zoom + this.viewport.panY,
    };
  }

  _applyViewportTransform() {
    const { panX, panY, zoom } = this.viewport;
    this.svgWorld.setAttribute('transform', `translate(${panX}, ${panY}) scale(${zoom})`);
    this.htmlLayer.style.transform = `translate(${panX}px, ${panY}px) scale(${zoom})`;
    this._updateGridBackground();
    this._renderGuides();
    this._syncTextOverlayPosition();
  }

  _getSnapSettings() {
    const s = this.doc?.snap;
    return {
      grid: s ? s.grid !== false : DEFAULT_SNAP.grid,
      guides: s ? s.guides !== false : DEFAULT_SNAP.guides,
      gridSize: Number.isFinite(s?.gridSize) && s.gridSize > 0 ? s.gridSize : DEFAULT_SNAP.gridSize,
    };
  }

  _updateGridBackground() {
    const { panX, panY, zoom } = this.viewport;
    const baseStep = this._getSnapSettings().gridSize;
    this._lastGridSize = baseStep;
    let minorStep = baseStep;
    while (minorStep * zoom < 10) {
      minorStep *= 2;
    }
    const minorPx = Math.max(8, minorStep * zoom);
    const majorPx = minorPx * 5;

    this.containerEl.style.backgroundImage = [
      'linear-gradient(to right, rgba(148, 163, 184, 0.24) 1px, transparent 1px)',
      'linear-gradient(to bottom, rgba(148, 163, 184, 0.24) 1px, transparent 1px)',
      'linear-gradient(to right, rgba(148, 163, 184, 0.11) 1px, transparent 1px)',
      'linear-gradient(to bottom, rgba(148, 163, 184, 0.11) 1px, transparent 1px)',
    ].join(', ');
    this.containerEl.style.backgroundSize = [
      `${majorPx}px ${majorPx}px`,
      `${majorPx}px ${majorPx}px`,
      `${minorPx}px ${minorPx}px`,
      `${minorPx}px ${minorPx}px`,
    ].join(', ');
    this.containerEl.style.backgroundPosition = `${panX}px ${panY}px`;
  }

  _clearGuides() {
    if (this._activeGuides.length === 0 && (!this.guidesLayer || this.guidesLayer.childNodes.length === 0)) {
      return;
    }
    this._activeGuides = [];
    if (this.guidesLayer) {
      this.guidesLayer.innerHTML = '';
    }
  }

  _renderGuides() {
    if (!this.guidesLayer) return;
    this.guidesLayer.innerHTML = '';
    if (!this._activeGuides || this._activeGuides.length === 0) return;

    const tick = 4;
    const cap = 5;

    for (const g of this._activeGuides) {
      if (g.kind === 'alignment') {
        const isVertical = g.axis === 'u';
        const p1 = isVertical
          ? this.worldToScreen(g.value, g.start)
          : this.worldToScreen(g.start, g.value);
        const p2 = isVertical
          ? this.worldToScreen(g.value, g.end)
          : this.worldToScreen(g.end, g.value);

        const group = createSvgEl('g', {
          class: `smart-guide smart-guide-${isVertical ? 'v' : 'h'}`,
          'data-guide-kind': 'alignment',
          'data-guide-axis': g.axis,
          'data-guide-value': String(g.value),
        });

        const lineAttrs = {
          class: `smart-guide-line${g.anchorType === 'center' ? ' is-center' : ''}`,
          x1: p1.sx.toFixed(1),
          y1: p1.sy.toFixed(1),
          x2: p2.sx.toFixed(1),
          y2: p2.sy.toFixed(1),
          'stroke-width': '1',
        };
        if (g.anchorType === 'center') {
          lineAttrs['stroke-dasharray'] = '4 3';
        }
        group.appendChild(createSvgEl('line', lineAttrs));

        // End cross ticks
        for (const pt of [p1, p2]) {
          group.appendChild(
            createSvgEl('line', {
              class: 'smart-guide-tick',
              x1: (pt.sx - tick).toFixed(1),
              y1: (pt.sy - tick).toFixed(1),
              x2: (pt.sx + tick).toFixed(1),
              y2: (pt.sy + tick).toFixed(1),
              'stroke-width': '1',
            })
          );
          group.appendChild(
            createSvgEl('line', {
              class: 'smart-guide-tick',
              x1: (pt.sx - tick).toFixed(1),
              y1: (pt.sy + tick).toFixed(1),
              x2: (pt.sx + tick).toFixed(1),
              y2: (pt.sy - tick).toFixed(1),
              'stroke-width': '1',
            })
          );
        }

        this.guidesLayer.appendChild(group);
      } else if (g.kind === 'spacing') {
        const isHorizontal = g.axis === 'u';
        const label = `${Math.round(g.gap)} px`;

        const group = createSvgEl('g', {
          class: 'spacing-guide',
          'data-guide-kind': 'spacing',
          'data-guide-axis': g.axis,
          'data-guide-gap': String(Math.round(g.gap)),
        });

        for (const seg of g.segments || []) {
          const p1 = isHorizontal
            ? this.worldToScreen(seg.start, seg.cross)
            : this.worldToScreen(seg.cross, seg.start);
          const p2 = isHorizontal
            ? this.worldToScreen(seg.end, seg.cross)
            : this.worldToScreen(seg.cross, seg.end);

          group.appendChild(
            createSvgEl('line', {
              class: 'spacing-guide-line',
              x1: p1.sx.toFixed(1),
              y1: p1.sy.toFixed(1),
              x2: p2.sx.toFixed(1),
              y2: p2.sy.toFixed(1),
              'stroke-width': '1.25',
            })
          );

          if (isHorizontal) {
            for (const pt of [p1, p2]) {
              group.appendChild(
                createSvgEl('line', {
                  class: 'spacing-guide-cap',
                  x1: pt.sx.toFixed(1),
                  y1: (pt.sy - cap).toFixed(1),
                  x2: pt.sx.toFixed(1),
                  y2: (pt.sy + cap).toFixed(1),
                  'stroke-width': '1.25',
                })
              );
            }
          } else {
            for (const pt of [p1, p2]) {
              group.appendChild(
                createSvgEl('line', {
                  class: 'spacing-guide-cap',
                  x1: (pt.sx - cap).toFixed(1),
                  y1: pt.sy.toFixed(1),
                  x2: (pt.sx + cap).toFixed(1),
                  y2: pt.sy.toFixed(1),
                  'stroke-width': '1.25',
                })
              );
            }
          }

          const midX = (p1.sx + p2.sx) / 2;
          const midY = (p1.sy + p2.sy) / 2;
          const badgeW = Math.max(30, label.length * 6.2 + 10);
          const badgeH = 17;

          group.appendChild(
            createSvgEl('rect', {
              class: 'spacing-guide-badge-bg',
              x: (midX - badgeW / 2).toFixed(1),
              y: (midY - badgeH / 2).toFixed(1),
              width: badgeW.toFixed(1),
              height: String(badgeH),
              rx: '4',
              ry: '4',
              'stroke-width': '1',
            })
          );

          const textEl = createSvgEl('text', {
            class: 'spacing-guide-badge-text',
            x: midX.toFixed(1),
            y: midY.toFixed(1),
            'font-size': '10.5',
            'text-anchor': 'middle',
            'dominant-baseline': 'central',
          });
          textEl.textContent = label;
          group.appendChild(textEl);
        }

        this.guidesLayer.appendChild(group);
      }
    }
  }

  _syncTextOverlayPosition() {
    if (!this.textOverlay.isOpen() || !this.doc) return;
    const boxId = this.textOverlay.getBoxId();
    const box = this.doc.boxes[boxId];
    if (!box || this.uiState?.editingBoxId !== boxId) {
      this.textOverlay.closeWithoutCommit();
      return;
    }
    const rect = this._getBoxScreenRect(box);
    this.textOverlay.updatePosition(box, rect, this.viewport.zoom);
  }

  cancelTextEdit() {
    this.textOverlay?.closeWithoutCommit();
  }

  _getBoxScreenRect(box) {
    const plane = this.doc?.activePlane || 'xy';
    const { u, v } = get2DPosition(box, plane);
    const topLeft = this.worldToScreen(u - box.width / 2, v - box.height / 2);
    return {
      left: topLeft.sx,
      top: topLeft.sy,
      width: box.width * this.viewport.zoom,
      height: box.height * this.viewport.zoom,
    };
  }

  openTextEditor(boxId) {
    if (!this.doc || !this.doc.boxes[boxId]) return;
    const box = this.doc.boxes[boxId];
    const rect = this._getBoxScreenRect(box);
    this.textOverlay.open(box, rect, this.viewport.zoom);
    this.callbacks.onEditText?.(boxId, null, { editing: true });
  }

  render(doc, uiState = {}) {
    if (this._destroyed || !doc) return;
    this.doc = doc;
    this.uiState = {
      selectedBoxIds: uiState.selectedBoxIds || [],
      selectedConnectorId: uiState.selectedConnectorId || null,
      activeTool: uiState.activeTool || 'select',
      connectSourceId: uiState.connectSourceId || null,
      collidingBoxIds: uiState.collidingBoxIds || [],
      editingBoxId: uiState.editingBoxId || null,
    };

    this.containerEl.classList.toggle('is-tool-select', this.uiState.activeTool === 'select');
    this.containerEl.classList.toggle('is-tool-add-box', this.uiState.activeTool === 'add-box');
    this.containerEl.classList.toggle('is-tool-connect', this.uiState.activeTool === 'connect');

    if (!this.uiState.connectSourceId) {
      this.connectPreviewPath.hidden = true;
      this.connectPreviewPath.setAttribute('hidden', 'hidden');
    }

    if (this._getSnapSettings().gridSize !== this._lastGridSize) {
      this._updateGridBackground();
    }

    if (!this._interaction || (this._interaction.type !== 'drag-box' && this._interaction.type !== 'resize-box')) {
      this._clearGuides();
    }

    this._renderConnectors();
    this._renderBoxes();
    this._syncTextOverlayPosition();
  }

  _ensureArrowMarkers(colors) {
    this.defsEl.innerHTML = '';
    for (const color of colors) {
      const key = sanitizeColorKey(color);

      const endMarker = createSvgEl('marker', {
        id: `arrow-end-${key}`,
        viewBox: '0 0 10 10',
        refX: '9',
        refY: '5',
        markerWidth: '7',
        markerHeight: '7',
        orient: 'auto',
      });
      endMarker.appendChild(createSvgEl('path', { d: 'M 0 1 L 10 5 L 0 9 z', fill: color }));
      this.defsEl.appendChild(endMarker);

      const startMarker = createSvgEl('marker', {
        id: `arrow-start-${key}`,
        viewBox: '0 0 10 10',
        refX: '1',
        refY: '5',
        markerWidth: '7',
        markerHeight: '7',
        orient: 'auto-start-reverse',
      });
      startMarker.appendChild(createSvgEl('path', { d: 'M 0 1 L 10 5 L 0 9 z', fill: color }));
      this.defsEl.appendChild(startMarker);
    }
  }

  _renderConnectors() {
    this.connectorsLayer.innerHTML = '';
    const plane = this.doc.activePlane || 'xy';
    const geometries = computeAllConnectors2D(this.doc, plane);
    const connectors = Object.values(this.doc.connectors);

    const markerColors = new Set(['#2563eb']);
    for (const conn of connectors) {
      markerColors.add(conn.color || '#1a1a1a');
    }
    this._ensureArrowMarkers(markerColors);

    for (const conn of connectors) {
      const geom = geometries[conn.id];
      if (!geom || !geom.points || geom.points.length < 2) continue;

      const isSelected = this.uiState.selectedConnectorId === conn.id;
      const strokeColor = isSelected ? '#2563eb' : conn.color || '#1a1a1a';
      const colorKey = sanitizeColorKey(strokeColor);

      const d = geom.points
        .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${normalizeZero(pt.x)} ${normalizeZero(pt.y)}`)
        .join(' ');

      const group = createSvgEl('g', {
        'data-connector-id': conn.id,
        class: `connector-group${isSelected ? ' is-selected' : ''}`,
      });

      const visibleAttrs = {
        class: 'connector-path',
        d,
        fill: 'none',
        stroke: strokeColor,
        'stroke-width': isSelected ? '2.75' : '1.75',
        'stroke-linejoin': 'round',
        'stroke-linecap': conn.style === 'dotted' ? 'round' : 'butt',
      };
      if (conn.style === 'dashed') {
        visibleAttrs['stroke-dasharray'] = '7 5';
      } else if (conn.style === 'dotted') {
        visibleAttrs['stroke-dasharray'] = '2.5 4.5';
      }
      if (conn.arrow === 'end' || conn.arrow === 'both') {
        visibleAttrs['marker-end'] = `url(#arrow-end-${colorKey})`;
      }
      if (conn.arrow === 'both') {
        visibleAttrs['marker-start'] = `url(#arrow-start-${colorKey})`;
      }

      // First child MUST be the visible <path> for SVG geometry inspection
      group.appendChild(createSvgEl('path', visibleAttrs));

      // Second child: wide transparent stroke hit target
      group.appendChild(
        createSvgEl('path', {
          class: 'connector-hit',
          d,
          fill: 'none',
          stroke: 'transparent',
          'stroke-width': '14',
        }),
      );

      // Non-interactive bounding-box pad so strictly horizontal/vertical
      // unlabelled connectors retain a >=14x14 SVG bbox for visibility checks.
      let minX = Infinity;
      let maxX = -Infinity;
      let minY = Infinity;
      let maxY = -Infinity;
      for (const pt of geom.points) {
        if (pt.x < minX) minX = pt.x;
        if (pt.x > maxX) maxX = pt.x;
        if (pt.y < minY) minY = pt.y;
        if (pt.y > maxY) maxY = pt.y;
      }
      group.appendChild(
        createSvgEl('rect', {
          class: 'connector-bbox-pad',
          x: normalizeZero(minX - 7),
          y: normalizeZero(minY - 7),
          width: normalizeZero(Math.max(14, maxX - minX + 14)),
          height: normalizeZero(Math.max(14, maxY - minY + 14)),
          fill: 'transparent',
          stroke: 'none',
          'pointer-events': 'none',
        }),
      );

      if (conn.label && conn.label.length > 0) {
        const lx = normalizeZero(geom.labelPosition.x);
        const ly = normalizeZero(geom.labelPosition.y);
        const labelGroup = createSvgEl('g', {
          class: 'connector-label',
          transform: `translate(${lx}, ${ly})`,
        });
        const approxW = Math.max(26, conn.label.length * 7.2 + 12);
        labelGroup.appendChild(
          createSvgEl('rect', {
            x: -approxW / 2,
            y: -11,
            width: approxW,
            height: 22,
            rx: 4,
            ry: 4,
            fill: '#ffffff',
            stroke: isSelected ? '#2563eb' : '#cbd5e1',
            'stroke-width': '1',
          }),
        );
        const textEl = createSvgEl('text', {
          class: 'connector-label-text',
          x: 0,
          y: 0,
          'text-anchor': 'middle',
          'dominant-baseline': 'central',
        });
        textEl.textContent = conn.label;
        labelGroup.appendChild(textEl);
        group.appendChild(labelGroup);
      }

      this.connectorsLayer.appendChild(group);
    }
  }

  _renderBoxes() {
    this.htmlLayer.innerHTML = '';
    const plane = this.doc.activePlane || 'xy';
    const selectedSet = new Set(this.uiState.selectedBoxIds);
    const collidingSet = new Set(this.uiState.collidingBoxIds);
    const singleSelectedId =
      this.uiState.selectedBoxIds.length === 1 ? this.uiState.selectedBoxIds[0] : null;

    for (const box of Object.values(this.doc.boxes)) {
      const { u, v } = get2DPosition(box, plane);
      const isSelected = selectedSet.has(box.id);
      const isConnectSource = this.uiState.connectSourceId === box.id;
      const isColliding = collidingSet.has(box.id);
      const isEditing = this.textOverlay.isOpen() && this.textOverlay.getBoxId() === box.id;

      const node = document.createElement('div');
      node.setAttribute('data-box-id', box.id);
      node.className = `box-node is-shape-${box.shape || 'rounded'}`;
      if (isSelected) node.classList.add('is-selected');
      if (isConnectSource) node.classList.add('is-connect-source');
      if (isColliding) node.classList.add('is-colliding');

      node.style.left = `${u - box.width / 2}px`;
      node.style.top = `${v - box.height / 2}px`;
      node.style.width = `${box.width}px`;
      node.style.height = `${box.height}px`;

      node.appendChild(buildShapeSvg(box));

      const content = document.createElement('div');
      content.className = 'box-node-content';
      content.style.color = box.textColor || '#1a1a1a';
      content.style.fontSize = `${box.fontSize || 14}px`;
      content.textContent = box.text;
      node.appendChild(content);

      if (singleSelectedId === box.id && !isEditing && this.uiState.activeTool === 'select') {
        for (const dir of RESIZE_DIRS) {
          const handle = document.createElement('div');
          handle.className = `resize-handle resize-handle-${dir}`;
          handle.setAttribute('data-resize-handle', dir);
          node.appendChild(handle);
        }
      }

      this.htmlLayer.appendChild(node);
    }
  }

  _updateConnectPreview(worldU, worldV) {
    const sourceId = this.uiState.connectSourceId;
    if (!sourceId || !this.doc || !this.doc.boxes[sourceId]) {
      this.connectPreviewPath.hidden = true;
      this.connectPreviewPath.setAttribute('hidden', 'hidden');
      return;
    }
    const src = this.doc.boxes[sourceId];
    const { u: su, v: sv } = get2DPosition(src, this.doc.activePlane || 'xy');
    this.connectPreviewPath.setAttribute('d', `M ${su} ${sv} L ${worldU} ${worldV}`);
    this.connectPreviewPath.hidden = false;
    this.connectPreviewPath.removeAttribute('hidden');
  }

  _handlePointerDown(e) {
    if (this._destroyed || !this.doc) return;
    if (e.target === this.textOverlay.textarea) return;

    // If inline editor is open and user clicked elsewhere, let blur/commit happen
    if (this.textOverlay.isOpen()) {
      this.textOverlay.commit();
    }

    // Move focus to the canvas viewport before selection callbacks so any
    // focused Inspector input blurs/commits cleanly to the old entity and
    // toolbar buttons do not retain focus and intercept Enter/Space.
    if (document.activeElement !== this.containerEl) {
      this.containerEl.focus({ preventScroll: true });
    }

    const local = this.clientToLocal(e.clientX, e.clientY);
    const world = this.screenToWorld(local.sx, local.sy);

    // Middle mouse or Space+Left always pans
    if (e.button === 1 || (e.button === 0 && this._spacePressed)) {
      e.preventDefault();
      this.containerEl.classList.add('is-panning');
      this._interaction = {
        type: 'pan',
        startClientX: e.clientX,
        startClientY: e.clientY,
        origPanX: this.viewport.panX,
        origPanY: this.viewport.panY,
        moved: false,
        clearOnUp: false,
      };
      return;
    }

    if (e.button !== 0) return;

    const handleEl = e.target.closest?.('[data-resize-handle]');
    if (handleEl && this.uiState.activeTool === 'select') {
      const boxEl = handleEl.closest('[data-box-id]');
      const boxId = boxEl?.getAttribute('data-box-id');
      const box = boxId ? this.doc.boxes[boxId] : null;
      if (box) {
        e.stopPropagation();
        e.preventDefault();
        const plane = this.doc.activePlane || 'xy';
        const { u, v } = get2DPosition(box, plane);
        this._interaction = {
          type: 'resize-box',
          boxId,
          dir: handleEl.getAttribute('data-resize-handle'),
          origBox: box,
          origU: u,
          origV: v,
          origW: box.width,
          origH: box.height,
          startClientX: e.clientX,
          startClientY: e.clientY,
          lastPatch: null,
          moved: false,
        };
      }
      return;
    }

    if (this.uiState.activeTool === 'add-box') {
      e.preventDefault();
      this.callbacks.onCreateBox?.({ u: world.u, v: world.v });
      return;
    }

    const boxEl = e.target.closest?.('[data-box-id]');
    if (this.uiState.activeTool === 'connect') {
      e.preventDefault();
      if (boxEl) {
        const clickedId = boxEl.getAttribute('data-box-id');
        if (!this.uiState.connectSourceId) {
          this.callbacks.onSelect?.({
            boxIds: [clickedId],
            connectorId: null,
            connectSourceId: clickedId,
          });
          this._interaction = {
            type: 'connect-drag',
            sourceId: clickedId,
            startClientX: e.clientX,
            startClientY: e.clientY,
            dragged: false,
          };
        } else {
          const sourceId = this.uiState.connectSourceId;
          this.callbacks.onCreateConnector?.(sourceId, clickedId);
        }
      } else if (this.uiState.connectSourceId) {
        this.callbacks.onSelect?.({
          boxIds: [],
          connectorId: null,
          connectSourceId: null,
        });
      }
      return;
    }

    // Select tool
    if (boxEl) {
      e.stopPropagation();
      const boxId = boxEl.getAttribute('data-box-id');
      if (!this.doc.boxes[boxId]) return;

      const plane = this.doc.activePlane || 'xy';
      let nextSelection = [...this.uiState.selectedBoxIds];
      let shouldDrag = true;
      let collapseOnUp = false;

      if (e.shiftKey) {
        if (nextSelection.includes(boxId)) {
          nextSelection = nextSelection.filter((id) => id !== boxId);
          shouldDrag = false;
        } else {
          nextSelection.push(boxId);
        }
        this.callbacks.onSelect?.({ boxIds: nextSelection, connectorId: null });
      } else if (!nextSelection.includes(boxId)) {
        nextSelection = [boxId];
        this.callbacks.onSelect?.({ boxIds: nextSelection, connectorId: null });
      } else if (nextSelection.length > 1) {
        collapseOnUp = true;
      }

      if (shouldDrag && nextSelection.length > 0) {
        const initialBoxes = {};
        for (const id of nextSelection) {
          const b = this.doc.boxes[id];
          if (b) {
            const { u, v } = get2DPosition(b, plane);
            initialBoxes[id] = { box: b, u, v };
          }
        }
        this._interaction = {
          type: 'drag-box',
          clickedId: boxId,
          initialBoxes,
          startClientX: e.clientX,
          startClientY: e.clientY,
          lastUpdates: null,
          moved: false,
          collapseOnUp,
        };
      }
      return;
    }

    const connEl = e.target.closest?.('[data-connector-id]');
    if (connEl) {
      e.stopPropagation();
      const connId = connEl.getAttribute('data-connector-id');
      this.callbacks.onSelect?.({ boxIds: [], connectorId: connId });
      return;
    }

    // Empty canvas drag -> pan; click without drag -> clear selection
    this.containerEl.classList.add('is-panning');
    this._interaction = {
      type: 'pan',
      startClientX: e.clientX,
      startClientY: e.clientY,
      origPanX: this.viewport.panX,
      origPanY: this.viewport.panY,
      moved: false,
      clearOnUp: true,
    };
  }

  _handlePointerMove(e) {
    if (this._destroyed || !this.doc) return;

    if (this.uiState.activeTool === 'connect' && this.uiState.connectSourceId && !this._interaction) {
      const local = this.clientToLocal(e.clientX, e.clientY);
      const world = this.screenToWorld(local.sx, local.sy);
      this._updateConnectPreview(world.u, world.v);
    }

    const act = this._interaction;
    if (!act) return;

    const dxScreen = e.clientX - act.startClientX;
    const dyScreen = e.clientY - act.startClientY;

    if (act.type === 'pan') {
      if (Math.hypot(dxScreen, dyScreen) > 2) {
        act.moved = true;
      }
      this.viewport.panX = act.origPanX + dxScreen;
      this.viewport.panY = act.origPanY + dyScreen;
      this._viewportInitialized = true;
      this._applyViewportTransform();
      return;
    }

    if (act.type === 'connect-drag') {
      if (Math.hypot(dxScreen, dyScreen) > 6) {
        act.dragged = true;
      }
      const local = this.clientToLocal(e.clientX, e.clientY);
      const world = this.screenToWorld(local.sx, local.sy);
      this._updateConnectPreview(world.u, world.v);
      return;
    }

    if (act.type === 'drag-box') {
      if (!act.moved && Math.hypot(dxScreen, dyScreen) <= 2) {
        return;
      }
      act.moved = true;
      act.lastClientX = e.clientX;
      act.lastClientY = e.clientY;
      this._applyDragBoxMove(act, e.clientX, e.clientY, e.altKey);
      return;
    }

    if (act.type === 'resize-box') {
      if (!act.moved && Math.hypot(dxScreen, dyScreen) <= 1) {
        return;
      }
      act.moved = true;
      act.lastClientX = e.clientX;
      act.lastClientY = e.clientY;
      this._applyResizeBoxMove(act, e.clientX, e.clientY, e.altKey);
    }
  }

  _applyDragBoxMove(act, clientX, clientY, altKey) {
    const dxScreen = clientX - act.startClientX;
    const dyScreen = clientY - act.startClientY;
    const rawDu = dxScreen / this.viewport.zoom;
    const rawDv = dyScreen / this.viewport.zoom;
    const plane = this.doc.activePlane || 'xy';

    const movingIds = new Set(Object.keys(act.initialBoxes));
    const movingRects = Object.entries(act.initialBoxes).map(([id, init]) =>
      makeRect(id, init.u + rawDu, init.v + rawDv, init.box.width, init.box.height)
    );
    const groupRect = getGroupBounds(movingRects);
    const otherRects = Object.values(this.doc.boxes)
      .filter((b) => !movingIds.has(b.id))
      .map((b) => getBoxRect2D(b, plane));

    const snap = this._getSnapSettings();
    const threshold = DEFAULT_SNAP_THRESHOLD_PX / this.viewport.zoom;
    const snapRes = snapMoveRect(groupRect, otherRects, {
      snapGrid: snap.grid,
      snapGuides: snap.guides,
      gridSize: snap.gridSize,
      threshold,
      bypass: Boolean(altKey),
    });

    const finalDu = rawDu + snapRes.du;
    const finalDv = rawDv + snapRes.dv;
    const updates = [];
    for (const [id, init] of Object.entries(act.initialBoxes)) {
      const movedBox = set2DPosition(init.box, init.u + finalDu, init.v + finalDv, plane);
      updates.push({ id, x: movedBox.x, y: movedBox.y, z: movedBox.z });
    }
    act.lastUpdates = updates;
    this._activeGuides = snapRes.guides;
    this._renderGuides();
    this.callbacks.onMoveBox?.(updates, { commit: false });
  }

  _applyResizeBoxMove(act, clientX, clientY, altKey) {
    const dxScreen = clientX - act.startClientX;
    const dyScreen = clientY - act.startClientY;
    const du = dxScreen / this.viewport.zoom;
    const dv = dyScreen / this.viewport.zoom;
    const plane = this.doc.activePlane || 'xy';

    let left = act.origU - act.origW / 2;
    let right = act.origU + act.origW / 2;
    let top = act.origV - act.origH / 2;
    let bottom = act.origV + act.origH / 2;

    const activeEdges = {
      minU: act.dir.includes('w'),
      maxU: act.dir.includes('e'),
      minV: act.dir.includes('n'),
      maxV: act.dir.includes('s'),
    };

    if (activeEdges.minU) {
      left = Math.min(left + du, right - BOX_MIN_WIDTH);
    }
    if (activeEdges.maxU) {
      right = Math.max(right + du, left + BOX_MIN_WIDTH);
    }
    if (activeEdges.minV) {
      top = Math.min(top + dv, bottom - BOX_MIN_HEIGHT);
    }
    if (activeEdges.maxV) {
      bottom = Math.max(bottom + dv, top + BOX_MIN_HEIGHT);
    }

    const otherRects = Object.values(this.doc.boxes)
      .filter((b) => b.id !== act.boxId)
      .map((b) => getBoxRect2D(b, plane));

    const snap = this._getSnapSettings();
    const threshold = DEFAULT_SNAP_THRESHOLD_PX / this.viewport.zoom;
    const snapRes = snapResizeRect(
      { minU: left, maxU: right, minV: top, maxV: bottom },
      activeEdges,
      otherRects,
      {
        id: act.boxId,
        minWidth: BOX_MIN_WIDTH,
        minHeight: BOX_MIN_HEIGHT,
        snapGrid: snap.grid,
        snapGuides: snap.guides,
        gridSize: snap.gridSize,
        threshold,
        bypass: Boolean(altKey),
      }
    );

    const movedBox = set2DPosition(act.origBox, snapRes.centerU, snapRes.centerV, plane);
    const patch = {
      x: movedBox.x,
      y: movedBox.y,
      z: movedBox.z,
      width: snapRes.width,
      height: snapRes.height,
    };
    act.lastPatch = patch;
    this._activeGuides = snapRes.guides;
    this._renderGuides();
    this.callbacks.onResizeBox?.(act.boxId, patch, { commit: false });
  }

  _handlePointerUp(e) {
    if (this._destroyed) return;
    const act = this._interaction;
    if (!act) return;
    this._interaction = null;

    if (act.type === 'pan') {
      this.containerEl.classList.remove('is-panning');
      if (!act.moved && act.clearOnUp) {
        this.callbacks.onSelect?.({ boxIds: [], connectorId: null });
      }
      return;
    }

    if (act.type === 'connect-drag') {
      if (act.dragged) {
        const hit = document.elementFromPoint(e.clientX, e.clientY)?.closest?.('[data-box-id]');
        const targetId = hit?.getAttribute('data-box-id');
        if (targetId) {
          this.callbacks.onCreateConnector?.(act.sourceId, targetId);
        }
      }
      return;
    }

    if (act.type === 'drag-box') {
      this._clearGuides();
      if (act.moved && act.lastUpdates) {
        this.callbacks.onMoveBox?.(act.lastUpdates, { commit: true });
      } else if (!act.moved && act.collapseOnUp) {
        this.callbacks.onSelect?.({ boxIds: [act.clickedId], connectorId: null });
      }
      return;
    }

    if (act.type === 'resize-box') {
      this._clearGuides();
      if (act.moved && act.lastPatch) {
        this.callbacks.onResizeBox?.(act.boxId, act.lastPatch, { commit: true });
      }
    }
  }

  _handleWheel(e) {
    if (this._destroyed) return;
    e.preventDefault();
    const local = this.clientToLocal(e.clientX, e.clientY);
    const before = this.screenToWorld(local.sx, local.sy);
    const factor = Math.exp(-e.deltaY * 0.0015);
    const nextZoom = clamp(this.viewport.zoom * factor, MIN_ZOOM, MAX_ZOOM);
    this.viewport.zoom = nextZoom;
    this.viewport.panX = local.sx - before.u * nextZoom;
    this.viewport.panY = local.sy - before.v * nextZoom;
    this._viewportInitialized = true;
    this._applyViewportTransform();
  }

  _handleDblClick(e) {
    if (this._destroyed || !this.doc) return;
    if (e.target === this.textOverlay.textarea) return;

    const boxEl = e.target.closest?.('[data-box-id]');
    if (boxEl) {
      e.stopPropagation();
      const boxId = boxEl.getAttribute('data-box-id');
      this.callbacks.onSelect?.({ boxIds: [boxId], connectorId: null });
      this.openTextEditor(boxId);
      return;
    }

    const connEl = e.target.closest?.('[data-connector-id]');
    if (connEl) return;

    if (this.uiState.activeTool === 'select') {
      const local = this.clientToLocal(e.clientX, e.clientY);
      const world = this.screenToWorld(local.sx, local.sy);
      this.callbacks.onCreateBox?.({ u: world.u, v: world.v });
    }
  }

  _handleKeyDown(e) {
    if (this._destroyed || this.doc?.mode !== '2d') return;
    const active = document.activeElement;
    const isInputFocused =
      active &&
      ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON'].includes(active.tagName);

    if (e.code === 'Space' && !isInputFocused) {
      e.preventDefault();
      this._spacePressed = true;
      this.containerEl.classList.add('is-space-pressed');
    }

    if (e.key === 'Alt' && this._interaction && this._interaction.moved) {
      e.preventDefault();
      const act = this._interaction;
      if (act.type === 'drag-box' && act.lastClientX !== undefined) {
        this._applyDragBoxMove(act, act.lastClientX, act.lastClientY, true);
      } else if (act.type === 'resize-box' && act.lastClientX !== undefined) {
        this._applyResizeBoxMove(act, act.lastClientX, act.lastClientY, true);
      }
      return;
    }

    if (e.key === 'Escape' && this._interaction) {
      const act = this._interaction;
      this._interaction = null;
      this._clearGuides();
      if (act.type === 'pan') {
        this.containerEl.classList.remove('is-panning');
        this.viewport.panX = act.origPanX;
        this.viewport.panY = act.origPanY;
        this._applyViewportTransform();
      } else if (act.type === 'drag-box' && act.moved) {
        const restoreUpdates = Object.entries(act.initialBoxes).map(([id, init]) => ({
          id,
          x: init.box.x,
          y: init.box.y,
          z: init.box.z,
        }));
        this.callbacks.onMoveBox?.(restoreUpdates, { commit: false });
      } else if (act.type === 'resize-box' && act.moved) {
        this.callbacks.onResizeBox?.(
          act.boxId,
          {
            x: act.origBox.x,
            y: act.origBox.y,
            z: act.origBox.z,
            width: act.origW,
            height: act.origH,
          },
          { commit: false },
        );
      } else if (act.type === 'connect-drag') {
        this.connectPreviewPath.hidden = true;
        this.connectPreviewPath.setAttribute('hidden', 'hidden');
        this.callbacks.onSelect?.({ boxIds: [], connectorId: null, connectSourceId: null });
      }
      return;
    }

    if (
      e.key === 'Enter' &&
      !isInputFocused &&
      !this.textOverlay.isOpen() &&
      this.doc?.mode === '2d' &&
      this.uiState.selectedBoxIds.length === 1
    ) {
      e.preventDefault();
      this.openTextEditor(this.uiState.selectedBoxIds[0]);
    }
  }

  _handleKeyUp(e) {
    if (e.code === 'Space') {
      this._spacePressed = false;
      this.containerEl.classList.remove('is-space-pressed');
    }
    if (e.key === 'Alt' && this._interaction && this._interaction.moved) {
      const act = this._interaction;
      if (act.type === 'drag-box' && act.lastClientX !== undefined) {
        this._applyDragBoxMove(act, act.lastClientX, act.lastClientY, false);
      } else if (act.type === 'resize-box' && act.lastClientX !== undefined) {
        this._applyResizeBoxMove(act, act.lastClientX, act.lastClientY, false);
      }
    }
  }

  fitToContent() {
    if (this._destroyed) return;
    const rect = this.containerEl.getBoundingClientRect();
    const width = rect.width > 0 ? rect.width : 960;
    const height = rect.height > 0 ? rect.height : 640;

    if (!this.doc || Object.keys(this.doc.boxes).length === 0) {
      this.viewport.zoom = 1;
      this.viewport.panX = width / 2;
      this.viewport.panY = height / 2;
      this._viewportInitialized = true;
      this._applyViewportTransform();
      return;
    }

    const plane = this.doc.activePlane || 'xy';
    let minU = Infinity;
    let maxU = -Infinity;
    let minV = Infinity;
    let maxV = -Infinity;

    for (const box of Object.values(this.doc.boxes)) {
      const { u, v } = get2DPosition(box, plane);
      minU = Math.min(minU, u - box.width / 2);
      maxU = Math.max(maxU, u + box.width / 2);
      minV = Math.min(minV, v - box.height / 2);
      maxV = Math.max(maxV, v + box.height / 2);
    }

    const padding = 48;
    const availW = Math.max(80, width - padding * 2);
    const availH = Math.max(80, height - padding * 2);
    const spanU = Math.max(1, maxU - minU);
    const spanV = Math.max(1, maxV - minV);

    const zoom = clamp(Math.min(availW / spanU, availH / spanV), MIN_ZOOM, 1.5);
    const midU = (minU + maxU) / 2;
    const midV = (minV + maxV) / 2;

    this.viewport.zoom = zoom;
    this.viewport.panX = width / 2 - midU * zoom;
    this.viewport.panY = height / 2 - midV * zoom;
    this._viewportInitialized = true;
    this._applyViewportTransform();
  }

  destroy() {
    if (this._destroyed) return;
    this._destroyed = true;
    this.textOverlay.destroy();
    this._resizeObserver?.disconnect();

    this.containerEl.removeEventListener('pointerdown', this._onPointerDown);
    this.containerEl.removeEventListener('wheel', this._onWheel);
    this.containerEl.removeEventListener('dblclick', this._onDblClick);
    this.containerEl.removeEventListener('auxclick', this._onAuxClick);

    window.removeEventListener('pointermove', this._onPointerMove);
    window.removeEventListener('pointerup', this._onPointerUp);
    window.removeEventListener('pointercancel', this._onPointerUp);
    window.removeEventListener('keydown', this._onKeyDown);
    window.removeEventListener('keyup', this._onKeyUp);
    window.removeEventListener('blur', this._onWindowBlur);

    this.containerEl.innerHTML = '';
  }
}
