import { cloneDocument, validateDocument } from './model.js';

export class HistoryManager {
  constructor(initialDoc = null, { maxDepth = 100 } = {}) {
    if (!Number.isInteger(maxDepth) || maxDepth < 1) {
      throw new Error('HistoryManager maxDepth must be an integer >= 1.');
    }
    this._maxDepth = maxDepth;
    this._stack = [];
    this._index = -1;

    if (initialDoc !== null) {
      validateDocument(initialDoc);
      this._stack.push(cloneDocument(initialDoc));
      this._index = 0;
    }
  }

  get size() {
    return this._stack.length;
  }

  get index() {
    return this._index;
  }

  push(doc) {
    validateDocument(doc);
    const snapshot = cloneDocument(doc);
    this._stack = this._stack.slice(0, this._index + 1);
    this._stack.push(snapshot);
    if (this._stack.length > this._maxDepth) {
      this._stack.shift();
    }
    this._index = this._stack.length - 1;
  }

  canUndo() {
    return this._index > 0;
  }

  canRedo() {
    return this._index >= 0 && this._index < this._stack.length - 1;
  }

  undo() {
    if (!this.canUndo()) {
      return null;
    }
    this._index -= 1;
    return cloneDocument(this._stack[this._index]);
  }

  redo() {
    if (!this.canRedo()) {
      return null;
    }
    this._index += 1;
    return cloneDocument(this._stack[this._index]);
  }

  current() {
    if (this._index < 0 || this._index >= this._stack.length) {
      return null;
    }
    return cloneDocument(this._stack[this._index]);
  }

  clear(newInitialDoc = null) {
    if (newInitialDoc !== null) {
      validateDocument(newInitialDoc);
      this._stack = [cloneDocument(newInitialDoc)];
      this._index = 0;
    } else {
      this._stack = [];
      this._index = -1;
    }
  }
}

export function createHistory(initialDoc = null, opts = {}) {
  return new HistoryManager(initialDoc, opts);
}
