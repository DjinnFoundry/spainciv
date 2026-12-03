// The rules of the water scarcity lens on escasez.json (docs/DATA_CONTRACTS.md; DECISIONS E417, E418). No DOM, so
// tests/test_escasez_js.py runs it in node. A month is an index into doc.months, which runs without a gap from
// January 2019 (the month helpers are trabajo's, ../trabajo/series.js).

export const NONE = "-"; // a month without a scenario in a unit's string
export const EMERGENCIA = 3, ALERTA = 2;

/** Each hex's unit (an index into doc.units), -1 without one, from the runs of doc.cell_unit. */
export function unitIndex(doc, n) {
  const out = new Int16Array(n).fill(-1);
  for (const [start, length, u] of doc.cell_unit) out.fill(u, start, Math.min(n, start + length));
  return out;
}

const scenarioAt = (s, k) => (s[k] === NONE || s[k] == null ? null : +s[k]);

/** The lens's values in month k: each hex its unit's scenario (0-3), null without a unit or a value. */
export function values(doc, unitOf, k) {
  const byUnit = doc.units.map((u) => scenarioAt(u.scenario, k));
  return Array.from(unitOf, (u) => (u < 0 ? null : byUnit[u]));
}

/** How many months, up to k, a scenario string has held the scenario it has in month k (0 without one). */
export function streak(s, k) {
  const now = s[k];
  if (now == null || now === NONE) return 0;
  let i = k;
  while (i > 0 && s[i - 1] === now) i--;
  return k - i + 1;
}

/** The units as the reports' tables print them in month k: a split unit's parts, once they have a value, else the
 *  unit. [{u, part, name, scenario, index}] with a scenario. */
export function rows(doc, k) {
  const out = [];
  doc.units.forEach((unit, u) => {
    const parts = (unit.parts || []).filter((p) => scenarioAt(p.scenario, k) != null);
    const items = parts.length ? parts.map((p) => ({ u, part: p, name: p.name, s: p.scenario }))
      : [{ u, part: null, name: unit.name, s: unit.scenario }];
    for (const it of items) {
      const scenario = scenarioAt(it.s, k);
      if (scenario != null) out.push({ u, part: it.part, name: it.name, scenario, months: streak(it.s, k),
        index: (it.part || unit).index[k] });
    }
  });
  return out;
}

/** Units per scenario in month k ([Normalidad, Prealerta, Alerta, Emergencia]), as the tables print them. */
export function tally(doc, k) {
  const out = [0, 0, 0, 0];
  if (k >= 0 && k < doc.months.length) for (const r of rows(doc, k)) out[r.scenario]++;
  return out;
}

/** The units in Emergencia, then in Alerta, in month k: the longest in it first, then by name. */
export function worst(doc, k) {
  return rows(doc, k).filter((r) => r.scenario >= ALERTA)
    .sort((a, b) => b.scenario - a.scenario || b.months - a.months || a.name.localeCompare(b.name, "es"));
}

/** Share of the mapped land (hexes with a unit and a value; hexes have equal area) in each scenario in month k. */
export function shares(doc, unitOf, k) {
  const byUnit = doc.units.map((u) => scenarioAt(u.scenario, k));
  const out = [0, 0, 0, 0];
  let n = 0;
  for (const u of unitOf) {
    if (u < 0 || byUnit[u] == null) continue;
    out[byUnit[u]]++;
    n++;
  }
  return out.map((x) => (n ? x / n : 0));
}

/** What the tooltip says of unit u in month k: {name, district, scenario, index (0-1), months, parts}. */
export function tip(doc, u, k) {
  const unit = doc.units[u];
  const scenario = scenarioAt(unit.scenario, k);
  const parts = (unit.parts || []).filter((p) => scenarioAt(p.scenario, k) != null)
    .map((p) => ({ name: p.name, scenario: scenarioAt(p.scenario, k), index: p.index[k] == null ? null : p.index[k] / 1000,
      months: streak(p.scenario, k) }));
  return { name: unit.name, district: doc.districts[unit.district] ?? unit.district, scenario,
    index: unit.index[k] == null ? null : unit.index[k] / 1000, months: streak(unit.scenario, k), parts };
}

/** The null area a province (INE code) lies in, or null. */
export const excludedFor = (doc, province) => doc.excluded.find((x) => x.provinces.includes(province)) ?? null;

/** The hexes of a unit, for a flight. */
export function cellsOf(unitOf, u) {
  const out = [];
  unitOf.forEach((v, c) => { if (v === u) out.push(c); });
  return out;
}
