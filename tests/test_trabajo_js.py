"""The labour lenses' months in the browser (web/js/ext/trabajo/series.js): a month and its index, the year file of a
month, the `periodo` of a URL, stepping by month and by year, playing a year at a time on the same month, the change
on a year earlier and the unemployment rate kept × 10. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.js_app import READ_LENSES

NODE = shutil.which("node")

PRELUDE = """
const S = await import('./web/js/ext/trabajo/series.js');
const out = (x) => console.log(JSON.stringify(x));
const months = [];
for (let y = 2006; y <= 2026; y++) for (let m = 1; m <= 12; m++) if (y < 2026 || m <= 10) months.push(`${y}-${String(m).padStart(2, '0')}`);
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class MonthTest(unittest.TestCase):
    def test_month_and_index(self):
        got = run("out([S.monthIndex(months, '2006-01'), S.monthIndex(months, '2013-02'), S.monthIndex(months, '2026-10'),"
                  " S.monthIndex(months, '2026-11'), S.monthIndex(months, '2005-12'), months[S.monthIndex(months, '2013-02')]]);")
        self.assertEqual(got, [0, 85, 249, None, None, "2013-02"])

    def test_year_file(self):
        self.assertEqual(run("out([S.yearFile('2013-02'), S.yearFile('2026-10')]);"), ["trabajo_2013", "trabajo_2026"])

    def test_periodo_from_the_url(self):
        got = run("out(['2013-02', '2013-2', '2013-13', '2005-12', '2027-01', '', null, 'febrero'].map((v) => S.parsePeriod(v, months)));")
        self.assertEqual(got, [85, 249, 249, 249, 249, 249, 249, 249])  # anything not a month of the series: the latest
        self.assertTrue(run("out(S.isMonth('2013-02') && !S.isMonth('2013-13') && !S.isMonth('2013-2'));"))

    def test_steps_are_clamped(self):
        got = run("out([S.stepMonth(0, -1, months.length), S.stepMonth(0, 1, months.length), S.stepMonth(249, 1, months.length),"
                  " S.stepYear(85, 1, months.length), S.stepYear(85, -1, months.length), S.stepYear(5, -1, months.length),"
                  " S.stepYear(245, 1, months.length)]);")
        self.assertEqual(got, [0, 1, 249, 97, 73, 0, 249])

    def test_play_keeps_the_month_of_the_year(self):
        got = run("out([S.playFrom(85, months.length), S.playFrom(249, months.length).slice(0, 3), S.playFrom(240, months.length)]);")
        self.assertEqual(got[0], list(range(85, 250, 12)))  # Feb 2013, Feb 2014 … Feb 2026
        self.assertEqual(got[1], [9, 21, 33])  # from the last year: from October 2006
        self.assertEqual(got[2][0], 0)  # January 2026 is in the last year: from January 2006
        self.assertTrue(all(months % 12 == 0 for months in got[2]))

    def test_change_on_a_year_earlier(self):
        got = run("const s = months.map((_, i) => 1000 + i); s[30] = null;"
                  "out([S.yearOnYear(s, 5), S.yearOnYear(s, 20), S.yearOnYear(s, 42), S.yearOnYear(s, 30)]);")
        self.assertIsNone(got[0])  # no year before
        self.assertEqual(got[1], {"now": 1020, "before": 1008, "diff": 12, "share": 12 / 1008})
        self.assertIsNone(got[2])  # a year before is missing
        self.assertIsNone(got[3])

    def test_paro_is_kept_times_ten(self):
        got = run("out([S.decode('registered_unemployment', [125, null, 0]), S.decode('affiliates', [60, null])]);")
        self.assertEqual(got, [[12.5, None, 0], [60, None]])

    def test_hex_values_on_the_grid(self):
        got = run("out(S.hexValues([3, 5, 9], [10, 20, null], 6));")
        self.assertEqual(got, [None, None, None, 10, None, 20])

    def test_month_text(self):
        got = run("out([S.monthText('2026-10', 'es-ES'), S.monthText('2013-02', 'en-IE')]);")
        self.assertEqual(got, ["octubre de 2026", "February 2013"])


