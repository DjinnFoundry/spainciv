"""The comparative legend: web/js/ext/compare/model.js (ranks, shares and the words for Spain's figure), and the
extension itself (index.js) on the real lens dock of web/js/ui/lenses.js, driven in node with Spain's data (run with
node; skipped without it)."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from tests.js_app import READ_LENSES

ROOT = Path(__file__).resolve().parents[1]
MODEL_JS = ROOT / "web" / "js" / "ext" / "compare" / "model.js"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not installed")
class CompareModelTest(unittest.TestCase):
    def run_js(self, body: str, cwd: bool = False):
        script = f"import({json.dumps(MODEL_JS.as_uri())}).then(async (M) => console.log(JSON.stringify(await {body})));"
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True,
                             cwd=ROOT if cwd else None)
        return json.loads(out.stdout)

    # Ten land hexes, half of them 0 (a count lens), one at sea and one without a value, which are never counted.
    LENS = "{values: [0, 0, 0, 0, 0, 1, 2, 2, 5, 9, 100, null], domain: [0, 10]}"
    OWNER = "[0, 0, 0, 0, 0, 0, 1, 1, 1, 1, -1, 1]"

    def test_rank_counts_strictly_below_and_ties_apart(self):
        got = self.run_js(f"(() => {{ const s = M.sortedFor({self.LENS}, {self.OWNER});"
                          " return [s.total, M.rankOf(s, 0), M.rankOf(s, 2), M.rankOf(s, 9), M.rankOf(s, 3), M.rankOf(s, 50)]; })()")
        self.assertEqual(got, [10, {"below": 0, "same": 0.5, "n": 0}, {"below": 0.6, "same": 0.2, "n": 6},
                               {"below": 0.9, "same": 0.1, "n": 9}, {"below": 0.8, "same": 0, "n": 8},
                               {"below": 1, "same": 0, "n": 10}])

    def test_rank_by_residents_weighs_each_hex(self):
        # The five zeros hold 1 resident in all; the 9 holds 90 of the 100.
        got = self.run_js(f"(() => {{ const lens = {self.LENS};"
                          " const people = [1, 0, 0, 0, 0, 3, 2, 2, 2, 90, 500, 0];"
                          f" const s = M.sortedFor(lens, {self.OWNER}, people);"
                          f" return [s.total, M.rankOf(s, 9), M.rankOf(s, 0), M.sortedFor(lens, {self.OWNER}, people) === s,"
                          f" M.sortedFor(lens, {self.OWNER}) === s]; }})()")
        self.assertEqual(got, [100, {"below": 0.1, "same": 0.9, "n": 10}, {"below": 0, "same": 0.01, "n": 0}, True, False])

    def test_empty_values_rank_nothing(self):
        self.assertEqual(self.run_js("M.rankOf(M.sortedFor({values: [null]}, [0]), 3)"), {"below": 0, "same": 0, "n": 0})

    def test_categorical_share_counts_empty_hexes_only_where_they_mean_none(self):
        # Hexes 0-5 are land, 6 is sea. The empty hex (null) counts in the whole on a lens whose null_label names it
        # ("ninguna fiesta"): 3 of 6 hexes, 9 of 19 residents. Without one it has no data and is left out: 3 of 5, 9 of 10.
        got = self.run_js("""(() => {
          const owner = [0, 0, 0, 0, 0, 0, -1], people = [1, 1, 1, 7, 0, 9, 50];
          const none = {values: [0, 1, 1, 0.6, 2, null, 1], null_label: 'Ninguna'}, nodata = {values: [0, 1, 1, 0.6, 2, null, 1]};
          return [M.weightedShare(none, owner, null, 1), M.weightedShare(none, owner, people, 1),
                  M.weightedShare(nodata, owner, null, 1), M.weightedShare(nodata, owner, people, 1),
                  M.categoryShares(nodata, owner, null), M.weightedShare(nodata, owner, null, 7), M.weightedShare({values: []}, [], null, 0)];
        })()""")
        self.assertEqual(got, [0.5, 9 / 19, 0.6, 0.9, [0.2, 0.6, 0.2], 0, 0])

    def test_category_shares_are_worked_out_once_per_values_and_weights(self):
        got = self.run_js("""(() => {
          const lens = {values: [0, 1, 1]}, owner = [0, 0, 0], people = [1, 2, 3];
          const a = M.categoryShares(lens, owner, null), b = M.categoryShares(lens, owner, people);
          const again = M.categoryShares(lens, owner, null) === a && M.categoryShares(lens, owner, people) === b;
          lens.values = [1, 1, 1];  // the fiesta calendar's month replaces the array: counted again
          return [again, a !== b, M.categoryShares(lens, owner, null)];
        })()""")
        self.assertEqual(got, [True, True, [0, 1]])

    def test_a_one_hex_category_never_reads_zero_and_a_near_whole_one_never_reads_all(self):
        # 5,843 land hexes, one of them in the category: 0.017 % reads "<1 %"; the other 5,842 are 99.98 %, ">99 %".
        got = self.run_js("""(() => {
          const values = Array.from({length: 5843}, (_, i) => (i ? 0 : 1)), owner = values.map(() => 0);
          const lens = {values, categories: [{name: 'A'}, {name: 'B'}]};
          const one = M.captionParts({lens, v: 1, hovered: true, categorical: true, share: M.weightedShare(lens, owner, null, 1)}).here;
          const rest = M.captionParts({lens, v: 0, hovered: true, categorical: true, share: M.weightedShare(lens, owner, null, 0)}).here;
          return [one.share, rest.share, M.shownShare(1), M.shownShare(0), M.shownShare(0.124)];
        })()""")
        self.assertEqual(got, [{"x": 0.01, "op": "<"}, {"x": 0.99, "op": ">"}, {"x": 1, "op": ""}, {"x": 0, "op": ""},
                               {"x": 0.124, "op": ""}])

    def test_the_top_hex_is_the_highest_and_never_above_100_percent(self):
        # 1,000 hexes with distinct values: the top one has 99.9 % below it, which rounds to 100 %. It is "the highest"
        # (nothing above it); the one under it reads "above 99 %" (99.8 % rounded down), never 100 %.
        got = self.run_js("""(() => {
          const values = Array.from({length: 1000}, (_, i) => i), owner = values.map(() => 0), lens = {values};
          const s = M.sortedFor(lens, owner);
          const at = (v) => M.captionParts({lens, v, hovered: true, rank: M.rankOf(s, v)}).here;
          return [at(999), at(998), at(500), at(0), at(4)];
        })()""")
        top, second, mid, bottom, few = got
        self.assertEqual(top["rank"], "top")
        self.assertEqual((second["rank"], second["below"]), ("share", {"x": 0.99, "op": ""}))
        self.assertEqual((mid["rank"], mid["below"]), ("share", {"x": 0.5, "op": ""}))
        self.assertEqual(bottom["rank"], "bottom")
        self.assertEqual((few["rank"], few["n"]), ("few", 4))  # 0.4 % below: "above 4 hexes"

    def test_ties_at_the_top_and_the_bottom(self):
        # A count lens: 83 % zeros; the zeros are the lowest value with the share that has it, the 9 is the highest.
        got = self.run_js("""(() => {
          const values = Array.from({length: 100}, (_, i) => (i < 83 ? 0 : i < 99 ? 1 : 9)), owner = values.map(() => 0), lens = {values};
          const s = M.sortedFor(lens, owner);
          return [0, 1, 9].map((v) => M.captionParts({lens, v, hovered: true, rank: M.rankOf(s, v)}).here);
        })()""")
        self.assertEqual((got[0]["rank"], got[0]["same"]), ("bottom", {"x": 0.83, "op": ""}))
        self.assertEqual((got[1]["rank"], got[1]["below"], got[1]["same"]), ("share", {"x": 0.83, "op": ""}, {"x": 0.16, "op": ""}))
        self.assertEqual((got[2]["rank"], got[2]["same"]), ("top", None))

    def test_spains_land_lenses_have_29_hexes_that_round_to_100_percent_and_none_says_so(self):
        # The reviewers' count on the built data: 29 of 5,843 land hexes have 99.5 % or more of the hexes strictly
        # below them on income and on density. Every one reads "the highest" or "above 99 %".
        got = self.run_js("""(async () => {
          const { readFileSync } = await import('node:fs');
          const lenses = """ + READ_LENSES + """().lenses;
          const owner = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8')).owner;
          const res = {};
          for (const id of ['income', 'density']) {
            const lens = lenses.find((l) => l.id === id), s = M.sortedFor(lens, owner);
            const parts = lens.values.flatMap((v, c) => (v == null || owner[c] < 0 ? [] : [[M.rankOf(s, v),
              M.captionParts({lens, v, hovered: true, rank: M.rankOf(s, v)}).here]]));
            const high = parts.filter(([r]) => r.below >= 0.995);
            res[id] = {high: high.length, words: [...new Set(high.map(([, h]) => h.rank === 'top' ? 'top' : h.below.x))]};
          }
          return res;
        })()""", cwd=True)
        for lid in ("income", "density"):
            self.assertEqual(got[lid]["high"], 29, lid)
            self.assertLessEqual(set(got[lid]["words"]), {"top", 0.99}, lid)

    def test_basis_names_how_spains_figure_was_made(self):
        got = self.run_js("['residents', 'hexes', 'hexes_land', 'hexes_covered', 'provinces_area', 'source', undefined]"
                          ".map((b) => M.basisKey({national: 1, national_basis: b}))")
        self.assertEqual(got, ["compare.basis.residents", "compare.basis.hexes", "compare.basis.hexesLand",
                               "compare.basis.hexesCovered", "compare.basis.provincesArea", None, None])

    def test_a_count_lens_names_its_things(self):
        got = self.run_js("[{format: 'int', unit: 'museos'}, {format: 'int', unit: 'habitantes / km²'}, {format: 'int'},"
                          " {format: 'float', unit: 'por 1.000'}].map(M.isCount)")
        self.assertEqual(got, [True, False, False, False])

    def test_caption_parts(self):
        got = self.run_js("""(() => {
          const lens = {national: 15954, national_basis: 'residents'};
          return {
            hex: M.captionParts({lens, v: 18400, hovered: true, rank: {below: 0.629, same: 0.01, n: 3675}}),
            noData: M.captionParts({lens, v: null, hovered: true}).here,
            off: M.captionParts({lens, hovered: false}).here,
            noNation: M.captionParts({lens: {national_basis: 'hexes'}, hovered: false}).nation,
            cat: M.captionParts({lens: {national: 3}, v: 1.2, hovered: true, categorical: true, share: 0.41, sharePeople: null}),
          };
        })()""")
        self.assertEqual(got["hex"], {"here": {"v": 18400, "rank": "share", "below": {"x": 0.62, "op": ""}, "n": 3675,
                                               "same": None},
                                      "nation": {"v": 15954, "basisKey": "compare.basis.residents"}})
        self.assertEqual(got["noData"], {"noData": True})
        self.assertIsNone(got["off"])
        self.assertIsNone(got["noNation"])
        # A categorical lens has no Spain figure even if one were set.
        self.assertEqual(got["cat"], {"here": {"k": 1, "share": {"x": 0.41, "op": ""}, "sharePeople": None}, "nation": None})

# The extension (web/js/ext/compare/index.js) on the real lens dock (ui/lenses.js initLensDock) and the real events of
# app/api.js, with Spain's lenses, world and residents. The DOM is a small stand-in: innerHTML is parsed into elements
# (tags, classes, data-* and hidden), querySelector takes one compound selector (tag, .class, [attr]), and a canvas
# records what it was drawn (the last histogram: its bars and its strokes). `setLens` and `refreshLens` do what
# main.js does to the dock; `habitantes()` answers the pending load of habitantes.json (null: it failed).
APP = r"""
import { readFileSync } from 'node:fs';
const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const world = read('world'), lensFile = """ + READ_LENSES + r"""(), people = read('habitantes').people;
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, langs: undefined, lang: 'es', locale: 'es-ES', compare: __COMPARE__ } }, null);

