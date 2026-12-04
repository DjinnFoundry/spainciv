"""INE's Encuesta de Empleo del Tiempo (sources/es/ine_eet.py; DECISIONS F228, F229): the fixed-width microdata on
synthetic households, the day types and their shares, the activity groups, the seasons, INE's HTML tables, the exact
validation and the wave detection."""

import math
import random
import unittest

from pipeline.sources.es import ine_eet as eet

WAVE = eet.WAVES[eet.WAVE]
TWO_UNITS = {**WAVE, "units": {"01": ["01"], "02": ["02"]}}
NAMES = {"01": "Andalucía", "02": "Aragón", eet.NATION: eet.INE_TOTAL}


def household_line(h: int, region: str) -> str:
    return f"{h:05d}{region}" + "1" * 10 + "0" * 16


def diary_lines(h: int, person: int, quarter: str, weekday: str, weight: float, codes: list[str]) -> list[str]:
    w = f"{round(weight * 10 ** 10):016d}"
    return [f"{h:05d}{person:02d}{quarter}{weekday}{k + 1:03d}{c}" + "1" * 13 + w for k, c in enumerate(codes)]


def synthetic(seed: int = 7):
    """Two units, every day of the week, four households per unit and day (two a season), one or two people each: the
    household lines and the diary lines."""
    rnd = random.Random(seed)
    codes = ["011", "021", "111", "122", "821", "300", "911"]
    households, lines, h = [], [], 0
    meal = eet.meal_slots()
    for unit in ("01", "02"):
        for weekday in "1234567":
            for i in range(4):
                h += 1
                households.append(household_line(h, unit))
                quarter = "12"[i % 2]  # each unit and day both seasons
                for person in range(1, rnd.randint(1, 2) + 1):
                    day = [rnd.choice(codes) if rnd.random() < 0.02 else "011" for _ in range(eet.SLOTS)]
                    day[rnd.choice(meal)] = "021"  # everyone eats once in the meal window
                    lines += diary_lines(h, person, quarter, weekday, rnd.uniform(500, 3000), day)
    return households, lines


def direct_share(rows, units, unit, day_type, y) -> float:
    """INE's estimator the long way: Σ_t a_t Σ w·y / Σ w over the diaries of the unit (all units for Spain)."""
    out = 0.0
    for stratum, a in eet.DAY_TYPES[day_type].items():
        sel = [r for r in rows if eet.STRATA[r[3]] == stratum and unit in (eet.NATION, units[r[0]])]
        out += a * sum(r[4] * y(r) for r in sel) / sum(r[4] for r in sel)
    return out


def direct_hits(rows, units, unit, day_type, y) -> int:
    """The diaries of the unit and day type with y."""
    return sum(1 for r in rows if eet.STRATA[r[3]] in eet.DAY_TYPES[day_type] and unit in (eet.NATION, units[r[0]])
               and y(r))


def ine_text(value: float, hits: int) -> str:
    """A cell as INE writes it: one decimal with a comma, a minus before it on fewer than 30 diaries, "." for a zero."""
    if hits == 0:
        return "."
    return ("-" if hits < eet.MIN_OBS else "") + f"{value:.1f}".replace(".", ",")


def published(rows, units) -> dict:
    """Tables 3.1, 7.1a and 08005 as INE would publish them for the synthetic diaries (cell texts with INE's marks; a
    CV of 5 %)."""
    def cell(unit, dt, y):
        return ine_text(round(100 * direct_share(rows, units, unit, dt, y), 1), direct_hits(rows, units, unit, dt, y))
    t31 = {}
    for dt, dname in eet.DAY_TYPE_NAMES.items():
        for k in range(0, eet.SLOTS, 6):
            t31[(eet.BOTH_SEXES, dname, eet.slot_label(k))] = {
                g: cell(eet.NATION, dt, lambda r, k=k, g=g: r[5][k][0] == g) for g in eet.GROUPS}
    t71 = {(eet.BOTH_SEXES, NAMES[u]): {g: cell(u, "todos", lambda r, g=g: any(c[0] == g for c in r[5]))
                                        for g in eet.GROUPS} for u in NAMES}
    t08 = {(NAMES[u],): {g: "5,0" for g in eet.GROUPS} for u in NAMES}
    return {"3.1": t31, "7.1a": t71, "08005": t08}


