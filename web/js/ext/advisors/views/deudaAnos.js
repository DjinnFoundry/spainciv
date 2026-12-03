// The Economy advisor's «Años para pagar la deuda», under «Hacienda» (data/deuda_anos.json from
// pipeline/build/spain_deuda_anos.py, DECISIONS A163, E437-E440): Spain's years (debt ÷ ahorro bruto of the town halls
// with a liquidation), how many town halls have no debt and how many have debt and no savings, and a table by province.
// It counts and sums town halls and never names one (E440). A map without the file (the US) gets nothing: no request,
// no DOM change.
import { esc, fin, ratio } from "../core/util.js";
import { fixed, int, pct } from "../core/fmt.js";
import { createTable } from "../core/table.js";
import { section, tiles as tilesHtml, lensButton, sourcesHtml } from "../core/view.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";

export const FILE = "deuda_anos";
export const LENS = "debt_years";

const years = (v) => t("adv.hac.years.value", { n: fixed(v, 1) });
const none = () => t("adv.hac.years.none");

/** One row per province of states.json, keyed by fips: its years, the share of its reporting town halls without debt
 *  and how many have debt and no savings; all null where no town hall reported. */
export function provinceRows(doc, states) {
  return states.map((s, idx) => {
    const f = doc.provinces[s.fips] ?? {};
    return { key: s.fips, name: s.name, ref: idx,
      v: { years: f.years ?? null, noDebt: ratio(f.no_debt, f.reporting), noSavings: f.reporting ? f.no_savings : null } };
  });
}

/** The table's columns: the province, its years, the share without debt and the count without savings. */
export function columns(nameLabel) {
  const cell = (k, fmt) => (r) => (fin(r.v[k]) ? fmt(r.v[k]) : none());
  return [
    { key: "name", label: nameLabel, align: "l", value: (r) => r.name, text: (r) => r.name, width: "1.2fr" },
    { key: "years", label: t("adv.hac.years.col.years"), value: (r) => r.v.years, text: cell("years", (v) => fixed(v, 1)) },
    { key: "noDebt", label: t("adv.hac.years.col.noDebt"), value: (r) => r.v.noDebt, text: cell("noDebt", (v) => pct(v, 0)) },
    { key: "noSavings", label: t("adv.hac.years.col.noSavings"), value: (r) => r.v.noSavings, text: cell("noSavings", int) },
  ];
}

/** The three tiles: Spain's years, the town halls without debt of those that reported, and those with debt and no
 *  savings. `color(id)` gives a lens category's colour; the no-savings purple is too dark for a figure on the tile
 *  (about 2.5:1), so that one keeps the default. */
export function tiles(doc, color = () => undefined) {
  const s = doc.spain;
  return [
    { label: t("adv.hac.years.spain"), value: fin(s.years) ? years(s.years) : none(),
      sub: t("adv.hac.years.spain.sub", { year: doc.year }) },
    { label: t("adv.hac.years.noDebt"), value: int(s.no_debt), sub: t("adv.hac.years.noDebt.sub", { of: int(s.reporting) }),
      color: color("no_debt") },
    { label: t("adv.hac.years.noSavings"), value: int(s.no_savings), sub: t("adv.hac.years.noSavings.sub", { year: doc.year }) },
  ];
}

export async function mountDebtYears(host, ctx) {
  // Only a map that lists the file asks for it.
  if (!country().data?.includes(FILE)) return null;
  const { app, data } = ctx;
  const doc = await app.loadData(FILE).catch(() => null);
  if (!doc?.spain || !doc.provinces || !host.isConnected) return null;
  const box = document.createElement("div");
  host.appendChild(box);
  const lens = app.lensById?.get(LENS);
  const color = (id) => lens?.categories?.find((c) => c.id === id)?.color;

  const body = section(box, { title: t("adv.hac.years.title"), note: esc(t("adv.hac.years.note", { year: doc.year })) });
  body.insertAdjacentHTML("beforeend", tilesHtml(tiles(doc, color)));
  const b = lensButton(app, LENS);
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-lensbtns";
    row.appendChild(b);
    body.appendChild(row);
  }
  createTable(body, {
    caption: t("adv.hac.years.table"), rows: provinceRows(doc, app.data.states || []), rank: false, maxHeight: 360,
    sort: { key: "name", dir: "asc" }, columns: columns(data.levels.states.field("name").label),
    onClick: (r) => app.selectState(r.ref, { fly: true }),
  });
  box.insertAdjacentHTML("beforeend", sourcesHtml(data, doc.sources, [t("adv.hac.years.c1"), t("adv.hac.years.c2")]));
  return box;
}