if __name__ == "__main__":
    unittest.main()


# The extension itself (web/js/ext/trabajo/index.js) on a stand-in for main.js's app, as tests/test_timeline_js.py
# drives the timeline: the real hash state, modes and events of app/api.js, Spain's lenses.json and trabajo files, a
# dock whose elements are plain objects, and a browser history that Back walks. The lens of a link is applied before
# the extension installs, as main.js does. `go(hash)` loads the page at a link; `paste(hash)` puts another link in
# the address bar; `back()` is the Back button;
# `hold(name)` makes a data file wait for `release(name)`, `fail(name)` makes its next load fail.
APP = """
import { readFileSync } from 'node:fs';
const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const world = read('world');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['trabajo'] } }, null);
const listeners = {};
const stack = [''];
let at = 0;
Object.assign(globalThis, {
  window: globalThis,
  addEventListener: (type, fn) => (listeners[type] ||= []).push(fn),
  removeEventListener: (type, fn) => (listeners[type] = (listeners[type] || []).filter((g) => g !== fn)),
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
  return { classes, attrs, style: {}, hidden: false, innerHTML: '', textContent: '', dataset: {},
           classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c),
                        toggle: (c, on = !classes.has(c)) => (on ? classes.add(c) : classes.delete(c), on) },
           setAttribute: (k, v) => (attrs[k] = String(v)), removeAttribute: (k) => delete attrs[k], querySelectorAll: () => [],
           querySelector: (s) => (kids.has(s) || kids.set(s, node()), kids.get(s)),
           on: [], addEventListener(type, f) { this.on.push(f); }, removeEventListener(type, f) { this.on = this.on.filter((g) => g !== f); } };
};
const { createEmitter, createHashState, createModes } = await import('./web/js/app/api.js');
const { createLensSwitch, createLensValues } = await import('./web/js/app/lensValues.js');
const lenses = read('lenses').lenses;
const fresh = Object.fromEntries(""" + READ_LENSES + """().lenses.map((l) => [l.id, l])); // with every lens's values
const lensById = new Map(lenses.map((l) => [l.id, l]));
const state = { lens: null };
const app = createEmitter();
const modes = createModes(app);
let dock = null, refreshed = 0;
// setLens as main.js has it: the two lenses keep their values in lens files, which it waits for (A178)
const lensValues = createLensValues({ fetchJSON: async (p) => read(p), owner: world.owner, byId: (id) => lensById.get(id) });
const lensSwitch = createLensSwitch({ values: lensValues, shown: () => state.lens, loading: () => url.schedule(),
  show(lens) { if (lens === state.lens) return; state.lens = lens; url.schedule(); app.emit('lens', lens); } });
const setLens = (ref) => lensSwitch.request(ref == null ? null : typeof ref === 'string' ? lensById.get(ref) || null : ref);
const url = createHashState({
  read: () => ({ lens: lensSwitch.current()?.id || null }),
  apply(p) { setLens(p.lens ? lensById.get(p.lens) || null : null); },
});
const loads = [], held = new Map(), failing = new Set();
const hold = (name) => held.set(name, null);
const release = (name) => { const r = held.get(name); held.delete(name); r?.(); };
const fail = (name) => failing.add(name);
Object.assign(app, {
  registerMode: modes.registerMode, setMode: modes.setMode, lensById, state, setLens, lensValues,
  hash: { register: url.register, update: url.schedule, value: url.value },
  w: { grid: { size: world.owner.length }, raw: { owner: world.owner, states: world.states } },
  refreshLens() { refreshed++; }, isMobile: () => false,
  async loadData(name) {
    loads.push(name);
    if (held.has(name)) await new Promise((r) => held.set(name, r));
    if (failing.delete(name)) throw new Error('offline');
    return read(name);
  },
  ui: { dock: () => (dock = node()), undock() { dock = null; } },
});
Object.defineProperty(app, 'mode', { get: () => modes.mode });
Object.defineProperty(app, 'lensLoading', { get: () => lensSwitch.loading });
const tick = () => new Promise((r) => setTimeout(r, 0));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const settle = async () => { for (let k = 0; k < 4; k++) await tick(); url.flush(); };
const go = async (hash) => { location.hash = hash; stack[at] = hash; url.applyCurrent(true); (await import('./web/js/ext/trabajo/index.js')).install(app); await settle(); };
const paste = async (hash) => { stack.splice(++at, Infinity, hash); location.hash = hash; listeners.hashchange.forEach((f) => f()); await settle(); };
const back = async () => { location.hash = stack[--at]; listeners.popstate.forEach((f) => f()); await settle(); };
const q = (s) => dock?.querySelector(s);
const shown = () => ({ hash: location.hash, mode: app.mode ?? null, lens: state.lens?.id ?? null,
                       title: q('.lens-panel-head h2')?.textContent ?? null, heading: state.lens?.heading ?? null,
                       period: state.lens?.period ?? null, latestValues: state.lens ? state.lens.values === fresh[state.lens.id].values
                         || JSON.stringify(state.lens.values) === JSON.stringify(fresh[state.lens.id].values) : null });
const out = (x) => console.log(JSON.stringify(x));
"""


