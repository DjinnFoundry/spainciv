"""A stand-in for main.js's app on Spain's data, to drive a lens-panel extension (web/js/ext/<name>/index.js) in node:
the real hash state, modes and events of app/api.js, Spain's lenses, a dock whose elements are plain objects, and a
browser history that Back walks. In the script, `go(hash)` loads the page at a link and installs the extension;
`go(hash, {writeFirst: true})` also writes the hash before
the extension installs, as lang/'s app.hash.soon() can on a slow load (DECISIONS A61); `paste(hash)` puts another link
in the address bar; `back()` is the Back button; `settle()` lets the microtasks, the
timers and the URL write run. `app.loadData(name)` reads sites/es/data/<name>.json."""

import json
import shutil
import subprocess

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

APP = """
import { readFileSync } from 'node:fs';
const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const world = read('world');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: DATA } }, null);
const listeners = {};
const stack = [''];
let at = 0;
Object.assign(globalThis, {
  window: globalThis,
  addEventListener: (type, fn) => (listeners[type] ||= []).push(fn),
  location: { pathname: '/', search: '', hash: '' },
  history: {
    pushState(_, __, url) { stack.splice(++at, Infinity, url.replace(/^[^#]*/, '')); location.hash = stack[at]; },
    replaceState(_, __, url) { stack[at] = url.replace(/^[^#]*/, ''); location.hash = stack[at]; },
  },
  document: { hidden: false, addEventListener() {}, removeEventListener() {} },
  requestAnimationFrame: (f) => setTimeout(f, 0),
  cancelAnimationFrame: clearTimeout,
});
const node = () => {
  const kids = new Map(), classes = new Set(), attrs = {};
  return { classes, attrs, style: {}, hidden: false, innerHTML: '', textContent: '',
           classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c),
                        toggle: (c, on = !classes.has(c)) => (on ? classes.add(c) : classes.delete(c), on) },
           setAttribute: (k, v) => (attrs[k] = String(v)), removeAttribute: (k) => delete attrs[k], querySelectorAll: () => [],
           querySelector: (s) => (kids.has(s) || kids.set(s, node()), kids.get(s)),
           on: [], addEventListener(type, f) { this.on.push(f); }, removeEventListener(type, f) { this.on = this.on.filter((g) => g !== f); } };
};
const { createEmitter, createHashState, createModes } = await import('./web/js/app/api.js');
const { linkedLens } = await import('./web/js/app/linkedLens.js');
const lenses = read('lenses').lenses;
const lensById = new Map(lenses.map((l) => [l.id, l]));
const state = { lens: null, highlight: null };
const app = createEmitter();
const modes = createModes(app);
let dock = null, ready = false;
function setLens(ref) {
  const lens = ref == null ? null : typeof ref === 'string' ? lensById.get(ref) || null : ref;
  if (lens === state.lens) return;
  state.lens = lens;
  url.schedule();
  app.emit('lens', lens);
}
const url = createHashState({
  read: () => ({ lens: state.lens?.id || linkedLens(url.value('lens'), lensById, ready) }),
  apply(p) { setLens(p.lens ? lensById.get(p.lens) || null : null); },
});
let refreshed = 0;
Object.assign(app, {
  registerMode: modes.registerMode, setMode: modes.setMode, lensById, state, setLens,
  hash: { register: url.register, update: url.schedule, value: url.value },
  w: { raw: { owner: world.owner, states: world.states } },
  addLens(lens) { lensById.set(lens.id, lens); },
  refreshLens() { refreshed++; }, registerOverlay: () => () => {}, setHighlight(h) { state.highlight = h; },
  highlightBounds: () => null, fitBounds() {}, cam: { scale: 1 },
  loadData: async (n) => read(n),
  ui: { dock: () => (dock = node()), undock() { dock = null; } },
});
Object.defineProperty(app, 'mode', { get: () => modes.mode });
const tick = () => new Promise((r) => setTimeout(r, 0));
const settle = async () => { await tick(); await tick(); url.flush(); };
const go = async (hash, { writeFirst = false } = {}) => {
  location.hash = hash; stack[at] = hash; url.applyCurrent(true);
  if (writeFirst) url.flush();
  (await import(EXTENSION)).install(app);
  ready = true;
  await settle();
};
const paste = async (hash) => { stack.splice(++at, Infinity, hash); location.hash = hash; listeners.hashchange.forEach((f) => f()); await settle(); };
const back = async () => { location.hash = stack[--at]; listeners.popstate.forEach((f) => f()); await settle(); };
const out = (x) => console.log(JSON.stringify(x));
"""


def app_script(extension: str, data: list[str]) -> str:
    """The stand-in app for the extension (its folder under web/js/ext) on a map whose data has `data`."""
    return (APP.replace("DATA", json.dumps(data))
            .replace("EXTENSION", json.dumps(f"./web/js/ext/{extension}/index.js")))


def run(script: str):
    """Run a node module script from the repository root; its stdout is JSON."""
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)