class LayoutTest(unittest.TestCase):
    def test_households_and_their_unit(self):
        got = eet.household_units([household_line(1, "12"), household_line(2, "18"), ""], WAVE)
        self.assertEqual(got, {"00001": "12", "00002": "18"})  # 18: Ceuta and Melilla together
        with self.assertRaises(RuntimeError):
            eet.household_units([household_line(3, "20")], WAVE)

    def test_diaries_stream_with_their_weight_and_144_codes(self):
        lines = diary_lines(5, 1, "3", "7", 2014.5337327277, ["011"] * 143 + ["021"])
        (d,) = list(eet.diaries(lines, WAVE))
        self.assertEqual(d[:4], ("00005", "01", "3", "7"))
        self.assertAlmostEqual(d[4], 2014.5337327277, places=9)
        self.assertEqual((len(d[5]), d[5][0], d[5][-1]), (144, "011", "021"))

    def test_a_diary_without_its_slots_fails(self):
        with self.assertRaises(RuntimeError):
            list(eet.diaries(diary_lines(5, 1, "3", "7", 1.0, ["011"] * 143), WAVE))
        bad = diary_lines(5, 1, "3", "7", 1.0, ["011"] * 144)
        bad[3] = bad[3][:8] + "6" + bad[3][9:]  # the weekday changes inside one diary
        with self.assertRaises(RuntimeError):
            list(eet.diaries(bad, WAVE))

    def test_the_layout_matches_inés_description(self):
        # IDHOGAR 1-5, NPERS 6-7, TRIM 8, DDIASEM 9, INTERVALO 10-12, APRIN 13-15, FACTORF 29-44 (1-based).
        d = WAVE["diary"]
        self.assertEqual((d["id"], d["person"], d["quarter"], d["weekday"], d["slot"], d["activity"], d["weight"]),
                         ((0, 5), (5, 7), (7, 8), (8, 9), (9, 12), (12, 15), (28, 44)))


class DefinitionsTest(unittest.TestCase):
    def test_day_type_shares_add_up(self):
        for dt, shares in eet.DAY_TYPES.items():
            self.assertAlmostEqual(sum(shares.values()), 1, places=12, msg=dt)
        self.assertEqual(eet.DAY_TYPES["todos"]["lunes-jueves"], 4 / 7)
        self.assertEqual({eet.STRATA[d] for d in "1234"}, {"lunes-jueves"})

    def test_activity_groups(self):
        codes = ["011", "012", "021", "111", "122", "129", "821", "829", "831", "910"]
        on = {a: [c for c, y in zip(codes, eet.doing(codes, p)) if y] for a, p in eet.ACTIVITIES.items()}
        self.assertEqual(on, {"duerme": ["011"], "come": ["021"], "trabaja": ["111", "122", "129"],
                              "tele": ["821", "829"]})

    def test_seasons_leave_out_the_quarter_on_two_clocks(self):
        self.assertEqual(WAVE["seasons"], {"2": "summer", "3": "summer", "1": "winter"})
        self.assertNotIn("4", WAVE["seasons"])

    def test_slots(self):
        self.assertEqual([eet.slot_label(k) for k in (0, 51, 108, 143)], ["06:00", "14:30", "24:00", "05:50"])
        meal = eet.meal_slots()
        self.assertEqual((eet.slot_label(meal[0]), eet.slot_label(meal[-1]), len(meal)), ("12:00", "16:50", 30))

    def test_the_tables_urls_list_every_criterion(self):
        url = eet.table_url(WAVE, "7.1a")
        self.assertIn("path=/t25/e447/a2009-2010/p07/l0/&file=7.1a.px", url)
        self.assertEqual(url.count("cri1="), 19)
        self.assertEqual(url.count("cri2="), 10)