def drive(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", APP + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class TrabajoPanelTest(unittest.TestCase):
    def test_a_link_with_a_month_opens_on_it_and_loads_only_its_year(self):
        got = drive("""
            await go('#lens=registered_unemployment&periodo=2013-02');
            out({ ...shown(), loads, refreshed, slider: q('.wk-slider').value });
        """)
        self.assertEqual((got["mode"], got["lens"], got["hash"]),
                         ("trabajo", "registered_unemployment", "#lens=registered_unemployment&periodo=2013-02"))
        self.assertEqual(got["loads"], ["trabajo", "trabajo_2013"])
        self.assertEqual(got["title"], "Trabajo · febrero de 2013")
        # the legend's title and the tooltip read the heading: the map's month, not lenses.json's
        self.assertEqual((got["heading"], got["period"]), ("Paro registrado · febrero de 2013", "2013-02"))
        self.assertFalse(got["latestValues"])
        self.assertGreater(got["refreshed"], 0)
        self.assertEqual(got["slider"], "85")

    def test_a_link_with_only_the_lens_opens_the_panel_on_the_latest_month(self):
        got = drive("""
            await go('#lens=affiliates');
            out({ ...shown(), loads, rate: q('[data-rate]').textContent, published: q('[data-published]').textContent });
        """)
        self.assertEqual((got["mode"], got["lens"], got["hash"]), ("trabajo", "affiliates", "#lens=affiliates"))
        self.assertEqual(got["loads"], ["trabajo"])  # the latest month is lenses.json's
        self.assertEqual(got["title"], "Trabajo · octubre de 2026")
        self.assertEqual(got["heading"], "Afiliaciones · octubre de 2026")
        self.assertTrue(got["latestValues"])
        self.assertRegex(got["published"], r"^La Seguridad Social da 22\.598\.276 afiliaciones para España: 358\.540 más")

    def test_back_to_an_entry_without_a_month_goes_to_the_latest(self):
        got = drive("""
            await go('#lens=affiliates');
            await paste('#lens=affiliates&periodo=2013-02');
            const stepped = shown();
            await back();
            out({ stepped, backed: shown() });
        """)
        self.assertEqual((got["stepped"]["title"], got["stepped"]["heading"]),
                         ("Trabajo · febrero de 2013", "Afiliaciones · febrero de 2013"))
        self.assertEqual((got["backed"]["hash"], got["backed"]["title"], got["backed"]["mode"]),
                         ("#lens=affiliates", "Trabajo · octubre de 2026", "trabajo"))
        self.assertEqual(got["backed"]["heading"], "Afiliaciones · octubre de 2026")
        self.assertTrue(got["backed"]["latestValues"])

    def test_switching_lens_keeps_the_month_and_close_restores_lenses_json(self):
        got = drive("""
            await go('#lens=registered_unemployment&periodo=2013-02');
            setLens('affiliates');
            await settle();
            const switched = shown();
            dock.on[0]({ target: { closest: (s) => (s === '[data-close]' ? {} : null) } });
            await settle();
            const restored = ['registered_unemployment', 'affiliates'].map((id) => {
              const l = lensById.get(id), f = fresh[id];
              return [l.heading === f.heading, l.national === f.national, l.period === f.period,
                      JSON.stringify(l.values) === JSON.stringify(f.values)];
            });
            out({ switched, closed: shown(), restored });
        """)
        self.assertEqual((got["switched"]["hash"], got["switched"]["mode"], got["switched"]["heading"]),
                         ("#lens=affiliates&periodo=2013-02", "trabajo", "Afiliaciones · febrero de 2013"))
        self.assertEqual((got["closed"]["mode"], got["closed"]["hash"]), (None, ""))
        self.assertEqual(got["restored"], [[True] * 4, [True] * 4])

    def test_a_year_file_loading_then_failing_then_loading_again(self):
        got = drive("""
            hold('trabajo_2013');
            await go('#lens=registered_unemployment&periodo=2013-02');
            const busy = { aria: dock.attrs['aria-busy'] ?? null, note: q('[data-note]').textContent, heading: state.lens.heading };
            fail('trabajo_2013');
            release('trabajo_2013');
            await settle();
            const failed = { aria: dock.attrs['aria-busy'] ?? null, note: q('[data-note]').textContent, heading: state.lens.heading };
            await paste('#lens=registered_unemployment&periodo=2013-03');
            out({ busy, failed, again: shown(), note: q('[data-note]').textContent, loads });
        """)
        self.assertEqual(got["busy"], {"aria": "true", "note": "Cargando 2013…", "heading": "Paro registrado · octubre de 2026"})
        self.assertEqual(got["failed"]["aria"], None)
        self.assertRegex(got["failed"]["note"], "^No se han podido cargar los meses de 2013")
        self.assertEqual(got["failed"]["heading"], "Paro registrado · octubre de 2026")  # the map stays on its month
        self.assertEqual(got["loads"], ["trabajo", "trabajo_2013", "trabajo_2013"])  # tried again
        self.assertEqual((got["again"]["heading"], got["note"]), ("Paro registrado · marzo de 2013", ""))

    def test_play_waits_for_each_year_and_stops_on_input(self):
        got = drive("""
            await go('#lens=registered_unemployment&periodo=2013-02');
            hold('trabajo_2014');
            q('[data-play]').onclick();
            await settle();
            const first = { title: q('.lens-panel-head h2').textContent, play: q('[data-play]').attrs['aria-pressed'] };
            await wait(1000);
            const waiting = { title: q('.lens-panel-head h2').textContent, heading: state.lens.heading, busy: dock.attrs['aria-busy'] ?? null };
            await wait(1000);
            const still = q('.lens-panel-head h2').textContent;
            release('trabajo_2014');
            await settle();
            const loaded = state.lens.heading;
            listeners.pointerdown.forEach((f) => f({ target: { closest: () => null } }));
            await wait(1000);
            out({ first, waiting, still, loaded, stopped: { title: q('.lens-panel-head h2').textContent, play: q('[data-play]').attrs['aria-pressed'],
                  text: q('[data-play]').innerHTML }, ahead: loads.includes('trabajo_2015') });
        """)
        self.assertEqual(got["first"], {"title": "Trabajo · febrero de 2013", "play": "true"})
        self.assertEqual(got["waiting"], {"title": "Trabajo · febrero de 2014", "heading": "Paro registrado · febrero de 2013",
                                          "busy": "true"})
        self.assertEqual(got["still"], "Trabajo · febrero de 2014")  # no step on while 2014 is not in
        self.assertEqual(got["loaded"], "Paro registrado · febrero de 2014")
        self.assertTrue(got["ahead"])  # 2015 fetched ahead
        self.assertEqual(got["stopped"], {"title": "Trabajo · febrero de 2014", "play": "false",
                                          "text": '<span aria-hidden="true">▶</span> Año a año'})

    def test_four_times_faster_waits_a_quarter_once_the_year_is_in(self):
        got = drive("""
            const P = await import('./web/js/ext/playback.js');
            await go('#lens=registered_unemployment&periodo=2013-02');
            hold('trabajo_2014');
            P.setSpeed(4);
            const real = setTimeout, waits = [];
            globalThis.setTimeout = (f, ms = 0, ...a) => (waits.push(ms), real(f, ms, ...a));
            q('[data-play]').onclick();
            const title = () => q('.lens-panel-head h2').textContent;
            const until = async (ok) => { for (let k = 0; k < 2000 && !ok(); k++) await wait(2); };
            await until(() => title() === 'Trabajo · febrero de 2014');
            await wait(100);
            const armed = waits.filter((ms) => ms === 225).length; // no play wait while 2014's file is out
            release('trabajo_2014');
            await until(() => title() === 'Trabajo · febrero de 2015');
            q('[data-play]').onclick();
            globalThis.setTimeout = real;
            out({ armed, after: waits.filter((ms) => ms === 225).length, full: waits.includes(900), title: title() });
        """)
        self.assertEqual(got["armed"], 1)  # the wait after 2013-02, then none until 2014 is in
        # 900 ms / 4, never 900: after 2013, 2014 and 2015, each armed as soon as its year is on screen
        self.assertEqual((got["after"], got["full"]), (3, False))
        self.assertEqual(got["title"], "Trabajo · febrero de 2015")

    def test_a_click_on_a_hex_adds_its_province_as_a_rate(self):
        got = drive("""
            await go('#lens=affiliates&periodo=2013-02');
            const toledo = world.states.findIndex((s) => s.fips === '45');
            const taken = app.emit('mapclick', { state: toledo });
            // the dot is Spain's rate on the axis the province's line widened
            const S = await import('./web/js/ext/trabajo/series.js'), doc = read('trabajo'), i = doc.months.indexOf('2013-02');
            const spain = S.rates(doc.series.affiliates.nation, doc.residents.nation, doc.months);
            const prov = S.rates(doc.series.affiliates.provinces['45'], doc.residents.provinces['45'], doc.months);
            const axis = S.niceAxis([...spain, ...prov], false), want = 8 + (1 - (spain[i] - axis.lo) / (axis.hi - axis.lo)) * 94;
            out({ taken, box: q('[data-prov]').innerHTML, hidden: q('[data-prov]').hidden, hint: q('[data-prov-hint]').hidden,
                  line: q('[data-prov-line]').attrs.d.length > 100, dot: +q('[data-dot]').attrs.cy, want, lo: axis.lo });
        """)
        self.assertAlmostEqual(got["dot"], got["want"], places=6)
        self.assertEqual(got["lo"], 30)  # Toledo's 40 in 2013 widens Spain's 50 to 70 axis
        self.assertFalse(got["taken"])  # on a desktop the city panel opens too
        self.assertFalse(got["hidden"])
        self.assertTrue(got["hint"] and got["line"])
        self.assertRegex(got["box"], r"Toledo[\s\S]*<b>\d+</b> por cada 100 residentes de 15 a 64 años · [\d.]+ afiliaciones")


@unittest.skipUnless(NODE, "node is not installed")
class AxisTest(unittest.TestCase):
    def test_round_ticks_and_rates(self):
        got = run("out([S.niceAxis([7.3, 16.2], true), S.niceAxis([49.6, 68.1], false), S.niceAxis([0.4, 0.9], true),"
                  " S.rates([10, null, 30], {'2006': 100, '2007': 200}, ['2006-01', '2006-02', '2007-01'])]);")
        self.assertEqual(got[0], {"lo": 0, "hi": 20, "ticks": [0, 10, 20]})
        self.assertEqual(got[1], {"lo": 40, "hi": 70, "ticks": [40, 50, 60, 70]})
        self.assertEqual(got[2]["ticks"][0], 0)
        self.assertEqual(got[3], [10, None, 15])