const VOID = new Set(['br', 'img', 'input', 'hr', 'wbr', 'path', 'circle', 'rect', 'use', 'line', 'polyline', 'polygon', 'ellipse']);
const ctxLog = { bars: [], strokes: [] };
const ctx = new Proxy({}, { get(o, k) {
  if (k in o) return o[k];
  if (k === 'clearRect') return () => { ctxLog.bars = []; ctxLog.strokes = []; };
  if (k === 'fillRect') return (x, y, w, h) => { if (o.fillStyle !== 'rgba(201,164,92,.45)') ctxLog.bars.push(+h.toFixed(3)); };
  if (k === 'stroke') return () => ctxLog.strokes.push({ style: o.strokeStyle, width: o.lineWidth });
  return () => {};
}, set: (o, k, v) => ((o[k] = v), true) });
class El {
  constructor(tag, attrs = {}) {
    this.tagName = tag.toUpperCase(); this.attrs = { ...attrs }; this.children = []; this.parent = null; this.root = false;
    this.style = {}; this._text = ''; this._html = ''; this.hidden = 'hidden' in attrs; this.disabled = 'disabled' in attrs;
    this.title = attrs.title ?? ''; this.listeners = {};
    this.dataset = {};
    for (const [k, v] of Object.entries(attrs)) if (k.startsWith('data-')) this.dataset[k.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase())] = v;
    this.cls = new Set((attrs.class || '').split(/\s+/).filter(Boolean));
    const cls = this.cls;
    this.classList = { add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c),
                       toggle: (c, on = !cls.has(c)) => (on ? cls.add(c) : cls.delete(c), on) };
  }
  get className() { return [...this.cls].join(' '); }
  set className(v) { this.cls.clear(); String(v).split(/\s+/).filter(Boolean).forEach((c) => this.cls.add(c)); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  removeAttribute(k) { delete this.attrs[k]; }
  get innerHTML() { return this._html; }
  set innerHTML(html) {
    this.children.forEach((c) => (c.parent = null));
    this.children = []; this._html = html;
    const stack = [this];
    const re = /<!--[\s\S]*?-->|<(\/?)([a-zA-Z][\w-]*)((?:\s+[^\s=>\/]+(?:="[^"]*")?)*)\s*(\/?)>/g;
    for (const m of html.matchAll(re)) {
      if (!m[2]) continue;
      const tag = m[2].toLowerCase();
      if (m[1]) { while (stack.length > 1 && stack.pop().tagName !== tag.toUpperCase()); continue; }
      const attrs = {};
      for (const a of (m[3] || '').matchAll(/([^\s=]+)(?:="([^"]*)")?/g)) attrs[a[1]] = a[2] ?? '';
      const el = stack[stack.length - 1].appendChild(new El(tag, attrs));
      if (!m[4] && !VOID.has(tag)) stack.push(el);
    }
  }
  get textContent() { return this._text; }
  set textContent(s) { this.children.forEach((c) => (c.parent = null)); this.children = []; this._text = String(s); }
  appendChild(c) { c.parent = this; this.children.push(c); return c; }
  remove() { if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; }
  get isConnected() { let e = this; while (e.parent) e = e.parent; return e.root; }
  matches(sel) {
    const m = /^([a-z]*)((?:\.[\w-]+)*)((?:\[[\w-]+(?:="[^"]*")?\])*)$/.exec(sel);
    if (!m) throw new Error(`selector not supported: ${sel}`);
    return (!m[1] || this.tagName === m[1].toUpperCase())
      && (m[2].match(/[\w-]+/g) || []).every((c) => this.cls.has(c))
      && [...m[3].matchAll(/\[([\w-]+)(?:="([^"]*)")?\]/g)].every(([, a, v]) => a in this.attrs && (v == null || this.attrs[a] === v));
  }
  querySelectorAll(sel) {
    const out = [];
    const walk = (e) => e.children.forEach((c) => { if (c.matches(sel)) out.push(c); walk(c); });
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] ?? null; }
  closest(sel) { for (let e = this; e; e = e.parent) if (e.matches(sel)) return e; return null; }
  addEventListener(type, f) { (this.listeners[type] ||= []).push(f); }
  removeEventListener() {}
  getContext() { return ctx; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 256, height: 38 }; }
  setTransform() {} focus() {} setPointerCapture() {}
  get clientWidth() { return 0; } get clientHeight() { return 0; } get scrollWidth() { return 0; }
}
const ids = {};
const byId = (id) => (ids[id] ||= Object.assign(new El('div', id === 'lens-picker' ? { hidden: '' } : {}), { root: true }));
const mem = new Map();
Object.assign(globalThis, {
  window: globalThis, addEventListener() {}, devicePixelRatio: 1,
  document: { getElementById: byId, createElement: (tag) => new El(tag), addEventListener() {}, contains: () => false },
});
Object.defineProperty(globalThis, 'localStorage', { configurable: true,
  value: { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) } });

const { createEmitter } = await import('./web/js/app/api.js');
const { initLensDock, lensBins, rampPosition } = await import('./web/js/ui/lenses.js');
const lensById = new Map(lensFile.lenses.map((l) => [l.id, l]));
const owner = world.owner;
const w = { raw: { owner, states: world.states } };
const dock = initLensDock({ lenses: lensFile, sources: [], w, onPick() {}, onBand() {} });
const state = { lens: null, band: null, selectedState: null, selectedCity: null };
const app = Object.assign(createEmitter(), { state, w, data: { states: null }, lensDock: dock, loads: [] });
let pending = null;
app.loadData = (name) => { app.loads.push(name); return new Promise((res) => (pending = res)); };
const tick = () => new Promise((r) => setTimeout(r, 0));
const habitantes = async (ok = true) => { pending(ok ? { people } : null); await tick(); await tick(); };
function setLens(ref) {
  const lens = typeof ref === 'string' ? lensById.get(ref) : ref;
  const changed = lens !== state.lens;
  state.lens = lens;
  dock.render(lens, null);
  if (changed) app.emit('lens', lens);
}
const refreshLens = () => dock.render(state.lens, null);
const select = (index) => {
  state.selectedState = index;
  app.emit('select', index == null ? null : { kind: 'state', index, info: world.states[index] });
};
const install = async () => { (await import('./web/js/ext/compare/index.js')).install(app); await tick(); };
const legend = byId('legend');
const q = (sel) => legend.querySelector(sel);
const marks = () => Object.fromEntries((q('.lg-marks')?.children ?? []).map((m) => [m.dataset.id,
  { left: m.style.left, label: m.dataset.label ?? '', hidden: m.hidden, flip: m.classList.contains('flip') }]));
const toggle = () => { const b = q('.lg-cmp-toggle'); return b && { pressed: b.attrs['aria-pressed'], busy: b.attrs['aria-busy'],
  disabled: b.disabled, title: b.title }; };
const click = (el) => q('.lg-cmp').onclick({ target: el });
const line = (cls) => { const el = q('.lg-cmp')?.querySelector(cls); return !el ? null : el.hidden ? '' : el.textContent; };
const lines = () => ({ nat: line('.nat'), here: line('.here'), sub: line('.sub') });
// The bar heights drawHist gives these counts (ui/lenses.js: sqrt scale, 38 px tall, at least 1.5 px).
const heights = (b) => b.counts.filter((c) => c).map((c) => +Math.max(1.5, Math.sqrt(c / b.max) * 36).toFixed(3));
const land = (l) => l.values.flatMap((v, c) => (v == null || owner[c] < 0 ? [] : [[v, c]]));
const top = (id) => land(lensById.get(id)).sort((a, b) => b[0] - a[0])[0][1];
const out = (x) => { console.log(JSON.stringify(x)); process.exit(0); };
"""


def drive(body: str, compare: bool = True):
    script = APP.replace("__COMPARE__", "true" if compare else "false") + body
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE and (ROOT / "sites" / "es" / "data" / "habitantes.json").exists(), "node or Spain's data missing")
class CompareExtensionTest(unittest.TestCase):
    def test_a_hover_puts_a_tick_and_a_line_and_spains_figure_has_its_own(self):
        got = drive("""
            await install();
            setLens('income');
            const before = { marks: marks(), lines: lines() };
            const cell = top('income'), mid = land(lensById.get('income')).sort((a, b) => a[0] - b[0])[2900][1];
            app.emit('hover', { cell });
            const atTop = { marks: marks(), lines: lines() };
            app.emit('hover', { cell: mid });
            const atMid = lines().here;
            app.emit('hover', { cell: owner.indexOf(-1) });  // the sea: no hex
            out({ before, atTop, atMid, sea: { marks: marks(), lines: lines() },
                  nationAt: rampPosition(lensById.get('income'), 15954).t * 100 + '%' });
        """)
        self.assertEqual(got["before"]["lines"]["nat"], "España: 15.954 € (media por habitante de los municipios con dato)")
        self.assertEqual(got["before"]["lines"]["here"], "")
        self.assertEqual(got["before"]["marks"], {"nation": {"left": got["nationAt"], "label": "ES", "hidden": False, "flip": False}})
        self.assertEqual(got["atTop"]["marks"]["here"]["left"], "100%")
        self.assertRegex(got["atTop"]["lines"]["here"], r"^Este hexágono: [\d.]+ € · el valor más alto$")
        self.assertRegex(got["atMid"], r"^Este hexágono: [\d.]+ € · por encima del 49 % de los hexágonos$")
        self.assertNotIn("here", got["sea"]["marks"])
        self.assertEqual(got["sea"]["lines"]["here"], "")

    def test_count_lenses_name_their_things_and_the_zeros_are_the_lowest(self):
        got = drive("""
            await install();
            setLens('museums');
            const l = lensById.get('museums');
            app.emit('hover', { cell: land(l).find(([v]) => v === 0)[1] });
            const zero = lines().here;
            app.emit('hover', { cell: land(l).find(([v]) => v === 1)[1] });
            out({ zero, one: lines().here, nat: lines().nat, marks: marks() });
        """)
        self.assertRegex(got["zero"], r"^Museos en este hexágono: 0 · el valor más bajo \(un \d+ % tiene lo mismo\)$")
        self.assertRegex(got["one"], r"^Museos en este hexágono: 1 · por encima del \d+ % de los hexágonos")
        self.assertEqual(got["nat"], "")  # a count lens has no figure for Spain
        self.assertEqual(list(got["marks"]), ["here"])

    def test_a_wildlife_lens_names_spains_share_of_the_land_with_a_decimal(self):
        got = drive("await install(); setLens('lynx'); out(lines().nat);")
        self.assertEqual(got, "España: 2,8 % del territorio en cuadrículas con la especie (media de los hexágonos)")

    def test_density_says_its_figure_was_made_from_the_hexes(self):
        got = drive("await install(); setLens('density'); out(lines().nat);")
        self.assertEqual(got, "España: 98,4 /km² (residentes de los hexágonos entre su tierra)")

    def test_by_resident_switches_after_the_file_is_in_and_is_remembered_then(self):
        got = drive("""
            await install();
            setLens('income');
            const l = lensById.get('income');
            const hexBars = ctxLog.bars.slice();
            app.emit('hover', { cell: top('income') - 0 });
            click(q('.lg-cmp-toggle'));
            await tick();
            const loading = { toggle: toggle(), stored: mem.get('spainciv.legendWeight') ?? null, bars: ctxLog.bars.slice() };
            app.emit('hover', { cell: land(l).sort((a, b) => a[0] - b[0])[2900][1] });
            const loadingLine = lines().here;
            await habitantes();
            const loaded = { toggle: toggle(), stored: mem.get('spainciv.legendWeight'), line: lines().here,
                             weighted: JSON.stringify(ctxLog.bars) === JSON.stringify(heights(lensBins(l, owner, { weights: people }))) };
            setLens('age');
            const age = lensById.get('age');
            const other = { toggle: toggle(), strokes: ctxLog.strokes.length,
                            weighted: JSON.stringify(ctxLog.bars) === JSON.stringify(heights(lensBins(age, owner, { weights: people }))) };
            setLens('museums');
            app.emit('hover', { cell: land(lensById.get('museums')).find(([v]) => v === 0)[1] });
            const zeros = lines().here;
            setLens('age');
            click(q('.lg-cmp-toggle'));
            await tick();
            const back = { toggle: toggle(), stored: mem.get('spainciv.legendWeight'),
                           plain: JSON.stringify(ctxLog.bars) === JSON.stringify(heights(lensBins(age, owner))) };
            out({ hexes: JSON.stringify(hexBars) === JSON.stringify(heights(lensBins(l, owner))), loading, loadingLine, loaded, other,
                  back, zeros, loads: app.loads });
        """)
        self.assertTrue(got["hexes"])
        # While habitantes.json loads the switch is busy and not pressed, nothing is stored and hexes are still counted.
        self.assertEqual(got["loading"]["toggle"]["pressed"], "false")
        self.assertEqual(got["loading"]["toggle"]["busy"], "true")
        self.assertEqual(got["loading"]["stored"], None)
        self.assertIn("de los hexágonos", got["loadingLine"])
        self.assertEqual(got["loaded"]["toggle"], {"pressed": "true", "busy": "false", "disabled": False,
                                                    "title": "Cada barra cuenta a la gente que vive en sus hexágonos (Padrón del INE)"})
        self.assertEqual(got["loaded"]["stored"], "people")
        self.assertIn("de los habitantes", got["loaded"]["line"])
        self.assertTrue(got["loaded"]["weighted"])
        # A new lens keeps the mode and has no outline.
        self.assertEqual(got["other"]["toggle"]["pressed"], "true")
        self.assertTrue(got["other"]["weighted"])
        self.assertEqual(got["other"]["strokes"], 0)
        self.assertEqual((got["back"]["toggle"]["pressed"], got["back"]["stored"]), ("false", "hexes"))
        self.assertTrue(got["back"]["plain"])
        self.assertEqual(got["loads"], ["habitantes"])  # loaded once
        self.assertRegex(got["zeros"], r"el valor más bajo \(un \d+\u00a0% de los habitantes tiene lo mismo\)$")

    def test_a_failed_load_leaves_hexes_and_says_so(self):
        got = drive("""
            await install();
            setLens('income');
            click(q('.lg-cmp-toggle'));
            await tick();
            await habitantes(false);
            const after = { toggle: toggle(), stored: mem.get('spainciv.legendWeight') ?? null };
            click(q('.lg-cmp-toggle'));
            await tick();
            out({ after, loads: app.loads.length });
        """)
        self.assertEqual(got["after"], {"toggle": {"pressed": "false", "busy": "false", "disabled": True,
                                                   "title": "No se pudieron cargar los habitantes de cada hexágono"},
                                        "stored": None})
        self.assertEqual(got["loads"], 1)

    def test_a_remembered_choice_loads_the_file_and_counts_hexes_until_then(self):
        got = drive("""
            mem.set('spainciv.legendWeight', 'people');
            setLens('income');
            await install();
            const early = toggle();
            await habitantes();
            out({ early, late: toggle(), loads: app.loads });
        """)
        self.assertEqual((got["early"]["pressed"], got["early"]["busy"]), ("false", "true"))
        self.assertEqual(got["late"]["pressed"], "true")
        self.assertEqual(got["loads"], ["habitantes"])

    def test_a_province_draws_its_outline_and_a_deselect_removes_it(self):
        got = drive("""
            await install();
            setLens('income');
            const l = lensById.get('income');
            select(6);  // Badajoz
            const cells = owner.flatMap((o, c) => (o === 6 ? [c] : []));
            const on = { strokes: ctxLog.strokes, sub: lines().sub, n: cells.length };
            select(null);
            const off = { strokes: ctxLog.strokes.length, sub: lines().sub };
            select(12);  // Ceuta: one hex
            out({ on, off, ceuta: { strokes: ctxLog.strokes.length, sub: lines().sub } });
        """)
        self.assertEqual(got["on"]["strokes"], [{"style": "rgba(10,14,20,.85)", "width": 3}, {"style": "#fff", "width": 1.25}])
        self.assertEqual(got["on"]["sub"], f"Badajoz (contorno): {got['on']['n']} hexágonos")
        self.assertEqual(got["off"], {"strokes": 0, "sub": ""})
        self.assertEqual(got["ceuta"], {"strokes": 0, "sub": "Ceuta: 1 hexágono, pocos para dibujar un contorno"})

    def test_a_province_from_a_link_has_its_outline_from_the_start(self):
        # #lens=income&state=06: main.js applies the link before the extensions install.
        got = drive("""
            setLens('income');
            state.selectedState = 6;
            await install();
            const first = { strokes: ctxLog.strokes.length, sub: lines().sub };
            setLens('age');
            out({ first, age: { strokes: ctxLog.strokes.length, sub: lines().sub } });
        """)
        self.assertEqual(got["first"]["strokes"], 2)
        self.assertTrue(got["first"]["sub"].startswith("Badajoz (contorno): "))
        self.assertEqual(got["age"]["strokes"], 2)  # a new lens keeps the selected province

    def test_a_here_tick_reads_the_value_its_lens_has_now(self):
        # refreshLens after the values are replaced (the fiesta month, the reservoirs' week): no stale tick or line.
        got = drive("""
            await install();
            const l = lensById.get('income');
            setLens(l);
            const cell = land(l).sort((a, b) => a[0] - b[0])[0][1];
            app.emit('hover', { cell });
            const before = marks().here.left;
            l.values = l.values.slice();
            l.values[cell] = l.domain[1] * 10;
            refreshLens();
            out({ before, after: marks().here, line: lines().here });
        """)
        self.assertEqual(got["before"], "0%")
        self.assertEqual(got["after"]["left"], "100%")
        self.assertTrue(got["after"]["flip"])
        self.assertTrue(got["line"].endswith("el valor más alto"))

    def test_spains_tick_beyond_the_scale_says_so(self):
        got = drive("""
            await install();
            const l = lensById.get('income');
            setLens({ ...l, id: 'far', national: l.domain[1] * 3 });
            const high = marks().nation;
            setLens({ ...l, id: 'low', national: 0 });
            out({ high, low: marks().nation });
        """)
        self.assertEqual(got["high"], {"left": "100%", "label": "≥ ES", "hidden": False, "flip": True})
        self.assertEqual((got["low"]["left"], got["low"]["label"]), ("0%", "≤ ES"))

    def test_a_reference_has_its_own_tick_and_label(self):
        got = drive("""
            await install();
            const l = lensById.get('income');
            const v = (l.domain[0] + l.domain[1]) / 2;
            setLens({ ...l, id: 'ref', reference: { value: v, label: 'plazo legal' } });
            const withRef = marks();
            setLens('income');
            const without = marks();
            const cat = lensFile.lenses.find((x) => x.format === 'category');
            setLens({ ...cat, id: 'catref', reference: { value: 1, label: 'x' } });
            out({ withRef, without, at: rampPosition(l, v).t * 100 + '%', cat: q('.lg-marks') });
        """)
        self.assertEqual(got["withRef"]["reference"], {"left": got["at"], "label": "plazo legal", "hidden": False,
                                                       "flip": False})
        self.assertIn("nation", got["withRef"])  # Spain's tick stays beside it
        self.assertNotIn("reference", got["without"])
        self.assertIsNone(got["cat"])  # a categorical lens has no ramp to mark

    def test_without_compare_a_reference_draws_nothing(self):
        got = drive("""
            await install();
            setLens({ ...lensById.get('income'), id: 'ref', reference: { value: 20000, label: 'plazo legal' } });
            out({ html: legend.innerHTML });
        """, compare=False)
        self.assertNotIn("lg-marks", got["html"])
        self.assertNotIn("plazo legal", got["html"])

    def test_a_categorical_lens_outlines_the_hovered_swatch(self):
        got = drive("""
            await install();
            const l = lensById.get('languages') || lensFile.lenses.find((x) => x.format === 'category' && !x.null_label);
            setLens(l);
            const [v0, cell0] = land(l).find(([v]) => v !== land(l)[0][0]);
            app.emit('hover', { cell: cell0 });
            const [v, cell] = land(l)[0];
            app.emit('hover', { cell });
            out({ here: legend.querySelectorAll('.lg-cat').filter((b) => b.classList.contains('here')).map((b) => +b.dataset.k),
                  k: Math.round(v), line: lines().here, marks: q('.lg-marks') });
        """)
        self.assertEqual(got["here"], [got["k"]])
        self.assertRegex(got["line"], r"^Este hexágono: .+ · (<1|>99|\d+) % de los hexágonos$")
        self.assertIsNone(got["marks"])

    def test_without_compare_the_legend_is_as_it_was(self):
        # The US page (compare off): no comparison box, no marks layer, nothing installed.
        got = drive("await install(); setLens('income'); out({ html: legend.innerHTML, hover: app.emit('hover', { cell: 0 }) });",
                    compare=False)
        self.assertNotIn("lg-cmp", got["html"])
        self.assertNotIn("lg-marks", got["html"])


if __name__ == "__main__":
    unittest.main()
