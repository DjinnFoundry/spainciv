// Economy advisor, «Empresas activas» section (Spain; empresas.json from pipeline/build/spain_empresas.py, DECISIONS
// A388, E698-E700): the change in Spain's active businesses since the first comparable year in the game's voice (the
// file's headline, one rounded figure a sentence), the exact figures in two tiles, the change of INE's four groups as
// bars with the six groups of services in a fold, a table of the provinces (a row flies there), the lens button and
// the sources with the file's notes. The lens shows the municipalities; this section adds Spain by sector and the
// provinces. Nothing shows on a map without the file (the US): no request, no DOM change. economy.js mounts it after
// the public employees section.
import { esc, fin } from "../core/util.js";
import { int, pct, signedPct } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";

const FILE = "empresas";
const LENS = "empresas_saldo";
const GROUPS = ["industria", "construccion", "comercio", "servicios"];
const SERVICES = ["informacion", "financieras", "inmobiliarias", "profesionales", "educacion_sanidad", "otros"];
// The lens's BrBG ramp one step in from its ends: teal gained, brown lost. The darkest ends read at about 2.5:1 on the
// advisor's panel, under the 3:1 a graphic needs (WCAG 1.4.11); these clear it, and the text carries the sign.
const GAIN = "#5ab4ac";
const LOSS = "#d8b365";
// The links empresas.json carries, in the order the footer shows them, with their labels.
const LINKS = {
  table: () => t("adv.eco.firms.link.table"), method: () => t("adv.eco.firms.link.method"),
  ioe: () => t("adv.eco.firms.link.ioe"), licence: () => t("adv.eco.firms.link.licence"),
};

/** A whole change with its sign: "+2066", "−25", "0". */
export const signedInt = (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${int(Math.abs(v))}`;

/** A change in per cent as the lens writes it: "+5,5 %", "−0,7 %", and one that rounds to no change as "0,0 %". */
export const signedRate = (v) => (Math.round(Math.abs(v) * 1000) === 0 ? pct(0, 1) : signedPct(v));

/** {now, diff, rate} of a [first, last] pair. */
export function change([a, b]) {
  return { now: b, diff: b - a, rate: a ? b / a - 1 : null };
}

const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

/** Bar rows of a set of groups, signed and in reading order: the change in businesses and in per cent. */
export function groupRows(pairs, keys, names) {
  return keys.filter((k) => Array.isArray(pairs?.[k])).map((k) => {
    const c = change(pairs[k]);
    return { key: k, label: cap(names?.[k] ?? k), value: c.diff, text: `${signedInt(c.diff)} (${signedRate(c.rate)})`,
             color: c.diff < 0 ? LOSS : GAIN };
  });
}

/** One row per province of states.json, keyed by fips: businesses now, the change and the change in per cent. */
export function provinceRows(doc, states) {
  return states.map((s, idx) => {
    const p = doc.provinces?.[s.fips];
    return { key: s.fips, name: s.name, ref: idx, v: p ? change(p.total) : { now: null, diff: null, rate: null } };
  });
}

/** The table's columns: the province, its businesses now, the change and the change in per cent. */
export function columns(nameLabel, last) {
  const cell = (k, fmt) => (r) => (fin(r.v[k]) ? fmt(r.v[k]) : "–");
  return [
    { key: "name", label: nameLabel, align: "l", value: (r) => r.name, text: (r) => r.name, width: "1.2fr" },
    { key: "now", label: t("adv.eco.firms.col.now", { year: last }), value: (r) => r.v.now, text: cell("now", int) },
    { key: "diff", label: t("adv.eco.firms.col.diff"), value: (r) => r.v.diff, text: cell("diff", signedInt) },
    { key: "rate", label: t("adv.eco.firms.col.rate"), value: (r) => r.v.rate, text: cell("rate", signedRate) },
  ];
}

/** The province table's options: by name, and a row flies to its province. */
export function tableOptions(doc, app, nameLabel) {
  return {
    caption: t("adv.eco.firms.table"), rows: provinceRows(doc, app.data.states || []), rank: false, maxHeight: 360,
    sort: { key: "name", dir: "asc" }, columns: columns(nameLabel, doc.last),
    onClick: (r) => app.selectState(r.ref, { fly: true }),
  };
}

export async function mountFirms(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  if (!ctx.el.isConnected) return host.remove(); // the advisor closed while the file loaded
  try {
    if (!doc?.spain?.total || !doc.provinces) throw new Error(`${FILE}.json without spain or provinces`);
    render(ctx, host, doc);
  } catch (e) {
    console.warn("economy advisor: no businesses section", e);
    host.remove();
  }
}

function render({ app, data }, host, doc) {
  const s = change(doc.spain.total);
  const body = section(host, { title: t("adv.eco.firms.title"), kicker: t("adv.eco.firms.kicker"),
    note: esc(t("adv.eco.firms.note", { first: doc.first })) });
  body.insertAdjacentHTML("beforeend", `<p class="adv-note">${(doc.headline || []).map(esc).join(" ")}</p>`);
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.eco.firms.now", { last: doc.last }), value: int(s.now), sub: t("adv.eco.firms.nowSub") },
    // no colour on the figure: the lens's dark ends read at about 2:1 on the tile
    { label: t("adv.eco.firms.diff", { first: doc.first }), value: signedInt(s.diff), sub: signedRate(s.rate) },
  ]));
  const b = lensButton(app, LENS, t("adv.eco.firms.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }
  const bars = section(host, { title: t("adv.eco.firms.barsTitle", { first: doc.first, last: doc.last }),
    note: esc(t("adv.eco.firms.barsNote")) });
  barList(bars, { rows: groupRows(doc.spain.groups, GROUPS, doc.names?.groups), compact: true, diverging: true,
                  ariaLabel: t("adv.eco.firms.barsTitle", { first: doc.first, last: doc.last }) });
  const fold = document.createElement("details");
  fold.className = "adv-fold";
  fold.innerHTML = `<summary>${esc(t("adv.eco.firms.fold"))}</summary>`;
  bars.appendChild(fold);
  barList(fold, { rows: groupRows(doc.spain.services, SERVICES, doc.names?.services), compact: true, diverging: true,
                  ariaLabel: t("adv.eco.firms.fold") });
  const table = section(host, { title: t("adv.eco.firms.table"), note: esc(t("adv.eco.firms.tableNote")) });
  createTable(table, tableOptions(doc, app, data.levels.states.field("name").label));
  const notes = ["break", "seat", "net", "scope"].map((k) => doc.notes?.[k]).filter(Boolean).map(esc);
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, doc.sources || [], notes));
  host.insertAdjacentHTML("beforeend", creditHtml(doc));
}

/** The citation INE's licence asks for and the file's links: the table, its method, the series break, the licence. */
export function creditHtml(doc) {
  const links = Object.entries(LINKS).filter(([k]) => doc.links?.[k]).map(([k, label]) =>
    `<a href="${esc(doc.links[k])}" target="_blank" rel="noopener">${esc(label())}</a>`);
  if (!doc.credit && !links.length) return "";
  return `<p class="adv-note adv-credit">${[doc.credit && esc(doc.credit), links.join(" · ")].filter(Boolean).join(" ")}</p>`;
}
