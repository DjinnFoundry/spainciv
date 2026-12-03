// The Economy advisor's «Hacienda» section: income tax, town hall budgets and debt by province (data/hacienda.json,
// pipeline/build/spain_hacienda.py) and, where the map also has data/pmp.json (pipeline/build/spain_pmp.py), how many
// town halls pay their suppliers late. A map without hacienda.json (the US) gets nothing: no section, no DOM change.
import { esc, fin, ratio } from "../core/util.js";
import { dollars, int, pct } from "../core/fmt.js";
import { euros100 } from "../../cien/model.js";
import { barList } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, segmented, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { hasVoice, mountVoice } from "../core/voice.js";
import { mountDebtYears } from "./deudaAnos.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";

export const FILE = "hacienda";
export const PMP_FILE = "pmp";
export const LENSES = ["irpf", "irpf_share", "municipal_spending", "municipal_taxes", "municipal_debt", "payment_period",
  "cada_100"];
export const CIEN_SIDES = ["gasto", "ingreso"];

/** Of a pmp.json count (Spain's or a province's): the share of town halls that reported, and of those with payments
 * the shares over 30 and over 60 days. Counts of town halls, whatever period each one reports: never a mean of days. */
export function payShares(c) {
  const paying = c ? c.reporting - c.no_operations : null;
  return { reported: ratio(c?.reporting, c?.municipalities), over30: ratio(c?.over_limit, paying),
           over60: ratio(c?.over_60, paying) };
}

/** One row per province of states.json: its figures from the doc (and from pmp.json when given), keyed by fips. */
export function provinceRows(doc, states, pmp = null) {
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
        ...(pmp ? payShares(pmp.provinces[s.fips]) : {}),
      },
    };
  });
}

const euros = (v) => (fin(v) ? dollars(v) : "–");
/** "31 de diciembre de 2025" / "31 December 2025" for an ISO date. */
export const dayText = (iso) => new Intl.DateTimeFormat(country().locale, { day: "numeric", month: "long", year: "numeric",
  timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));
/** Euros of every 100 by slice of one side (gasto, ingreso) of a doc's budget figures (Spain's or a province's),
 * largest first, named from the doc's own slices; a province's rows carry Spain's figure beside them (`spain`). */
export function cienRows(budgets, figures, side, spain = null) {
  const names = new Map((budgets.sides?.[side]?.slices || []).map((s) => [s.id, s.name]));
  return Object.entries(figures?.cien?.[side] || {}).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({
    key: k, label: names.get(k) ?? k, value: v, text: euros100(v),
    ...(spain ? { sub: t("cien.spainValue", { value: euros100(spain.cien[side][k]) }) } : {}),
  }));
}
/** An IRPF cell: the figure, or «régimen foral» in the four provinces the AEAT statistic leaves out. */
export const irpfCell = (r, text) => (r.foral ? `<span class="sub">${esc(t("adv.hac.foral"))}</span>` : esc(text));

/** The table's views: euros (per return or per inhabitant) and shares (of gross income, of the residents), and with
 * pmp.json the town halls' payments to suppliers. */
export function tableViews(nameLabel, pay = false) {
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
    ...(pay ? { pay: [
      name,
      ...["reported", "over30", "over60"].map((k) => ({ key: k, label: t(`adv.hac.pay.col.${k}`),
        short: t(`adv.hac.pay.col.${k}.short`), value: (r) => r.v[k],
        text: (r) => (fin(r.v[k]) ? share(r.v[k]) : t("adv.hac.pay.none")) })),
    ] } : {}),
  };
}

/** The two tiles of pmp.json: town halls over the legal limit of those with payments, and those that did not report. */
export function payTiles(pmp) {
  const s = pmp.spain;
  return [
    { label: t("adv.hac.pay.over", { limit: pmp.limit }), value: int(s.over_limit),
      sub: t("adv.hac.pay.over.sub", { of: int(s.reporting - s.no_operations) }) },
    { label: t("adv.hac.pay.missing"), value: int(s.municipalities - s.reporting),
      sub: t("adv.hac.pay.missing.sub", { of: int(s.municipalities) }) },
  ];
}

/** «Cada 100 €»: where each 100 € goes and comes from, Spain's or the province of the last row clicked, with a switch
 * between the two sides that keeps the province. Returns show(row | null) for a province row ({key, name}) or Spain. */
