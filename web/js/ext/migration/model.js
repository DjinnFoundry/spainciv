// The rules of the migration lenses that need no canvas (ext/migration/index.js draws; tests/test_migration_js.py runs
// this in node): the flow lens's values, scale and partners, the tooltip and summary texts, the URL keys and the arcs'
// geometry. migration.json is described in docs/DATA_CONTRACTS.md; DECISIONS E211 and E212 give the rules.
import { t } from "../../i18n.js";
import { fixed, int, pct } from "../../format.js";

export const DIRS = ["llegan", "salen", "saldo"];
export const DEFAULT_PROV = "28"; // Madrid, as the train lens counts to Madrid
export const ARCS = 8; // partners joined by an arc
export const TOP = 5; // partners listed in the panel
// The ramps. The rates: ColorBrewer BrBG, 7 classes, brown = the place lost people, teal = it gained, 0 on the middle
// stop (migration.json's descriptions name the colours). The counts, sequential from light = few to dark = many, never
// white, which on the rates reads as 0: teal for arrivals, brown for departures, from the same BrBG. The net takes the
// rates' ramp.
const RATE = ["#8c510a", "#d8b365", "#f6e8c3", "#f5f5f5", "#c7eae5", "#5ab4ac", "#01665e"];
export const RAMPS = {
  rate: RATE,
  llegan: ["#c7eae5", "#80cdc1", "#35978f", "#01665e", "#062e2a"],
  salen: ["#f6e8c3", "#dfc27d", "#bf812d", "#8c510a", "#331c03"],
  saldo: RATE,
};
// Canarias (Las Palmas, Santa Cruz de Tenerife): drawn in the inset that the minimap covers.
export const INSET = new Set(["35", "38"]);
const PER = 1000;

/** The flow between province p and the chosen one in a direction: the people who came from p (llegan), who went to p
 * (salen), or the net for the chosen one (saldo = came from p − went to p). */
export function flowValue(doc, p, chosen, dir) {
  const inn = doc.flows[p][chosen], out = doc.flows[chosen][p];
  return dir === "llegan" ? inn : dir === "salen" ? out : inn - out;
}

/** Per hex: the flow value of the province that owns it; null off land and on the chosen province. */
export function flowValues(doc, owner, chosen, dir) {
  return Array.from(owner, (o) => (o < 0 || o === chosen ? null : flowValue(doc, o, chosen, dir)));
}

/** v rounded outward to 2 significant digits (pipeline/build/lenses.py nice). */
export function nice(v, up) {
  if (!v) return 0;
  const mag = 10 ** (Math.floor(Math.log10(Math.abs(v))) - 1);
  return Math.round((up ? Math.ceil : Math.floor)(v / mag) * mag * 1e6) / 1e6;
}

/** The flow lens's scale over the other provinces: log from the smallest count above 0 to the largest (a 0 is drawn
 * at the low end), or for the net symmetric about 0 up to the largest |net|. */
export function flowDomain(doc, chosen, dir) {
  const vals = doc.flows.map((_, p) => (p === chosen ? null : flowValue(doc, p, chosen, dir))).filter((v) => v != null);
  if (dir === "saldo") {
    const m = nice(Math.max(1, ...vals.map(Math.abs)), true);
    return { scale: "linear", domain: [-m, m] };
  }
  const pos = vals.filter((v) => v > 0);
  if (!pos.length) return { scale: "linear", domain: [0, 1] };
  const lo = nice(Math.min(...pos), false), hi = nice(Math.max(...pos), true);
  return { scale: "log", domain: [Math.max(1, lo), hi > lo ? hi : lo * 10] };
}

/** The n largest partners of `chosen` in the direction (the net by its size): [{p, value}], largest first, zeros
 * left out; ties by province order. */
export function topPartners(doc, chosen, dir, n = TOP) {
  return doc.flows.map((_, p) => ({ p, value: p === chosen ? 0 : flowValue(doc, p, chosen, dir) }))
    .filter((x) => x.value)
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value) || a.p - b.p)
    .slice(0, n);
}

