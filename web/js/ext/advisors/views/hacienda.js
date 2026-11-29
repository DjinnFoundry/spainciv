// The Economy advisor's «Hacienda» section: income tax, town hall budgets and debt by province (data/hacienda.json,
// pipeline/build/spain_hacienda.py). A map without that file (the US) gets nothing: no section, no DOM change.
import { esc, fin, ratio } from "../core/util.js";
import { dollars, int, pct } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, segmented, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";

export const FILE = "hacienda";
export const LENSES = ["irpf", "irpf_share", "municipal_spending", "municipal_taxes", "municipal_debt"];

/** One row per province of states.json: its figures from the doc, keyed by fips. */
export function provinceRows(doc, states) {
  return states.map((s, idx) => {
    const irpf = doc.irpf.provinces[s.fips] ?? null;
    const b = doc.budgets.provinces[s.fips] ?? {};
    const d = doc.debt.provinces[s.fips] ?? {};
    return {
      key: s.fips, name: s.name, ref: idx, foral: irpf === null,
      v: {
        per_return: irpf?.per_return ?? null, share: irpf?.share ?? null,
        spending: ratio(b.spending, b.residents_reporting), covered: ratio(b.residents_reporting, b.residents),
        taxes: ratio(b.taxes, b.residents_reporting), debt: d.per_capita ?? null,
      },
    };
  });
}

const euros = (v) => (fin(v) ? dollars(v) : "–");
/** "31 de diciembre de 2025" / "31 December 2025" for an ISO date. */
export const dayText = (iso) => new Intl.DateTimeFormat(country().locale, { day: "numeric", month: "long", year: "numeric",
  timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));
/** The area shares of a doc's budget figures (Spain's or a province's), largest first. */
export const areaRows = (figures) => Object.entries(figures?.areas || {}).sort((a, b) => b[1] - a[1])
  .map(([k, v]) => ({ key: k, label: t(`adv.hac.area.${k}`), value: v, text: pct(v, 1) }));
/** An IRPF cell: the figure, or «régimen foral» in the four provinces the AEAT statistic leaves out. */
export const irpfCell = (r, text) => (r.foral ? `<span class="sub">${esc(t("adv.hac.foral"))}</span>` : esc(text));

/** The table's two views: euros (per return or per inhabitant) and shares (of gross income, of the residents). */
export function tableViews(nameLabel) {
  const name = { key: "name", label: nameLabel, align: "l", value: (r) => r.name, text: (r) => r.name, width: "1.2fr" };
  const share = (x) => (fin(x) ? pct(x, x < 0.1 ? 1 : 0) : "–");
  return {
    euros: [
      name,
      { key: "per_return", label: t("adv.hac.col.irpf"), short: t("adv.hac.col.irpf.short"), value: (r) => r.v.per_return, html: (r) => irpfCell(r, euros(r.v.per_return)) },
      { key: "spending", label: t("adv.hac.col.spending"), value: (r) => r.v.spending, text: (r) => euros(r.v.spending) },
      { key: "taxes", label: t("adv.hac.col.taxes"), short: t("adv.hac.col.taxes.short"), value: (r) => r.v.taxes, text: (r) => euros(r.v.taxes) },
      { key: "debt", label: t("adv.hac.col.debt"), value: (r) => r.v.debt, text: (r) => euros(r.v.debt) },
    ],
    shares: [
      name,
      { key: "share", label: t("adv.hac.col.share"), value: (r) => r.v.share, html: (r) => irpfCell(r, fin(r.v.share) ? pct(r.v.share, 1) : "–") },
      { key: "covered", label: t("adv.hac.col.covered"), value: (r) => r.v.covered, text: (r) => share(r.v.covered) },
    ],
  };
}

export async function mountHacienda(ctx) {
  const { app, data, el } = ctx;
  // Only a map that lists the file asks for it: the US site, which lists none, never requests it (no 404).
  if (!country().data?.includes(FILE)) return null;
  const doc = await app.loadData(FILE).catch(() => null);
  if (!doc || !el.isConnected) return null;
  const { irpf, budgets, debt } = doc;
  const host = document.createElement("div");
  // After the economy's own caveats and sources, so each section keeps its own.
  el.appendChild(host);

  const body = section(host, { title: t("adv.hac.title"), note: esc(t("adv.hac.note", { year: budgets.year })) });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.hac.irpf"), value: euros(irpf.spain.per_return), sub: t("adv.hac.irpf.sub", { year: irpf.year }) },
    { label: t("adv.hac.spending"), value: euros(ratio(budgets.spain.spending, budgets.spain.residents_reporting)),
      sub: t("adv.hac.spending.sub", { n: int(budgets.spain.reporting), of: int(budgets.spain.municipalities), year: budgets.year }) },
    { label: t("adv.hac.debt"), value: euros(debt.spain.per_capita), sub: t("adv.hac.debt.sub", { date: dayText(debt.date) }) },
  ]));
  const buttons = document.createElement("div");
  buttons.className = "adv-lensbtns";
  for (const id of LENSES) {
    const b = lensButton(app, id);
    if (b) buttons.appendChild(b);
  }
  body.appendChild(buttons);

  const rows = provinceRows(doc, app.data.states || []);
  const views = tableViews(data.levels.states.field("name").label);
  const controls = document.createElement("div");
  controls.className = "adv-row";
  body.appendChild(controls);
  segmented(controls, {
    label: t("adv.hac.view"), value: "euros",
    options: Object.keys(views).map((v) => ({ value: v, label: t(`adv.hac.view.${v}`) })),
    onChange: (v) => table.setColumns(views[v]),
  });
  const table = createTable(body, {
    caption: t("adv.hac.table"), rows, rank: false, maxHeight: 360, sort: { key: "name", dir: "asc" },
    columns: views.euros,
    onClick: (r) => { app.selectState(r.ref, { fly: true }); showAreas(r); },
  });

  // What the town halls spend on: Spain's, or the province of the last row clicked.
  const aBody = section(host, { title: t("adv.hac.areas"), note: esc(t("adv.hac.areas.note", { year: budgets.year })) });
  function showAreas(row) {
    aBody.replaceChildren();
    aBody.insertAdjacentHTML("beforeend", `<div class="adv-row"><b>${esc(row ? row.name : t("adv.hac.spain"))}</b>${
      row ? `<button type="button" class="adv-link" data-spain>${esc(t("adv.hac.backSpain"))}</button>` : ""}</div>`);
    aBody.querySelector("[data-spain]")?.addEventListener("click", () => showAreas(null));
    barList(aBody, { ariaLabel: t("adv.hac.areas"), rows: areaRows(row ? budgets.provinces[row.key] : budgets.spain) });
  }
  showAreas(null);
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, [irpf.source, budgets.source, debt.source], [
    t("adv.hac.c1"), t("adv.hac.c2"), t("adv.hac.c3"),
  ]));
  return host;
}