class TablesTest(unittest.TestCase):
    HTML = """<html><body><table id="other"><tr><td>1</td></tr></table>
    <table id="tablaDatosPx" class="general"><thead><tr><td class="th r0"></td>
    <th scope="col" id="c_A0" class="r0">0 Cuidados personales<th scope="col" id="c_A1" class="r0">1 Trabajo remunerado
    <th scope="col" id="c_A2" class="r0">2 Estudios</tr></thead><tbody>
    <tr><th scope="row" id="r_A1" colspan="4" class="s0">Ambos sexos</th>
    <tr><th scope="row" id="r_B1" colspan="4" class="s1 lastRH">Todos los d&iacute;as</th>
    <tr><th scope="row" class="s2 rows">06:00</th>
    <td class="sd" >96,4</td><td class="sd" >1,9</td><td class="sd" >.</td></tr>
    <tr><th scope="row" class="s2 rows">07:00</th>
    <td class="sd" >89,0</td><td class="sd" >-0,1</td><td class="sd" >..</td></tr>
    <tr><th scope="row" id="r_B2" colspan="4" class="s1 lastRH">Lunes a jueves</th>
    <tr><th scope="row" class="s2 rows">06:00</th>
    <td class="sd" >95,9</td><td class="sd" >2,4</td><td class="sd" >1.234,5</td></tr>
    </tbody></table></body></html>"""

    def test_cells(self):
        self.assertEqual([eet.cell_value(v) for v in ("36,9", ".", "-0,1", "..", "", "1.234,5")],
                         [36.9, 0.0, 0.1, None, None, 1234.5])
        self.assertEqual([eet.few_obs(v) for v in ("36,9", ".", "-0,1", "..", "", "1.234,5")],
                         [False, True, True, False, False, False])

    def test_jaxi_table_keeps_inés_marks(self):
        t = eet.jaxi_table(self.HTML)
        self.assertEqual(t[("Ambos sexos", "Todos los días", "07:00")], {"0": "89,0", "1": "-0,1", "2": ".."})

    def test_jaxi_table_rows_and_levels(self):
        t = eet.values(eet.jaxi_table(self.HTML))
        self.assertEqual(t[("Ambos sexos", "Todos los días", "06:00")], {"0": 96.4, "1": 1.9, "2": 0.0})
        self.assertEqual(t[("Ambos sexos", "Todos los días", "07:00")], {"0": 89.0, "1": 0.1, "2": None})
        self.assertEqual(t[("Ambos sexos", "Lunes a jueves", "06:00")]["2"], 1234.5)
        self.assertEqual(len(t), 3)

    def test_no_table_fails(self):
        with self.assertRaises(RuntimeError):
            eet.jaxi_table("<html><table id='x'></table></html>")

    def test_unit_names(self):
        self.assertEqual([eet.unit_of_name(n) for n in ("TOTAL", "Andalucía", "Rioja, La", eet.CEUTA_MELILLA)],
                         ["ES", "01", "17", "18"])
        with self.assertRaises(RuntimeError):
            eet.unit_of_name("Ceuta")

    def test_marks_must_match_inés(self):
        self.assertEqual(eet.check_marks("x", {"a": 29, "b": 30, "c": 0}, {"a": "-0,1", "b": "0,2", "c": "."}), 3)
        with self.assertRaisesRegex(RuntimeError, "1 cells marked"):
            eet.check_marks("x", {"a": 30}, {"a": "-0,1"})
        with self.assertRaisesRegex(RuntimeError, "1 cells marked"):
            eet.check_marks("x", {"a": 29}, {"a": "0,1"})

    def test_validation_names_the_cells_that_differ(self):
        self.assertEqual(eet.check_published("x", {"a": 0.3687, "b": 0.0004}, {"a": 36.9, "b": 0.0}), 0.0)
        with self.assertRaisesRegex(RuntimeError, "1 cells differ"):
            eet.check_published("x", {"a": 0.3687, "b": 0.0004}, {"a": 36.8, "b": 0.0})