/** "+1.394", "−12.993", "0": a count with its sign. */
export const signed = (n) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${int(Math.abs(n))}`;
/** "+15,5", "−6,5": a rate per 1,000 with its sign and one decimal. */
export const signedRate = (x) => `${x > 0.05 ? "+" : x < -0.05 ? "−" : ""}${fixed(Math.abs(x), 1)}`;
const rateOf = (n, residents) => (n * PER) / residents;

/** The name of a province in a sentence ("Provincia de Soria"; Ceuta and Melilla are cities). */
const provinceLabel = (doc, p, names) => t(/^5[12]$/.test(doc.provinces[p].fips) ? "migration.tip.city" : "migration.tip.province", { name: names[p] });

/** A unit's name: the municipality, or the rest of its province ("Resto de Soria (municipios de menos de 5000…)"). */
export function unitName(doc, u, provinceName) {
  return u.name ?? t("migration.rest", { province: provinceName(u.province), n: int(doc.min_residents) });
}

/** The province line of a rate tooltip: its balance with the other provinces (or abroad), the rate and the split by
 * nationality. */
export function provinceLine(doc, p, kind, names) {
  const pr = doc.provinces[p], b = pr[kind];
  return t(`migration.tip.prov.${kind}`, {
    name: provinceLabel(doc, p, names), n: signed(b.total), rate: signedRate(rateOf(b.total, pr.residents)),
    spanish: signed(b.spanish), foreign: signed(b.foreign),
  });
}

/** The extra tooltip lines of a hex on a rate lens (kind internal | abroad): each unit the hex holds, then the line
 * of the province that owns the hex (`owner`, an index of doc.provinces; without it, the first unit's). `prov` maps
 * an INE province code to its index in doc.provinces. */
export function cellTip(doc, i, kind, names, prov, owner = null) {
  const us = doc.cell_units[i];
  if (!us?.length) return [];
  const other = kind === "internal" ? "abroad" : "internal";
  const provinceName = (code) => names[prov.get(code)];
  const lines = us.map((k) => {
    const u = doc.units[k];
    return t(`migration.tip.unit.${kind}`, {
      name: unitName(doc, u, provinceName), n: signed(u[kind]), rate: signedRate(rateOf(u[kind], u.residents)),
      other: signed(u[other]),
    });
  });
  const p = owner != null && owner >= 0 ? owner : prov.get(doc.units[us[0]].province);
  if (p != null) lines.push(provinceLine(doc, p, kind, names));
  return lines;
}

/** The extra tooltip lines of a hex of province p on the flow lens: the moves both ways and the net for the chosen
 * province, and p's share of the chosen one's arrivals or departures. On the chosen province itself, its summary. */
export function flowTip(doc, p, chosen, dir, names) {
  if (p == null || p < 0) return [];
  if (p === chosen) return [summary(doc, chosen, names)];
  const c = doc.provinces[chosen];
  const inn = doc.flows[p][chosen], out = doc.flows[chosen][p];
  const lines = [t("migration.tip.flow", { from: names[p], to: names[chosen], inn: int(inn), out: int(out), net: signed(inn - out) })];
  if (dir === "llegan" && c.in) lines.push(t("migration.tip.share.llegan", { share: pct(inn / c.in, 1), name: names[chosen] }));
  if (dir === "salen" && c.out) lines.push(t("migration.tip.share.salen", { share: pct(out / c.out, 1), name: names[chosen] }));
  return lines;
}

/** The panel's summary of a province: arrivals and departures between provinces, the net and its rate, and the net
 * with other countries; on the abroad tab (kind "abroad") the net with other countries comes first. */
export function summary(doc, p, names, kind = "internal") {
  const pr = doc.provinces[p];
  return t(kind === "abroad" ? "migration.summary.abroad" : "migration.summary", {
    name: names[p], inn: int(pr.in), out: int(pr.out), net: signed(pr.internal.total),
    rate: signedRate(rateOf(pr.internal.total, pr.residents)), abroad: signed(pr.abroad.total),
    abroadRate: signedRate(rateOf(pr.abroad.total, pr.residents)),
  });
}

/** The split of a province's balances by nationality. */
export function nationality(doc, p) {
  const { internal: i, abroad: a } = doc.provinces[p];
  return t("migration.nationality", { is: signed(i.spanish), if: signed(i.foreign), as: signed(a.spanish), af: signed(a.foreign) });
}

/** The URL keys → {prov: INE province code, dir}: an unknown province or direction falls back to Madrid and llegan. */
export function parseHash({ prov, flujo } = {}, codes) {
  const p = String(prov ?? "").padStart(2, "0");
  return { prov: codes.includes(p) ? p : DEFAULT_PROV, dir: DIRS.includes(flujo) ? flujo : "llegan" };
}

// --- arcs ----------------------------------------------------------------------------------------------------------
const BEND = 0.2; // the control point's offset from the chord's midpoint, as a share of the chord
const SAMPLES = 24;
const END_KM = 14; // the arc stops short of each label anchor by this much (up to a fifth of its chord)

/** The points of a quadratic arc from a to b ([x, y] km), bent to the left of a→b, trimmed at both ends. */
export function arcPoints(a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy);
  if (!len) return [];
  const c = [(a[0] + b[0]) / 2 - dy * BEND, (a[1] + b[1]) / 2 + dx * BEND];
  const trim = Math.min(0.2, END_KM / len);
  const pts = [];
  for (let k = 0; k <= SAMPLES; k++) {
    const s = trim + ((1 - 2 * trim) * k) / SAMPLES, r = 1 - s;
    pts.push([r * r * a[0] + 2 * r * s * c[0] + s * s * b[0], r * r * a[1] + 2 * r * s * c[1] + s * s * b[1]]);
  }
  return pts;
}

/** The arcs of a choice: the ARCS largest partners, each from where people left to where they arrived (for the net,
 * the way the balance runs), `weight` = √(count ÷ the largest count) for its width. `anchor(p)` → [x, y] or null. */
export function arcs(doc, chosen, dir, anchor) {
  const top = topPartners(doc, chosen, dir, ARCS);
  const max = Math.max(1, ...top.map((x) => Math.abs(x.value)));
  const out = [];
  for (const { p, value } of top) {
    const a = anchor(p), c = anchor(chosen);
    if (!a || !c) continue;
    const toChosen = dir === "llegan" || (dir === "saldo" && value > 0);
    const pts = toChosen ? arcPoints(a, c) : arcPoints(c, a);
    if (pts.length) out.push({ p, value, pts, weight: Math.sqrt(Math.abs(value) / max) });
  }
  return out;
}

/** An arc's line width in css px: 1.2 px for the smallest share up to 7 px for the largest. */
export const arcWidth = (weight) => 1.2 + 5.8 * weight;
