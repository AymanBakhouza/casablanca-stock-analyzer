// Loads an existing frontend script into a sandbox with minimal browser stubs,
// then evaluates a snippet against it and prints the JSON result on stdout.
// The frontend file is only READ; nothing in the project is modified.
//
// Usage: node harness.mjs <script.js[,script2.js...]> <snippet> [fetchOverride]
//   - Scripts load in order into one shared global scope (like <script> tags).
//   - While they load, fetch() never resolves, so their init() stalls harmlessly.
//   - Afterwards fetch(url) reads `url` relative to the repo root, unless fetchOverride is:
//       <file path>      every request returns that file's contents
//       status:<code>    every request returns a non-OK response with an HTML body
//       network-error    every request rejects (connection failure)
//   - The snippet may return a Promise; its resolved value is printed as JSON.
//   - Recorded state: __elements (id -> stub), __errors (console.error calls),
//     __charts (Chart instances), __fetched (requested URLs).
//   - Element stubs record attributes, classes and event listeners;
//     __dispatch(id, type, event) calls the listeners registered on an element.
//   - element.querySelector('…[attr="value"]') finds a child in the element's innerHTML by that
//     attribute; the child's focus() sets document.activeElement to {parent, selector}.
//   - window.localStorage is an in-memory store; __storage.fail = 'get' | 'set' | 'access'
//     makes reads, writes or the access itself throw (as in private modes or full quotas).
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const [scriptList, snippet, override] = process.argv.slice(2);

function makeElement(id) {
  const classes = new Set();
  const attributes = {};
  const listeners = {};
  return {
    id, value: '', textContent: '', innerHTML: '', className: '', hidden: false, style: {}, dataset: {},
    disabled: false, title: '',
    attributes, listeners,
    classList: {
      add: (...c) => c.forEach(x => classes.add(x)),
      remove: (...c) => c.forEach(x => classes.delete(x)),
      toggle: (c, on) => ((on ?? !classes.has(c)) ? classes.add(c) : classes.delete(c), classes.has(c)),
      contains: c => classes.has(c),
    },
    setAttribute(name, value) { attributes[name] = String(value); },
    getAttribute(name) { return name in attributes ? attributes[name] : null; },
    removeAttribute(name) { delete attributes[name]; },
    addEventListener(type, fn) { (listeners[type] ??= []).push(fn); },
    querySelector(selector) {
      const m = selector.match(/\[([\w-]+)="([^"]*)"\]/);
      if (!m || !this.innerHTML.includes(`${m[1]}="${m[2]}"`)) return null;
      return { focus: () => { context.document.activeElement = { parent: id, selector }; } };
    },
    getContext() {
      return { createLinearGradient: () => ({ addColorStop() {} }) };
    },
  };
}

const storageState = { data: {}, fail: null };
const localStorage = {
  getItem(key) {
    if (storageState.fail === 'get') throw new Error('SecurityError: storage disabled');
    return Object.prototype.hasOwnProperty.call(storageState.data, key) ? storageState.data[key] : null;
  },
  setItem(key, value) {
    if (storageState.fail === 'set') throw new Error('QuotaExceededError');
    storageState.data[key] = String(value);
  },
  removeItem(key) { delete storageState.data[key]; },
};
const windowStub = { location: { search: '' } };
Object.defineProperty(windowStub, 'localStorage', {
  get() {
    if (storageState.fail === 'access') throw new Error('SecurityError: access denied');
    return localStorage;
  },
});

const elements = {};
const errors = [];
const charts = [];
const fetched = [];
let fetchMode = 'pending';

const context = {
  console: { log() {}, warn() {}, error: (...a) => errors.push(a.map(String).join(' ')) },
  document: {
    getElementById: id => (elements[id] ??= makeElement(id)),
    querySelector: sel => (elements[sel] ??= makeElement(sel)),
    querySelectorAll: () => [],
    activeElement: null,
    addEventListener() {},
    title: '',
  },
  window: windowStub,
  history: { replaceState() {} },
  URLSearchParams,
  performance: { now: () => 0 },
  requestAnimationFrame: cb => { cb(1e9); return 0; },  // run animations to completion
  Chart: class {
    constructor(ctx, config) { this.config = config; this.destroyed = false; charts.push(this); }
    destroy() { this.destroyed = true; }
  },
  fetch: async url => {
    if (fetchMode === 'pending') return new Promise(() => {});
    fetched.push(url);
    if (override === 'network-error') throw new TypeError('Failed to fetch');
    if (override && override.startsWith('status:')) {
      const status = Number(override.slice(7));
      const body = '<!DOCTYPE html><title>Not Found</title>';
      return { ok: false, status, text: async () => body, json: async () => JSON.parse(body) };
    }
    const file = override ? path.resolve(override) : path.join(ROOT, url);
    if (!fs.existsSync(file)) {
      return { ok: false, status: 404, text: async () => '', json: async () => JSON.parse('') };
    }
    const body = fs.readFileSync(file, 'utf8');
    return { ok: true, status: 200, text: async () => body, json: async () => JSON.parse(body) };
  },
  // Like getElementById: an element is created on first access, from the page or the test.
  __elements: new Proxy(elements, {
    get: (target, key) => (typeof key === 'string' ? (target[key] ??= makeElement(key)) : target[key]),
  }),
  __errors: errors,
  __charts: charts,
  __fetched: fetched,
  __storage: storageState,
  __dispatch: async (id, type, event = {}) => {
    for (const fn of elements[id]?.listeners[type] ?? []) await fn(event);
  },
};
context.globalThis = context;
vm.createContext(context);

for (const scriptPath of scriptList.split(',')) {
  vm.runInContext(fs.readFileSync(path.join(ROOT, scriptPath), 'utf8'), context, { filename: scriptPath });
}
fetchMode = 'live';

const result = await vm.runInContext(snippet, context);
process.stdout.write(JSON.stringify(result ?? null));
