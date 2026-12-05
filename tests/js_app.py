"""A stand-in for main.js's app on Spain's data, to drive a lens-panel extension (web/js/ext/<name>/index.js) in node:
the real hash state, modes and events of app/api.js, Spain's lenses, cities and nation (`app.data`), a
`selectCity` that records its ids (`app.selected`), a dock whose elements are plain objects, the lenses as main.js
has them (a lens with `values_from` gets its values from sites/es/data/lenses/<id>.json through the real
app.lensValues, and setLens waits for them, app/lensValues.js), and a
browser history that Back walks. In the script, `go(hash)` loads the page at a link and installs the extension;
`go(hash, {writeFirst: true})` also writes the hash before
the extension installs, as lang/'s app.hash.soon() can on a slow load (DECISIONS A61); `paste(hash)` puts another link
in the address bar; `back()` is the Back button; `settle()` lets the microtasks, the
timers and the URL write run. `app.loadData(name)` reads sites/es/data/<name>.json. RICH_DOCK, added after the
script, gives `richDock()`, a dock whose buttons a test can click."""

import json
import shutil
import subprocess

from pipeline.core.paths import ROOT
from tests.node_browser import BROWSER

NODE = shutil.which("node")

# A JS function, where readFileSync is in scope: Spain's lenses.json with the values of its lens files put back
# (DECISIONS A178), the whole file as the builders see it (store.read_web). For tests of a model on built data; an
# extension under test gets its values through app.lensValues, as on the map.
READ_LENSES = ("((dir = 'sites/es/data') => { const f = (p) => JSON.parse(readFileSync(`${dir}/${p}.json`, 'utf8'));"
               " const doc = f('lenses'); for (const l of doc.lenses) if (l.values_from) l.values = f(l.values_from).values;"
               " return doc; })")

APP = """
import { readFileSync } from 'node:fs';
const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const world = read('world');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: DATA } }, null);
""" + BROWSER + """
const { createEmitter, createHashState, createModes } = await import('./web/js/app/api.js');
const { createLensSwitch, createLensValues, spreadByState } = await import('./web/js/app/lensValues.js');
const lenses = read('lenses').lenses;
const lensById = new Map(lenses.map((l) => [l.id, l]));
for (const l of lenses) if (l.values_by === 'state' && Array.isArray(l.values)) l.values = spreadByState(l.values, world.owner);
const lensValues = createLensValues({ fetchJSON: async (path) => read(path), owner: world.owner, byId: (id) => lensById.get(id) });
const state = { lens: null, highlight: null };
const app = createEmitter();
const modes = createModes(app);
let dock = null;
const lensSwitch = createLensSwitch({
  values: lensValues, shown: () => state.lens, loading: () => url.schedule(),
  show(lens) {
    if (lens === state.lens) return;
    state.lens = lens;
    url.schedule();
    app.emit('lens', lens);
  },
});
const setLens = (ref) => lensSwitch.request(ref == null ? null : typeof ref === 'string' ? lensById.get(ref) || null : ref);
const url = createHashState({
  knows: (id) => lensById.has(id),
  read: () => ({ lens: lensSwitch.current()?.id || null }),
  apply(p) { setLens(p.lens ? lensById.get(p.lens) || null : null); },
});
let refreshed = 0;
Object.assign(app, {
  registerMode: modes.registerMode, setMode: modes.setMode, lensById, state, setLens, lensValues,
  data: { world, cities: read('cities'), nation: read('nation') }, selected: [], selectCity(id) { app.selected.push(id); },
  hash: { register: url.register, update: url.schedule, value: url.value },
  w: { raw: { owner: world.owner, states: world.states } },
  addLens(lens) { lensById.set(lens.id, lens); },
  refreshLens() { refreshed++; }, registerOverlay: () => () => {}, layers: new Map(),
  registerStaticLayer(l) { app.layers.set(l.id, l); return () => app.layers.delete(l.id); }, setHighlight(h) { state.highlight = h; },
  highlightBounds: () => null, fitBounds() {}, cam: { scale: 1 }, isMobile: () => false,
  loadData: async (n) => read(n), loadNumbers: async (path) => read(path),
  ui: { dock: () => (dock = node()), undock() { dock = null; } },
});
Object.defineProperty(app, 'mode', { get: () => modes.mode });
Object.defineProperty(app, 'lensLoading', { get: () => lensSwitch.loading });
const tick = () => new Promise((r) => setTimeout(r, 0));
const settle = async () => { await tick(); await tick(); url.flush(); };
const go = async (hash, { writeFirst = false } = {}) => {
  location.hash = hash; stack[at] = hash; url.applyCurrent(true);
  if (writeFirst) url.flush();
  (await import(EXTENSION)).install(app);
  url.settle();
  await settle();
};
const paste = async (hash) => { stack.splice(++at, Infinity, hash); location.hash = hash; listeners.hashchange.forEach((f) => f()); await settle(); };
const back = async () => { location.hash = stack[--at]; listeners.popstate.forEach((f) => f()); await settle(); };
const out = (x) => console.log(JSON.stringify(x));
"""


# A dock whose querySelector(All)('[data-x]') gives one element per data-x in its HTML (the same ones until the HTML
# changes), each with its dataset and the click handler the panel gives it (onclick or addEventListener).
RICH_DOCK = r"""
const richDock = () => {
  const d = node(), lists = new Map(), plain = d.querySelector;
  const found = (sel) => {
    const name = /^\[data-([\w-]+)\]$/.exec(sel)?.[1];
    if (!name) return null;
    if (lists.get(sel)?.html !== d.innerHTML) {
      const key = name.replace(/-(\w)/g, (_, c) => c.toUpperCase());
      const els = [...d.innerHTML.matchAll(new RegExp(`data-${name}(?:="([^"]*)")?(?=[\\s>])`, 'g'))].map(([, v]) => {
        const e = node();
        e.dataset = { [key]: v ?? '' };
        e.addEventListener = (type, f) => (e.onclick = f);
        return e;
      });
      lists.set(sel, { html: d.innerHTML, els });
    }
    return lists.get(sel).els;
  };
  d.querySelectorAll = (sel) => found(sel) ?? [];
  d.querySelector = (sel) => (found(sel) ? found(sel)[0] ?? null : plain(sel));
  return d;
};
"""

# app.loadData as main.js builds it (remembered per name, a failed request forgotten: app/data.js loadOnce), with a
# network that fails every request for a name in `down`; `asked` lists the requests that reached it. Added after
# the script.
FLAKY = """
const { loadOnce } = await import('./web/js/app/data.js');
const down = new Set(), asked = [];
app.loadData = loadOnce(async (n) => { asked.push(n); if (down.has(n)) throw new TypeError('Failed to fetch'); return read(n); });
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
