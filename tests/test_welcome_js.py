"""«Por dónde empezar» (web/js/ext/welcome, DECISIONS A113, E327, E328) and the help dialog's added buttons
(web/js/app/help.js addAction): which doors show, when the card opens by itself, the "seen" mark, and the dialog's
keyboard (focus, Tab, Esc, keys kept from the map). Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.dom_shim import DOM

NODE = shutil.which("node")

# Spain with the welcome on; an app with the three targets (game, advisor modes; the mudarte lens), whose calls are
# recorded in `calls`; a help stand-in that records its action; storage in a Map.
PRELUDE = DOM + """
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { id: 'es', product: 'spainciv', lang: LANG, welcome: true } }, null);
const M = await import('./web/js/ext/welcome/model.js');
const W = await import('./web/js/ext/welcome/index.js');
const { createEmitter } = await import('./web/js/app/api.js');
const mem = new Map();
const storage = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)) };
const broken = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
const makeApp = (have = ['game', 'mudarte', 'advisor']) => {
  const app = createEmitter();
  app.calls = [];
  app.actions = [];
  const mudarte = { id: 'mudarte' };
  app.lensById = new Map(have.includes('mudarte') ? [['mudarte', mudarte]] : []);
  app.hasMode = (m) => have.includes(m);
  app.setMode = (m, p) => app.calls.push(['setMode', m, p ?? null]);
  app.setLens = (l) => app.calls.push(['setLens', l?.id]);
  app.help = { addAction: (a) => (app.actions.push(a), {}) };
  return app;
};
const card = () => document.querySelector('.welcome-card');
const modal = () => document.querySelector('.welcome');
"""


def run(script: str, lang: str = "es", storage: str = "storage"):
    js = PRELUDE.replace("LANG", json.dumps(lang)) + f"globalThis.localStorage = {storage};\n" + script
    out = subprocess.run([NODE, "--input-type=module", "-e", js], cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class WelcomeModelTest(unittest.TestCase):
    def test_a_link_with_a_view_has_state_and_the_language_alone_does_not(self):
        got = run("out(['', '#', '#lang=en', '#lens=income', '#juego', '#at=1,2,3', '#lang=en&lens=income'].map(M.linkHasState));")
        self.assertEqual(got, [False, False, False, True, True, True, True])

    def test_seen_and_remember_with_storage_that_works_and_that_throws(self):
        got = run("""
            const before = M.seen(storage, 'spainciv');
            M.remember(storage, 'spainciv');
            M.remember(broken, 'spainciv');
            out({ before, after: M.seen(storage, 'spainciv'), stored: mem.get('spainciv.welcome'), key: M.storeKey('spainciv'),
                  broken: M.seen(broken, 'spainciv'), none: M.seen(null, 'spainciv'), other: M.seen(storage, 'usaciv') });
        """)
        self.assertEqual(got, {"before": False, "after": True, "stored": str(1), "key": "spainciv.welcome",
                               "broken": False, "none": False, "other": False})

    def test_doors_follow_what_the_map_has_in_order(self):
        got = run("""
            const ids = (have) => M.doors(makeApp(have)).map((d) => d.id);
            const all = M.doors(makeApp());
            out({ all: all.map((d) => [d.id, d.title, d.body.length > 20]),
                  noGame: ids(['mudarte', 'advisor']), noLens: ids(['game', 'advisor']), noAdv: ids(['game', 'mudarte']), none: ids([]) });
        """)
        self.assertEqual(got["all"], [["game", "Adivina el hexágono", True], ["mudarte", "¿Dónde te mudarías?", True],
                                      ["advisors", "Consejeros", True]])
        self.assertEqual((got["noGame"], got["noLens"], got["noAdv"], got["none"]),
                         (["mudarte", "advisors"], ["game", "advisors"], ["game", "mudarte"], []))

    def test_should_show(self):
        got = run("""
            const doors = M.doors(makeApp());
            const base = { flag: true, hash: '', storage, product: 'spainciv', doors };
            const a = M.shouldShow(base);
            const flagOff = M.shouldShow({ ...base, flag: false });
            const link = M.shouldShow({ ...base, hash: '#lens=income' });
            const lang = M.shouldShow({ ...base, hash: '#lang=en' });
            const noDoors = M.shouldShow({ ...base, doors: [] });
            const noStorage = M.shouldShow({ ...base, storage: broken });
            M.remember(storage, 'spainciv');
            out([a, flagOff, link, lang, noDoors, noStorage, M.shouldShow(base)]);
        """)
        self.assertEqual(got, [True, False, False, True, False, True, False])

    def test_english_doors(self):
        got = run("out(M.doors(makeApp()).map((d) => d.title));", lang="en")
        self.assertEqual(got, ["Guess the hex", "Where would you move?", "Advisors"])


@unittest.skipUnless(NODE, "node is not installed")
class WelcomeCardTest(unittest.TestCase):
    def test_a_plain_visit_shows_an_accessible_dialog_with_three_doors(self):
        got = run("""
            const app = makeApp();
            W.install(app);
            const before = !!modal();
            app.emit('extensions', []);
            const c = card();
            out({ before, hidden: modal().hidden, role: c.getAttribute('role'), modal: c.getAttribute('aria-modal'),
                  labelled: c.getAttribute('aria-labelledby'), title: document.getElementById('welcome-title')?.text,
                  described: document.getElementById(c.getAttribute('aria-describedby'))?.text,
                  doors: c.querySelectorAll('.wc-door').map((b) => b.dataset.door),
                  focus: document.activeElement === c.querySelector('.wc-door'), actions: app.actions.length,
                  again: app.actions[0]?.label, stored: mem.size });
        """)
        self.assertFalse(got["before"])
        self.assertFalse(got["hidden"])
        self.assertEqual((got["role"], got["modal"], got["labelled"]), ("dialog", "true", "welcome-title"))
        self.assertEqual(got["title"], "Por dónde empezar")
        self.assertTrue(got["described"].startswith("España entera en hexágonos de 10 km"))
        self.assertEqual(got["doors"], ["game", "mudarte", "advisors"])
        self.assertTrue(got["focus"])
        self.assertEqual((got["actions"], got["again"]), (1, "Ver otra vez «Por dónde empezar»"))
        self.assertEqual(got["stored"], 0)  # shown is not seen: only closing marks it

    def test_before_the_doors_two_lines_say_how_the_lenses_and_the_panel_work(self):
        # E327 as revised: the card named three doors but never said what a lens or the panel is.
        for lang, first in (("es", "<b>Lentes</b>: la barra de abajo"), ("en", "<b>Lenses</b>: the bar at the bottom")):
            got = run("""
                const app = makeApp();
                W.install(app);
                app.emit('extensions', []);
                const c = card();
                out({ order: c.children.map((x) => x.className || x.tagName), how: c.querySelector('.wc-how').children.map((li) => li.innerHTML) });
            """, lang)
            self.assertEqual(got["order"][2:5], ["wc-lead", "wc-how", "wc-doors"])
            self.assertEqual(len(got["how"]), 2)
            self.assertTrue(got["how"][0].startswith(first), got["how"][0])

    def test_escape_closes_keeps_the_key_from_the_map_and_marks_it_seen(self):
        got = run("""
            const app = makeApp();
            const before = el('button');
            body.appendChild(before);
            before.focus();
            W.install(app);
            app.emit('extensions', []);
            let mapSaw = 0;
            window.addEventListener('keydown', () => mapSaw++); // main.js's shortcuts
            const w = fire(document.activeElement, 'keydown', { key: 'w' });
            const esc = fire(document.activeElement, 'keydown', { key: 'Escape' });
            out({ w: w.stopped, esc: [esc.stopped, esc.defaultPrevented], mapSaw, hidden: modal().hidden,
                  back: document.activeElement === before, stored: mem.get('spainciv.welcome'), calls: app.calls });
        """)
        self.assertTrue(got["w"])
        self.assertEqual(got["esc"], [True, True])
        self.assertEqual(got["mapSaw"], 0)
        self.assertTrue(got["hidden"])
        self.assertTrue(got["back"])
        self.assertEqual(got["stored"], "1")
        self.assertEqual(got["calls"], [])

    def test_keys_stay_with_the_card_when_focus_fell_to_the_page(self):
        # A click on the card's text leaves focus on the body: keys still stop at the card, Esc still closes it, and Tab
        # goes back into it.
        got = run("""
            const app = makeApp();
            W.install(app);
            app.emit('extensions', []);
            let mapSaw = 0;
            window.addEventListener('keydown', () => mapSaw++);
            body.focus();
            const keys = ['w', '?', 'l'].map((key) => fire(body, 'keydown', { key }).stopped);
            const mapBefore = mapSaw;
            const tab = fire(body, 'keydown', { key: 'Tab' });
            const inCard = card().contains(document.activeElement);
            body.focus();
            const back = fire(body, 'keydown', { key: 'Tab', shiftKey: true });
            const last = document.activeElement === card().querySelector('.wc-map');
            body.focus();
            fire(body, 'keydown', { key: 'Escape' });
            const hidden = modal().hidden;
            const after = fire(body, 'keydown', { key: 'w' }).stopped;
            out({ keys, mapSaw: mapBefore, tab: tab.defaultPrevented, inCard, back: back.defaultPrevented, last, hidden, after,
                  mapAfter: mapSaw });
        """)
        self.assertEqual(got["keys"], [True, True, True])
        self.assertEqual(got["mapSaw"], 0)
        self.assertTrue(got["tab"] and got["inCard"])
        self.assertTrue(got["back"] and got["last"])
        self.assertTrue(got["hidden"])
        self.assertFalse(got["after"])  # closed: the map has its keys back
        self.assertEqual(got["mapAfter"], 1)

    def test_reopened_from_help_focus_goes_to_the_help_button_not_into_the_hidden_help(self):
        got = run("""
            const app = makeApp();
            const helpBtn = el('button', { id: 'btn-help' });
            const help = el('div', { id: 'help' });
            const action = el('button', { class: 'help-action' });
            help.appendChild(action);
            body.append(helpBtn, help);
            W.install(app);
            action.focus();
            help.setAttribute('hidden', '');  // the help dialog closed itself before running the action
            app.actions[0].onClick();
            card().querySelector('.wc-close').click();
            const res = { help: document.activeElement === helpBtn };
            body.focus();
            app.actions[0].onClick();
            card().querySelector('.wc-map').click();
            res.page = document.activeElement === body;  // it opened with focus nowhere: it goes back to the page
            out(res);
        """)
        self.assertEqual(got, {"help": True, "page": True})

    def test_each_door_closes_the_card_and_opens_its_target(self):
        got = run("""
            const res = {};
            for (const id of ['game', 'mudarte', 'advisors']) {
              mem.clear();
              document.body.children.slice().forEach((c) => c.remove());
              const app = makeApp();
              W.install(app);
              app.emit('extensions', []);
              card().querySelector(`[data-door="${id}"]`).click();
              res[id] = { calls: app.calls, hidden: modal().hidden, stored: mem.get('spainciv.welcome') };
            }
            out(res);
        """)
        self.assertEqual(got["game"]["calls"], [["setMode", "game", None]])
        self.assertEqual(got["mudarte"]["calls"], [["setLens", "mudarte"]])
        self.assertEqual(got["advisors"]["calls"], [["setMode", "advisor", {}]])
        for door in got.values():
            self.assertTrue(door["hidden"])
            self.assertEqual(door["stored"], "1")

    def test_tab_stays_inside_the_card(self):
        got = run("""
            const app = makeApp();
            W.install(app);
            app.emit('extensions', []);
            const stops = card().querySelectorAll('button');
            stops.at(-1).focus();
            const t = fire(stops.at(-1), 'keydown', { key: 'Tab' });
            const first = document.activeElement === stops[0];
            fire(stops[0], 'keydown', { key: 'Tab', shiftKey: true });
            out({ prevented: t.defaultPrevented, first, last: document.activeElement === stops.at(-1),
                  stops: stops.map((b) => b.className) });
        """)
        self.assertTrue(got["prevented"])
        self.assertTrue(got["first"])
        self.assertTrue(got["last"])
        self.assertEqual(got["stops"], ["icon-btn wc-close", "wc-door", "wc-door", "wc-door", "btn wc-map"])

    def test_the_close_buttons_and_the_backdrop_close_it(self):
        got = run("""
            const app = makeApp();
            W.install(app);
            const res = [];
            app.emit('extensions', []);
            card().querySelector('.wc-close').click(); res.push(modal().hidden);
            app.actions[0].onClick(); res.push(modal().hidden);
            card().querySelector('.wc-map').click(); res.push(modal().hidden);
            app.actions[0].onClick();
            fire(card(), 'click'); res.push(modal().hidden); // a click on the card itself does not close it
            fire(modal(), 'click'); res.push(modal().hidden);
            out({ res, cards: document.querySelectorAll('.welcome').length });
        """)
        self.assertEqual(got["res"], [True, False, True, False, True])
        self.assertEqual(got["cards"], 1)  # reopening rebuilds the one card

    def test_a_link_with_a_view_shows_nothing_and_stores_nothing_but_help_reopens_it(self):
        got = run("""
            location.hash = '#lens=income';
            const app = makeApp();
            W.install(app);
            app.emit('extensions', []);
            const shown = !!modal();
            app.actions[0].onClick();
            out({ shown, stored: mem.size, reopened: modal() && !modal().hidden, actions: app.actions.length });
        """)
        self.assertEqual(got, {"shown": False, "stored": 0, "reopened": True, "actions": 1})

    def test_seen_before_shows_nothing(self):
        got = run("""
            M.remember(storage, 'spainciv');
            const app = makeApp();
            W.install(app);
            app.emit('extensions', []);
            out(!!modal());
        """)
        self.assertFalse(got)

    def test_blocked_storage_still_shows_and_closes(self):
        got = run("""
            const app = makeApp();
            W.install(app);
            app.emit('extensions', []);
            const shown = !modal().hidden;
            fire(document.activeElement, 'keydown', { key: 'Escape' });
            out([shown, modal().hidden]);
        """, storage="broken")
        self.assertEqual(got, [True, True])

    def test_nothing_without_the_flag_or_without_doors(self):
        got = run("""
            setCountry({ country: { id: 'es', product: 'spainciv', lang: 'es' } }, null);
            const off = makeApp();
            const r = W.install(off);
            off.emit('extensions', []);
            setCountry({ country: { id: 'es', product: 'spainciv', lang: 'es', welcome: true } }, null);
            const empty = makeApp([]);
            W.install(empty);
            empty.emit('extensions', []);
            const reopen = empty.actions[0].onClick();
            out({ r, offActions: off.actions.length, card: !!modal(), reopen });
        """)
        self.assertEqual(got, {"r": None, "offActions": 0, "card": False, "reopen": False})


# The help dialog: a modal holding a card; initHelp writes the card's markup with innerHTML, which this DOM does not
# parse, so the close button it would write is put in the card beforehand.
HELP = """
const help = el('div', { id: 'help', class: 'modal' });
const hcard = el('div', { class: 'help-card' });
const xbtn = el('button', { 'data-close': '' });
hcard.appendChild(xbtn);
help.appendChild(hcard);
help.hidden = true;
body.appendChild(help);
const opener = el('button');
body.appendChild(opener);
const { initHelp } = await import('./web/js/app/help.js');
const h = initHelp();
"""


@unittest.skipUnless(NODE, "node is not installed")
class HelpActionTest(unittest.TestCase):
    def test_tab_without_actions_stays_on_the_close_button(self):
        got = run(HELP + """
            opener.focus(); h.open();
            const t = fire(xbtn, 'keydown', { key: 'Tab' });
            const s = fire(xbtn, 'keydown', { key: 'Tab', shiftKey: true });
            out([t.defaultPrevented, s.defaultPrevented, document.activeElement === xbtn, hcard.querySelectorAll('.help-actions').length]);
        """)
        self.assertEqual(got, [True, True, True, 0])

    def test_an_action_closes_help_runs_and_is_reached_with_tab(self):
        got = run(HELP + """
            let ran = 0, focusAtRun = null;
            const b = h.addAction({ label: 'Otra vez', onClick: () => { ran++; focusAtRun = document.activeElement; } });
            opener.focus(); h.open();
            fire(xbtn, 'keydown', { key: 'Tab' });
            const onAction = document.activeElement === b;
            fire(b, 'keydown', { key: 'Tab' });
            const backToClose = document.activeElement === xbtn;
            fire(xbtn, 'keydown', { key: 'Tab', shiftKey: true });
            const shiftToAction = document.activeElement === b;
            b.click();
            out({ onAction, backToClose, shiftToAction, ran, closed: help.hidden, focusAtRun: focusAtRun === opener,
                  label: b.textContent, inFoot: b.parentNode.className, type: b.type });
        """)
        self.assertEqual(got, {"onAction": True, "backToClose": True, "shiftToAction": True, "ran": 1, "closed": True,
                               "focusAtRun": True, "label": "Otra vez", "inFoot": "help-actions", "type": "button"})


@unittest.skipUnless(NODE, "node is not installed")
class HelpFootTest(unittest.TestCase):
    def test_the_foot_links_the_unciv_and_agents_pages_of_a_country_that_has_them(self):
        got = run("""
            setCountry({ country: { id: 'es', product: 'spainciv', lang: 'es', play: 'jugar.html', agents: 'agentes.html' } }, null);
        """ + HELP + """
            const withPages = hcard.innerHTML;
            setCountry({ country: { id: 'es', product: 'spainciv', lang: 'es' } }, null);
            initHelp();
            out({ unciv: withPages.includes('<a href="jugar.html">Jugar en Unciv</a>'),
                  agents: withPages.includes('por MCP: <a href="agentes.html">Agentes</a>.'), without: hcard.innerHTML.includes('MCP') });
        """)
        self.assertEqual(got, {"unciv": True, "agents": True, "without": False})


if __name__ == "__main__":
    unittest.main()