export function mountCien(host, budgets) {
  const body = section(host, { title: t("adv.hac.cien"), note: esc(t("adv.hac.cien.note", { year: budgets.year })) });
  let shown = null, side = CIEN_SIDES[0];
  function show(row = shown) {
    shown = row;
    body.replaceChildren();
    body.insertAdjacentHTML("beforeend", `<div class="adv-row"><b>${esc(row ? row.name : t("adv.hac.spain"))}</b>${
      row ? `<button type="button" class="adv-link" data-spain>${esc(t("adv.hac.backSpain"))}</button>` : ""}</div>`);
    body.querySelector("[data-spain]")?.addEventListener("click", () => show(null));
    const controls = body.appendChild(document.createElement("div"));
    controls.className = "adv-row";
    segmented(controls, {
      label: t("adv.hac.cien"), value: side,
      options: CIEN_SIDES.map((s) => ({ value: s, label: t(`adv.hac.cien.${s}`) })), // plural: Spain's or a province's town halls
      onChange: (s) => { side = s; show(); },
    });
    // wrap: a long slice name keeps «España: x» whole on a line of its own instead of cutting it
    barList(body, { ariaLabel: t(`adv.hac.cien.${side}`), wrap: true,
                    rows: cienRows(budgets, row ? budgets.provinces[row.key] : budgets.spain, side, row ? budgets.spain : null) });
  }
  show(null);
  return show;
}

export async function mountHacienda(ctx) {
  const { app, data, el } = ctx;
  // Only a map that lists the file asks for it: the US site, which lists none, never requests it (no 404).
  if (!country().data?.includes(FILE)) return null;
  const doc = await app.loadData(FILE).catch(() => null);
  if (!doc || !el.isConnected) return null;
  const { irpf, budgets, debt } = doc;
  // The payment counts only where the map lists their file; a file that does not load leaves the section as it was.
  const pmp = country().data.includes(PMP_FILE) ? await app.loadData(PMP_FILE).catch(() => null) : null;
  if (!el.isConnected) return null;
  const host = document.createElement("div");
  // After the economy's own caveats and sources, so each section keeps its own.
  el.appendChild(host);

  const body = section(host, { title: t("adv.hac.title"), note: esc(t("adv.hac.note", { year: budgets.year })) });
  if (hasVoice("hacienda")) {
    const voice = body.appendChild(document.createElement("div"));
    mountVoice(voice, ctx, "hacienda").catch((err) => console.error("hacienda voice failed", err));
  }
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.hac.irpf"), value: euros(irpf.spain.per_return), sub: t("adv.hac.irpf.sub", { year: irpf.year }) },
    { label: t("adv.hac.spending"), value: euros(ratio(budgets.spain.spending, budgets.spain.residents_reporting)),
      sub: t("adv.hac.spending.sub", { n: int(budgets.spain.reporting), of: int(budgets.spain.municipalities), year: budgets.year }) },
    { label: t("adv.hac.debt"), value: euros(debt.spain.per_capita), sub: t("adv.hac.debt.sub", { date: dayText(debt.date) }) },
    ...(pmp ? payTiles(pmp) : []),
  ]));
  const buttons = document.createElement("div");
  buttons.className = "adv-lensbtns";
  for (const id of LENSES) {
    const b = lensButton(app, id);
    if (b) buttons.appendChild(b);
  }
  body.appendChild(buttons);

  const rows = provinceRows(doc, app.data.states || [], pmp);
  const views = tableViews(data.levels.states.field("name").label, !!pmp);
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
    onClick: (r) => { app.selectState(r.ref, { fly: true }); showCien(r); },
  });
  const showCien = mountCien(host, budgets);
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, [irpf.source, budgets.source, debt.source,
    ...(pmp ? [pmp.source] : [])], [
    t("adv.hac.c1"), t("adv.hac.c2"), t("adv.hac.c3"), t("adv.hac.c4"), ...(pmp ? [t("adv.hac.pay.c", { limit: pmp.limit })] : []),
  ]));
  host.querySelector(".adv-sources")?.classList.add("wrap-vintage"); // the PMP's long vintage (advisors.css)
  mountDebtYears(host, ctx).catch((err) => console.error("debt years section failed", err)); // where deuda_anos.json exists
  return host;
}
