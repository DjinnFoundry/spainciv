"""The wheat silos lens in the browser (web/js/ext/silos): model.js against Spain's silos.json, and index.js driven in
node on the stand-in app of tests/js_app.py (the hash round trip with the defaults left out, no install without the
file, its place after the battles, the tooltip text, play without history entries). Run with node; skipped without
it."""

import json
import unittest
from collections import Counter

from pipeline.core.paths import ROOT
from tests.js_app import NODE, app_script, run as run_app

DATA = ROOT / "sites" / "es" / "data"
PRELUDE = """
import { readFileSync } from 'node:fs';
const M = await import('./web/js/ext/silos/model.js');
const doc = JSON.parse(readFileSync('sites/es/data/silos.json', 'utf8'));
const owner = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8')).owner;
const P = M.pack(doc.units);
const out = (x) => console.log(JSON.stringify(x));
"""


def run(body: str):
    return run_app(PRELUDE + body)


def doc():
    return json.loads((DATA / "silos.json").read_text())


def counts(d, year, keep=lambda k: True):
    u = d["units"]
    return dict(Counter(c for c, y, k in zip(u["cell"], u["year"], u["kind"]) if y <= year and keep(k)))


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_cumulative_counts_per_hex(self):
        got = run("out([1955, 1970, 1990].map((y) => { const l = M.layer(P, owner.length, y); return [l.total, l.count]; }));")
        d = doc()
        for (total, count), year in zip(got, (1955, 1970, 1990)):
            want = counts(d, year)
            self.assertEqual({c: v for c, v in enumerate(count) if v}, want)
            self.assertEqual(total, sum(want.values()))
        self.assertEqual(got[-1][0], len(d["units"]["qid"]))
        self.assertEqual(max(v for v in got[-1][1] if v), d["domain_max"])  # the ramp's domain is the last year's

    def test_the_kind_filter(self):
        got = run("out(['silos', 'graneros'].map((k) => M.layer(P, owner.length, 1990, k).count));")
        d = doc()
        self.assertEqual({c: v for c, v in enumerate(got[0]) if v}, counts(d, 1990, lambda k: k != "g"))  # castles are silos
        self.assertEqual({c: v for c, v in enumerate(got[1]) if v}, counts(d, 1990, lambda k: k == "g"))

    def test_the_strip_and_the_decades(self):
        got = run("out({ strip: M.strip(doc.by_year, doc.years), decades: M.decades(doc.by_year), y57: M.ofYear(P, 1957).length });")
        d = doc()
        self.assertEqual(sum(got["strip"]["silos"]) + sum(got["strip"]["graneros"]), len(d["units"]["qid"]))
        self.assertEqual(len(got["strip"]["silos"]), d["years"][1] - d["years"][0] + 1)
        self.assertEqual(dict(map(tuple, got["decades"])), dict(Counter(y // 10 * 10 for y in d["units"]["year"])))
        self.assertEqual(got["y57"], d["units"]["year"].count(1957))

    def test_url_values(self):
        got = run("out([M.parseYear('1960', doc.years), M.parseYear('1939', doc.years), M.parseYear('19600', doc.years), "
                  "M.parseKind('graneros'), M.parseKind('castillos'), M.parseKind(null)]);")
        self.assertEqual(got, [1960, None, None, "graneros", None, None])


# The stand-in app's addLens records its options, so a test sees where the lens goes.
RECORD = """
const added = [];
const addLens = app.addLens;
app.addLens = (lens, opts) => { added.push(opts ?? null); addLens(lens, opts); };
const shown = () => ({ hash: location.hash, entries: stack.length, mode: app.mode, lens: state.lens?.name ?? null,
                       year: dock?.querySelector('.tl-y')?.textContent ?? null });
"""

PLAY = """
const Play = await import('./web/js/ext/playback.js');
Play.setSpeed(4);
const docOn = {};
Object.assign(document, { addEventListener: (t, f) => (docOn[t] = f), removeEventListener: (t) => delete docOn[t] });
const toggle = () => dock.querySelector('[data-play]').onclick();
const playing = () => dock.querySelector('[data-play]').attrs['aria-pressed'];
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (ok) => { for (let k = 0; k < 2500 && !ok(); k++) await wait(2); };
"""


def drive(body: str, data=("silos",)):
    return run_app(app_script("silos", list(data)) + RECORD + body)


@unittest.skipUnless(NODE, "node is not installed")
class LensTest(unittest.TestCase):
    def test_no_install_without_the_file(self):
        got = drive("await go(''); out({ lens: lensById.has('silos'), added: added.length });", data=("batallas",))
        self.assertEqual(got, {"lens": False, "added": 0})

    def test_placed_after_the_battles_in_their_group_with_its_own_icon(self):
        got = drive("""
            await go('');
            const l = lensById.get('silos');
            out({ after: added[0].after, group: l.group, icon: l.icon, note: l.note, loading: l.null_label,
                  empty: l.values.every((v) => v === null) });
        """)
        self.assertEqual((got["group"], got["icon"]), ("heritage", "l-silo"))
        self.assertEqual(got["after"], "castles")  # the stand-in has no battles lens: the castles are the anchor
        self.assertEqual(got["note"], "Dónde guardaba el trigo el Estado desde los años cuarenta; lo que se siembra hoy está en «Cultivos».")
        self.assertEqual((got["loading"], got["empty"]), ("Cargando los silos…", True))

    def test_after_the_battles_when_the_map_has_them(self):
        got = drive("lensById.set('batallas', { id: 'batallas', group: 'heritage' }); await go(''); out(added[0].after);")
        self.assertEqual(got, "batallas")

    def test_opens_on_the_last_year_and_leaves_the_defaults_out(self):
        got = drive("""
            await go('');
            setLens('silos');
            await settle();
            const opened = shown();
            dock.querySelector('.tl-prev').onclick();
            await settle();
            const prev = shown();
            await paste(`${location.hash}&silos_tipo=graneros`);
            const kind = { ...shown(), name: lensById.get('silos').name };
            await back();
            out({ opened, prev, kind, backed: { ...shown(), name: lensById.get('silos').name } });
        """)
        last = doc()["years"][1]
        self.assertEqual((got["opened"]["hash"], got["opened"]["year"]), ("#lens=silos", str(last)))
        self.assertEqual((got["prev"]["hash"], got["prev"]["entries"]), (f"#lens=silos&silos_anio={last - 1}", 3))  # a manual change is a new entry
        self.assertEqual(got["kind"]["hash"], f"#lens=silos&silos_anio={last - 1}&silos_tipo=graneros")
        self.assertEqual(got["kind"]["name"], f"Graneros hasta {last - 1}")
        self.assertEqual((got["backed"]["hash"], got["backed"]["name"]), (f"#lens=silos&silos_anio={last - 1}", f"Silos y graneros hasta {last - 1}"))

    def test_another_link_does_not_open_the_panel(self):
        # A link without the silos keys (another extension's, pasted in the address bar) leaves the panel closed.
        got = drive("""
            await go('');
            await paste('#juego=1&x=1');
            out({ mode: app.mode ?? null, lens: state.lens?.id ?? null });
        """)
        self.assertEqual(got, {"mode": None, "lens": None})

    def test_a_pasted_link_without_its_keys_leaves_the_panel_closed(self):
        # Every registered key hears every link; one without this panel's keys (a city, say) on a closed panel used
        # to open it, so pasting a city link or going Back put the map on «silos».
        got = drive("""
            await go('#lens=density');
            await paste('#city=28079');
            const pasted = shown();
            await back();
            out({ pasted, backed: shown() });
        """)
        self.assertEqual(got["pasted"]["mode"], None, got)
        self.assertNotIn("silos", got["pasted"]["hash"])
        self.assertEqual(got["backed"]["mode"], None)

    def test_a_link_round_trip(self):
        got = drive("""
            await go('#lens=silos&silos_anio=1960&silos_tipo=silos');
            const opened = { ...shown(), name: lensById.get('silos').name, total: lensById.get('silos').values.filter(Boolean).length };
            await paste('#lens=silos&silos_anio=1300');
            out({ opened, bad: shown() });
        """)
        self.assertEqual((got["opened"]["hash"], got["opened"]["year"], got["opened"]["name"]),
                         ("#lens=silos&silos_anio=1960&silos_tipo=silos", "1960", "Silos hasta 1960"))
        self.assertEqual(got["opened"]["total"], len(counts(doc(), 1960, lambda k: k != "g")))
        self.assertEqual(got["bad"]["year"], "1960")  # a year outside the range is not taken

    def test_a_cold_link_with_a_year_outside_the_file(self):
        # Before the file arrives a year is only checked to be four digits; once it is in, one outside its years is
        # dropped and the URL says what is on screen.
        last = doc()["years"][1]
        for year in ("2020", "1000"):
            with self.subTest(year):
                got = drive(f"""
                    await go('#lens=silos&silos_anio={year}');
                    out({{ ...shown(), name: lensById.get('silos').name, slider: dock.querySelector('.tl-slider').value }});
                """)
                self.assertEqual((got["hash"], got["year"], got["slider"], got["name"]),
                                 ("#lens=silos", str(last), str(last), f"Silos y graneros hasta {last}"))

    def test_the_tooltip_text(self):
        got = drive("""
            const { unitText } = await import('./web/js/ext/silos/index.js');
            await go('#lens=silos');
            const d = JSON.parse((await import('node:fs')).readFileSync('sites/es/data/silos.json', 'utf8'));
            const idx = (q) => d.units.qid.indexOf(q);
            out(['Q99938175', 'Q99302321', 'Q99765475', 'Q99437890', 'Q99231653'].map((q) => unitText(d, idx(q)))
              .concat(lensById.get('silos').names[idx('Q99938175')]));
        """)
        aliud, badajoz, malaga, lerma, used, name = got
        self.assertEqual(aliud, "Silo de Aliud: silo tipo T, 1985, del FEGA, a la venta: 30.000 t")
        self.assertEqual(name, aliud)
        self.assertTrue(badajoz.startswith("Silo de Badajoz: silo tipo B, 1965, 1400 m² de planta, del FEGA, a la venta: 10.000 t entre sus 2 silos"), badajoz)
        self.assertIn("derribado", malaga)
        # Lerma: two units, two deeds that name both; Used: one unit, two deeds.
        self.assertTrue(lerma.endswith("una de las 2 unidades de la localidad que vendió el FEGA, en 2020 y 2021"), lerma)
        self.assertTrue(used.endswith("vendido por el FEGA en 2017 y 2022"), used)

    def test_the_key_and_the_tooltip_follow_the_kind(self):
        got = drive("""
            await go('#lens=silos&silos_anio=1967&silos_tipo=graneros');
            const l = lensById.get('silos');
            out({ unit: l.unit, one: l.unit_one, none: l.null_label, key: dock.querySelector('.pk-key')?.querySelector('.pk-cap')?.textContent ?? null });
        """)
        self.assertEqual((got["unit"], got["one"], got["none"], got["key"]), ("graneros", "granero", "Ningún granero", "Graneros por hexágono"))

    def test_the_panel_text(self):
        got = drive("""
            await go('#lens=silos&silos_anio=1940');
            const one = dock.querySelector('.sl-sum').textContent;
            await paste('#lens=silos&silos_anio=1950');
            out({ one, many: dock.querySelector('.sl-sum').textContent, html: dock.innerHTML });
        """)
        self.assertEqual(got["one"], "Hasta 1940 se había puesto en servicio un silo o granero.")
        n = sum(counts(doc(), 1950).values())
        self.assertEqual(got["many"], f"Hasta 1950 se habían puesto en servicio {n} silos y graneros.")  # 17: exact, no word
        html = got["html"]
        # FEGA's own count under its table, 80: «ochenta», not a count of ours.
        self.assertIn("Desde 2015 ha vendido ochenta unidades, según la cifra que da bajo su tabla.", html)
        self.assertIn("81 ventas con fecha; bajo la tabla el FEGA pone 80.", html)
        self.assertNotIn("dos veces", html)
        # «levantó»: FEGA's 663 silos and 275 granaries, not the Wikidata items on the map.
        self.assertIn("Entre 1945 y 1986 el Estado levantó más de 900 silos y graneros", html)
        self.assertIn("16 de sus 24 silos tienen su unidad en el mapa; 4 filas no se pueden atar", html)
        self.assertIn("Barbastro, Tamarite, Ejea de los Caballeros, Azuaga.", html)
        self.assertIn("descargado el 3 de diciembre de 2026", html)
        self.assertIn("página actualizada el 18 de febrero de 2026", html)
        self.assertIn("<td>Cáceres (capital)</td><td>Cáceres</td>", html)
        self.assertNotIn("CACERES", html)
        self.assertNotIn("El FEGA cuenta 663", html)  # the fold gives each count once

    def test_play_adds_no_history_entries_and_ends_in_the_url(self):
        got = drive(PLAY + """
            await go('#lens=silos&silos_anio=1980');
            const before = stack.length;
            toggle();
            await until(() => shown().year === '1984');
            const during = { ...shown(), playing: playing() };
            await until(() => playing() === 'false');
            await settle();
            out({ before, during, end: { ...shown(), playing: playing() } });
        """)
        self.assertEqual((got["during"]["playing"], got["during"]["hash"], got["during"]["entries"]),
                         ("true", "#lens=silos&silos_anio=1980", got["before"]))  # each step neither writes nor pushes
        self.assertEqual((got["end"]["playing"], got["end"]["year"]), ("false", str(doc()["years"][1])))
        self.assertEqual(got["end"]["hash"], "#lens=silos")  # the end is written once; the last year is the default


if __name__ == "__main__":
    unittest.main()