class WavesTest(unittest.TestCase):
    def test_wave_names(self):
        self.assertEqual([eet.wave_name(d) for d in ("0203", "0910", "2425")], ["2002-2003", "2009-2010", "2024-2025"])

    PAGE = ('<a href="/ftp/microdatos/emptiem/datos_emptiem0203.zip">2002-2003</a>'
            '<a href="/ftp/microdatos/emptiem/disreg_emptiem0203.zip">diseño</a>'
            '<a href="/ftp/microdatos/emptiem/datos_emptiem0910.zip">2009-2010</a>'
            '<a href="/ftp/microdatos/emptiem/disreg_emptiem0910.zip">diseño</a>')

    def test_the_operation_page_today_has_nothing_unread(self):
        self.assertEqual(eet.unread_microdata(self.PAGE), [])

    def test_a_new_wave_shows_up_whatever_its_name(self):
        self.assertEqual(eet.unread_microdata(self.PAGE + '<a href="/ftp/microdatos/emptiem/datos_emptiem2425.zip">'),
                         ["datos_emptiem2425.zip"])
        page = self.PAGE + "<a href='https://www.ine.es/ftp/microdatos/emptiem/EET_2024_2025_microdatos.zip'>"
        self.assertEqual(eet.unread_microdata(page), ["EET_2024_2025_microdatos.zip"])

    CALENDAR = """<h1 class="subrayado">Calendario 2026</h1><table><tr data-id="a"><td headers="c1">25</td>
    <td headers="c2">Noviembre</td><td headers="c3">Encuesta de población activa</td><td headers="c4">Año 2025</td></tr>
    <tr data-id="b"><td headers="c1">16</td><td headers="c2">Diciembre</td>
    <td headers="c3">Encuesta de Empleo del Tiempo</td><td headers="c4">2024/2025</td></tr></table>"""

    def test_announced_waves_on_the_calendar_with_their_year(self):
        self.assertEqual(eet.announced_waves(self.CALENDAR), [{"wave": "2024-2025", "date": "2026-12-16"}])
        with self.assertRaisesRegex(RuntimeError, "Calendario"):
            eet.announced_waves(self.CALENDAR.replace("Calendario 2026", "Otra cosa"))

    def test_an_announcement_is_kept_once_the_calendar_drops_it(self):
        kept = {"wave": "2024-2025", "date": "2026-12-16"}
        self.assertEqual(eet.newest_announced([], kept), kept)
        self.assertEqual(eet.newest_announced(eet.announced_waves(self.CALENDAR), None), kept)
        self.assertIsNone(eet.newest_announced([{"wave": "2009-2010", "date": "2009-01-01"}], None))
        self.assertIsNone(eet.newest_announced([], {"wave": "2024-2025", "day": 16, "month": "Diciembre"}))


