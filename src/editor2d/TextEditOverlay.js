/**
 * Inline <textarea> overlay for editing 2D box text directly on the canvas.
 * Commits cleanly on Enter (without Shift), Ctrl/Meta+Enter, Escape, or blur,
 * with a re-entrancy guard to prevent duplicate commit/DOM errors.
 */
export class TextEditOverlay {
  constructor(containerEl, callbacks = {}) {
    if (!containerEl) {
      throw new Error('TextEditOverlay requires a container element.');
    }
    this.containerEl = containerEl;
    this.callbacks = callbacks;

    this._boxId = null;
    this._isOpen = false;
    this._closing = false;

    this.textarea = document.createElement('textarea');
    this.textarea.className = 'text-edit-overlay';
    this.textarea.setAttribute('aria-label', 'Edit box text');
    this.textarea.hidden = true;

    this._onKeyDown = this._handleKeyDown.bind(this);
    this._onBlur = this._handleBlur.bind(this);
    this._stopPointer = (e) => {
      e.stopPropagation();
    };

    this.textarea.addEventListener('keydown', this._onKeyDown);
    this.textarea.addEventListener('blur', this._onBlur);
    this.textarea.addEventListener('pointerdown', this._stopPointer);
    this.textarea.addEventListener('mousedown', this._stopPointer);
    this.textarea.addEventListener('click', this._stopPointer);
    this.textarea.addEventListener('dblclick', this._stopPointer);
    this.textarea.addEventListener('wheel', this._stopPointer);

    this.containerEl.appendChild(this.textarea);
  }

  isOpen() {
    return this._isOpen;
  }

  getBoxId() {
    return this._boxId;
  }

  open(box, screenRect, zoom = 1) {
    if (!box) return;
    this._closing = false;
    this._boxId = box.id;
    this._isOpen = true;

    this.textarea.value = box.text ?? '';
    this.updatePosition(box, screenRect, zoom);

    this.textarea.style.color = box.textColor || '#1a1a1a';
    this.textarea.style.backgroundColor =
      box.fillColor && box.fillColor !== 'transparent'
        ? box.fillColor
        : 'rgba(255, 255, 255, 0.97)';

    this.textarea.hidden = false;
    this.textarea.focus();
    this.textarea.select();
  }

  updatePosition(box, screenRect, zoom = 1) {
    if (!this._isOpen || !screenRect) return;
    const width = Math.max(80, screenRect.width);
    const height = Math.max(44, screenRect.height);
    this.textarea.style.left = `${screenRect.left}px`;
    this.textarea.style.top = `${screenRect.top}px`;
    this.textarea.style.width = `${width}px`;
    this.textarea.style.height = `${height}px`;
    const baseFont = box && Number.isFinite(box.fontSize) ? box.fontSize : 14;
    this.textarea.style.fontSize = `${Math.max(10, baseFont * zoom)}px`;
  }

  commit() {
    if (!this._isOpen || this._closing) {
      return;
    }
    this._closing = true;
    this._isOpen = false;
    const boxId = this._boxId;
    const value = this.textarea.value;
    this._boxId = null;
    this.textarea.hidden = true;
    this._closing = false;
    this.callbacks.onCommit?.(boxId, value);
  }

  closeWithoutCommit() {
    if (!this._isOpen || this._closing) {
      return;
    }
    this._closing = true;
    this._isOpen = false;
    this._boxId = null;
    this.textarea.hidden = true;
    this._closing = false;
  }

  _handleKeyDown(e) {
    e.stopPropagation();
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey || !e.shiftKey)) {
      e.preventDefault();
      this.commit();
      return;
    }
    if (e.key === 'Escape') {
      e.preventDefault();
      this.commit();
    }
  }

  _handleBlur() {
    if (!this._isOpen || this._closing) {
      return;
    }
    this.commit();
  }

  destroy() {
    this._closing = true;
    this._isOpen = false;
    this._boxId = null;
    this.textarea.removeEventListener('keydown', this._onKeyDown);
    this.textarea.removeEventListener('blur', this._onBlur);
    this.textarea.removeEventListener('pointerdown', this._stopPointer);
    this.textarea.removeEventListener('mousedown', this._stopPointer);
    this.textarea.removeEventListener('click', this._stopPointer);
    this.textarea.removeEventListener('dblclick', this._stopPointer);
    this.textarea.removeEventListener('wheel', this._stopPointer);
    this.textarea.remove();
  }
}
