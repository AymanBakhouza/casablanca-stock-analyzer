// Loads an existing frontend script into a sandbox with minimal browser stubs,
// then evaluates a snippet against it and prints the JSON result on stdout.
// The frontend file is only READ; nothing in the project is modified.
//
// Usage: node harness.mjs <script.js> <snippet> [fetchOverrideFile]
//   - While the script loads, fetch() never resolves, so its init() stalls harmlessly.
//   - Afterwards fetch(url) reads `url` relative to the repo root, or always returns
//     the contents of fetchOverrideFile when that argument is given.
//   - The snippet may return a Promise; its resolved value is printed as JSON.
//   - Elements are recorded in __elements (id -> stub) and console.error calls in __errors.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const [scriptPath, snippet, overrideFile] = process.argv.slice(2);

function makeElement(id) {
  return {
    id, value: '', textContent: '', innerHTML: '', className: '', style: {}, dataset: {},
    classList: { add() {}, remove() {} },
    addEventListener() {},
    getContext() {
      return { createLinearGradient: () => ({ addColorStop() {} }) };
    },
  };
}

const elements = {};
const errors = [];
let fetchMode = 'pending';

const context = {
  console: { log() {}, warn() {}, error: (...a) => errors.push(a.map(String).join(' ')) },
  document: {
    getElementById: id => (elements[id] ??= makeElement(id)),
    querySelector: sel => (elements[sel] ??= makeElement(sel)),
    querySelectorAll: () => [],
    addEventListener() {},
    title: '',
  },
  window: { location: { search: '' } },
  history: { replaceState() {} },
  URLSearchParams,
  performance: { now: () => 0 },
  requestAnimationFrame: () => 0,
  Chart: class { constructor(ctx, config) { this.config = config; } destroy() {} },
  fetch: async url => {
    if (fetchMode === 'pending') return new Promise(() => {});
    const file = overrideFile ? path.resolve(overrideFile) : path.join(ROOT, url);
    const body = fs.readFileSync(file, 'utf8');
    return { ok: true, status: 200, text: async () => body, json: async () => JSON.parse(body) };
  },
  __elements: elements,
  __errors: errors,
};
context.globalThis = context;
vm.createContext(context);

vm.runInContext(fs.readFileSync(path.join(ROOT, scriptPath), 'utf8'), context, { filename: scriptPath });
fetchMode = 'live';

const result = await vm.runInContext(snippet, context);
process.stdout.write(JSON.stringify(result ?? null));