class EstimatesTest(unittest.TestCase):
    def setUp(self):
        hh, lines = synthetic()
        self.units = eet.household_units(hh, TWO_UNITS)
        self.rows = list(eet.diaries(lines, TWO_UNITS))
        self.tables = published(self.rows, self.units)

    def run_(self, tables=None):
        return eet.summarise(self.units, self.rows, TWO_UNITS, tables or self.tables, [],
                             {"wave": "2024-2025", "date": "2026-12-16"})

    def test_shares_are_inés_estimator(self):
        out = self.run_()
        self.assertEqual(out["validation"], {"3.1": 0.0, "7.1a": 0.0, "marks": 3 * 24 * 10 + 3 * 10})
        for u in ("01", "ES"):
            for dt in eet.DAY_TYPES:
                want = direct_share(self.rows, self.units, u, dt, lambda r: r[5][51] == "021")
                self.assertEqual(out["units"][u]["share"][dt]["come"][51], round(1000 * want), (u, dt))
        self.assertEqual(out["units"]["ES"]["diaries"], len(self.rows))
        self.assertNotIn("verdict", out["units"]["ES"])
        self.assertEqual({len(v) for v in out["units"]["01"]["verdict"]["todos"].values()}, {eet.SLOTS})
        self.assertEqual((out["unread_microdata"], out["announced"]["wave"]), ([], "2024-2025"))

    def test_sample_marks_count_the_diaries_doing_it(self):
        out = self.run_()
        for u in ("01", "ES"):
            for dt in eet.DAY_TYPES:
                for k in (0, 51, 100):
                    hits = direct_hits(self.rows, self.units, u, dt, lambda r, k=k: r[5][k] == "021")
                    self.assertEqual(out["units"][u]["sample"][dt]["come"][k], eet.sample_mark(hits), (u, dt, k))
        self.assertEqual([eet.sample_mark(h) for h in (0, 1, 29, 30)], ["z", "l", "l", "."])

    def test_no_verdict_on_too_few_diaries(self):
        out = self.run_()
        for dt in eet.DAY_TYPES:
            for a in eet.ACTIVITIES:
                for v, n in zip(out["units"]["01"]["verdict"][dt][a], out["units"]["01"]["sample"][dt][a]):
                    if n != eet.SAMPLE_OK:
                        self.assertEqual(v, eet.SAME)

    def test_a_mark_unlike_inés_fails(self):
        tables = published(self.rows, self.units)
        cols = tables["7.1a"][(eet.BOTH_SEXES, "Aragón")]
        g = next(g for g, v in cols.items() if v.startswith("-"))
        cols[g] = cols[g][1:]  # INE's minus taken off a cell of few diaries
        with self.assertRaisesRegex(RuntimeError, "marked"):
            self.run_(tables)

    def test_a_published_cell_off_by_a_tenth_fails(self):
        tables = published(self.rows, self.units)
        cell = tables["7.1a"][(eet.BOTH_SEXES, "Aragón")]
        g = next(g for g, v in cell.items() if v != ".")
        cell[g] = ine_text(round(eet.cell_value(cell[g]) + 0.1, 1), 1 if eet.few_obs(cell[g]) else 99)  # same mark
        with self.assertRaisesRegex(RuntimeError, "7.1a: 1 cells differ"):
            self.run_(tables)

    def test_design_effect_is_inés_errors_over_ours(self):
        out = self.run_()
        d = out["design_effect"]
        self.assertEqual((d["table"], d["deff"] >= 1), ("08005", True))
        self.assertEqual(d["cells"], sum(1 for cols in eet.values(self.tables["7.1a"]).values() for v in cols.values()
                                         if v is not None and v < 100 and v > 0))

    def test_rest_of_spain_by_subtraction(self):
        t = eet.Tally(1)
        for h, _, _, wd, w, codes in self.rows:
            t.add(self.units[h], h, eet.STRATA[wd], w, [int(codes[0] == "011")])
        t.close()
        rest = [r for r in self.rows if self.units[r[0]] != "01"]
        want = direct_share(rest, {**self.units}, eet.NATION, "todos", lambda r: r[5][0] == "011")
        self.assertAlmostEqual(t.estimate("01", 0, "todos", rest=True).share, want, places=12)
        self.assertAlmostEqual(t.estimate("02", 0, "todos").share, want, places=12)
        hits = direct_hits(rest, self.units, eet.NATION, "todos", lambda r: r[5][0] == "011")
        self.assertEqual(t.estimate("01", 0, "todos", rest=True)[2:], t.estimate("02", 0, "todos")[2:])
        self.assertEqual(t.estimate("02", 0, "todos").hits, hits)
        self.assertEqual(t.estimate("02", 0, "todos").n, len(rest))

    def test_meal_centre_is_a_ratio_of_time_to_slots(self):
        # One stratum: c = Σ w·T / Σ w·X. Two households eating at 14:05 and 15:05 (one slot each), weights 1 and 3.
        clusters = [("lunes-jueves", 845.0 * 1, 1.0, 1.0), ("lunes-jueves", 905.0 * 3, 3.0, 3.0)]
        c, se = eet.meal_centre(clusters, "lunes-jueves")
        self.assertAlmostEqual(c, (845 + 3 * 905) / 4, places=9)
        # u = T − c·X: −45 and +45·... by hand: V = 2 · Σ (u_h − R_u·W_h)² / (Σ w)² / B², with R_u = 0.
        u = [845 - c, 3 * (905 - c)]
        v = 2 * sum(x * x for x in u) / 4 ** 2
        self.assertAlmostEqual(se, math.sqrt(v) / 1.0, places=9)

    def test_compare(self):
        E = eet.Estimate
        rest = E(0.4, 0.01, 4000, 10000)
        self.assertEqual(eet.compare(E(0.5, 0.02, 200, 400), rest), "+")
        self.assertEqual(eet.compare(E(0.3, 0.02, 120, 400), rest), "-")
        self.assertEqual(eet.compare(E(0.42, 0.02, 168, 400), rest), "0")
        # The design effect widens the margin: a gap of 0.06 against Z·√(0.02² + 0.01²) ≈ 0.044, times √1.5 ≈ 0.054.
        self.assertEqual(eet.compare(E(0.46, 0.02, 184, 400), rest, 1.0), "+")
        self.assertEqual(eet.compare(E(0.46, 0.02, 184, 400), rest, 1.5 ** 0.5 * 1.2), "0")

    def test_compare_needs_enough_diaries_on_both_sides(self):
        E = eet.Estimate
        # No diary watching TV at 05:20 in the community: its error is 0, yet nothing is clear.
        self.assertEqual(eet.compare(E(0.0, 0.0, 0, 400), E(0.004, 0.0005, 70, 18000)), "0")
        # Everyone asleep in the community: 100 %, error 0, the rest at 97 %.
        self.assertEqual(eet.compare(E(1.0, 0.0, 400, 400), E(0.97, 0.001, 17460, 18000)), "0")
        # Few diaries in the rest, many in the community.
        self.assertEqual(eet.compare(E(0.2, 0.01, 800, 4000), E(0.01, 0.002, 20, 2000)), "0")
        self.assertEqual(eet.compare(E(0.2, 0.01, 800, 4000), E(0.05, 0.004, 100, 2000)), "+")


if __name__ == "__main__":
    unittest.main()
