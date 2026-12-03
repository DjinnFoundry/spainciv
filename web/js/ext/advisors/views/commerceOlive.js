// Commerce advisor, "Aceite: del olivo a la botella" / "Olive oil: grove to bottle" (Spain; aceite.json from
// pipeline/build/spain_aceite.py, DECISIONS E427): Spain's olive grove, mills, oil made and oil shipped abroad; the
// chain chart, where each of the largest units gets three bars, its share of Spain's grove, of its oil made and of
// its oil exported; and a table of every unit with the lens's category. A map without the file never asks for it.
import { esc, fin } from "../core/util.js";
import { int, pct, count3 } from "../core/fmt.js";
import { createTable } from "../core/table.js";
import { section, tiles, lensButton } from "../core/view.js";
import { t } from "../../../i18n.js";
import { longDate } from "../../../format.js";
import { country } from "../../../app/country.js";

const FILE = "aceite";
const LENS = "aceite_cadena";
export const SOURCES = ["simo_aceite", "aeat_comercio_exterior_territorial", "ine_censo_cultivos"];
const TOP = 10;
// The three steps: one blue from light to dark, in the order of the chain (always top, middle, bottom of a row). No
// colour of the lens's ramp, whose dots sit in the table below with another meaning (E427).
export const STEPS = [
  { key: "ha", color: "#c4dcf6" },
  { key: "made", color: "#6aa6e6" },
  { key: "exported", color: "#3068c0" },
];

/** A share as the chart prints it: «<1 %» for a positive share that would round to 0. */
export const share = (v) => (fin(v) && v > 0 && v < 0.005 ? `<${pct(0.01, 0)}` : pct(v, 0));
/** Whole tonnes for a table cell: «<1» for a positive figure that would round to 0. */
export const wholeTons = (v) => (!fin(v) ? "–" : v > 0 && v < 0.5 ? "<1" : int(v));
/** Tonnes abroad per tonne made, two decimals: «<0,01» for a positive ratio that would round to 0. */
export const perTonne = (v) => (!fin(v) ? "–" : v > 0 && v < 0.005 ? `<${(0.01).toLocaleString(country().locale, { minimumFractionDigits: 2 })}`
  : v.toLocaleString(country().locale, { maximumFractionDigits: 2 }));

/** Each SIMO unit's share of Spain's olive grove, oil made and oil exported (null where the grove has no figure). */
export function shares(doc) {
  const s = doc?.spain || {};
  const of = (v, total) => (fin(v) && total > 0 ? v / total : null);
  return (doc?.units || []).map((u, i) => ({
    key: `u${i}`, unit: i, label: u.name, provinces: u.provinces, grouped: u.grouped,
    ha: of(u.olive_ha, s.olive_ha), made: of(u.oil_t, s.oil_t), exported: of(u.exported_t, s.exported_t),
  }));
}

/** The chain chart's rows: the TOP units by the largest of their three shares, largest first; ties by name. */
export function chainRows(doc, n = TOP) {
  const big = (r) => Math.max(r.ha ?? 0, r.made ?? 0, r.exported ?? 0);
  return shares(doc).sort((a, b) => big(b) - big(a) || String(a.label).localeCompare(String(b.label))).slice(0, n);
}

/** The table's rows: every SIMO unit, then each province SIMO does not list (no registered mill: mills and oil made
 *  are null, not 0). */
export function tableRows(doc) {
  const rows = (doc?.units || []).map((u, i) => ({
    key: `u${i}`, name: u.name, provinces: u.provinces, grouped: u.grouped, ha: u.olive_ha, mills: u.mills,
    made: u.oil_t, bottlers: u.bottlers, exported: u.exported_t, ratio: u.ratio, category: u.category,
  }));
  for (const [code, p] of Object.entries(doc?.provinces || {})) {
    if (p.unit != null) continue;
    rows.push({ key: `p${code}`, name: doc.names?.[code] ?? code, provinces: [code], grouped: false, ha: p.olive_ha,
      mills: null, made: null, bottlers: null, exported: p.exported_t, ratio: null, category: p.category, absent: true });
  }
  return rows;
}

/** The fold's figures: the two export totals and their gap, the tonnes with no province, pomace oil. */
export function crossCheck(doc) {
  const s = doc?.spain || {};
  return { aeat: s.exported_t, simo: s.exported_t_simo, gap: s.exported_t_simo ? s.exported_t / s.exported_t_simo - 1 : null,
           unassigned: s.unassigned_t, pomace: s.pomace_exported_t };
}

/** "2024-10" → "octubre de 2024" / "October 2024"; "2026-01-27" → the long date. Anything else as it is. */
export function when(iso) {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(iso || "");
  if (!m) return iso || "";
  if (m[3]) return longDate(+m[1], +m[2], +m[3]);
  return new Intl.DateTimeFormat(country().locale || "en-US", { month: "long", year: "numeric", timeZone: "UTC" })
    .format(Date.UTC(+m[1], +m[2] - 1, 1));
}

const tons = (v) => (fin(v) ? t("adv.tons", { v: v >= 1e4 ? count3(v) : int(v) }) : "–");

/** Mount the section in ctx.el; returns the sources it cites (none without aceite.json). */
export async function mountOlive(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return []; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  try {
    if (!Array.isArray(doc?.units) || !doc?.spain) throw new Error(`${FILE}.json without units or spain`);
    render(ctx, host, doc);
    return SOURCES;
  } catch (e) {
    console.warn("commerce advisor: no olive oil section", e);
    host.remove();
    return [];
  }
}

function render({ app, link }, host, doc) {
  const lens = app.lensById?.get(LENS);
  const catOf = (k) => (k == null ? null : lens?.categories?.[k]);
  const s = doc.spain;
  const fips = (app.w.raw.states || []).map((st) => st.fips);
  const names = Object.fromEntries((app.w.raw.states || []).map((st) => [st.fips, st.name]));
  const cellsOf = (provinces) => {
    const want = new Set(provinces), cells = new Set(), own = app.w.raw.owner;
    for (let i = 0; i < own.length; i++) if (own[i] >= 0 && want.has(fips[own[i]])) cells.add(i);
    return cells;
  };
  const mark = (r) => ({ cells: cellsOf(r.provinces), dimOthers: true, label: r.label ?? r.name });

  const body = section(host, { title: t("adv.com.olive.title"), kicker: t("adv.com.olive.kicker", { campaign: doc.campaign }),
    note: esc(t("adv.com.olive.note")) });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.com.olive.ha"), value: t("adv.com.olive.haValue", { v: int(s.olive_ha) }), sub: t("adv.com.olive.haSub", { year: s.olive_ha_census_year }), color: STEPS[0].color },
    { label: t("adv.com.olive.mills"), value: int(s.mills), sub: t("adv.com.olive.millsSub", { n: int(s.bottlers) }) },
    { label: t("adv.com.olive.made"), value: tons(s.oil_t), sub: t("adv.com.olive.madeSub", { campaign: doc.campaign }), color: STEPS[1].color },
    { label: t("adv.com.olive.exported"), value: tons(s.exported_t), sub: t("adv.com.olive.exportedSub"), color: STEPS[2].color },
  ]));

  // --- the chain ---------------------------------------------------------------------------------------------------
  const cBody = section(host, { title: t("adv.com.olive.chainTitle"), note: esc(t("adv.com.olive.chainNote")) });
  const stepLabel = (k) => t(`adv.com.olive.step.${k}`);
  cBody.insertAdjacentHTML("beforeend", `<div class="adv-swatches" role="list">${STEPS.map((st) =>
    `<span class="adv-sw" role="listitem"><i style="background:${esc(st.color)}"></i><span class="lb">${esc(stepLabel(st.key))}</span></span>`).join("")}</div>`);
  const rows = chainRows(doc);
  const max = Math.max(1e-9, ...rows.flatMap((r) => STEPS.map((st) => r[st.key] ?? 0)));
  const chart = document.createElement("div");
  chart.className = "adv-chain";
  chart.setAttribute("role", "list");
  chart.setAttribute("aria-label", t("adv.com.olive.chainTitle"));
  chart.innerHTML = rows.map((r) => `<button type="button" role="listitem" class="adv-chain-row" data-key="${esc(r.key)}"
      aria-label="${esc(`${r.label}: ${STEPS.map((st) => `${stepLabel(st.key)} ${share(r[st.key])}`).join(", ")}`)}">
      <span class="lb">${esc(r.label)}</span>
      ${STEPS.map((st) => `<span class="bar"><span class="tr"><i style="width:${((r[st.key] ?? 0) / max * 100).toFixed(2)}%;background:${esc(st.color)}"></i></span><span class="vl">${share(r[st.key])}</span></span>`).join("")}
    </button>`).join("");
  cBody.appendChild(chart);
  const byKey = new Map(rows.map((r) => [r.key, r]));
  chart.addEventListener("pointerover", (e) => { const k = e.target.closest?.("[data-key]")?.dataset.key; link.hover(k ? mark(byKey.get(k)) : null); });
  chart.addEventListener("pointerleave", () => link.hover(null));
  chart.addEventListener("click", (e) => { const k = e.target.closest?.("[data-key]")?.dataset.key; if (k) link.base(mark(byKey.get(k)), { frame: true }); });

  // --- every unit --------------------------------------------------------------------------------------------------
  const tBody = section(host, { title: t("adv.com.olive.tableTitle"), note: esc(t("adv.com.olive.tableNote")) });
  const tableHost = document.createElement("div");
  tBody.appendChild(tableHost);
  const dot = (k) => { const c = catOf(k); return c ? `<span class="aq-dot" role="img" aria-label="${esc(c.name)}" style="--dc:${esc(c.color)}"></span>` : ""; };
  createTable(tableHost, {
    caption: t("adv.com.olive.tableTitle"), rank: true, maxHeight: 340, rowH: 34, search: t("adv.com.olive.search"),
    rows: tableRows({ ...doc, names }),
    searchText: (r) => [r.name, ...r.provinces.map((p) => names[p])].join(" "), // a province inside a SIMO group too
    columns: [
      { key: "name", label: t("adv.com.olive.colName"), value: (r) => r.name, align: "l", width: "minmax(96px,1fr)",
        html: (r) => `${dot(r.category)} ${esc(r.name)}`,
        tip: (r) => [r.name, catOf(r.category)?.name, r.absent ? t("adv.com.olive.absent") : null].filter(Boolean).join(", ") },
      { key: "ha", label: t("adv.com.olive.colHa"), value: (r) => r.ha, text: (r) => (fin(r.ha) ? int(r.ha) : "–"), align: "r", width: "58px", hideBelow: 420 },
      { key: "mills", label: t("adv.com.olive.colMills"), value: (r) => r.mills, text: (r) => (fin(r.mills) ? int(r.mills) : "–"), align: "r", width: "36px", hideBelow: 380 },
      { key: "made", label: t("adv.com.olive.colMade"), value: (r) => r.made, text: (r) => wholeTons(r.made), align: "r", width: "58px" },
      { key: "bottlers", label: t("adv.com.olive.colBottlers"), value: (r) => r.bottlers, text: (r) => (fin(r.bottlers) ? int(r.bottlers) : "–"), align: "r", width: "36px", hideBelow: 480 },
      { key: "exported", label: t("adv.com.olive.colExported"), value: (r) => r.exported, text: (r) => wholeTons(r.exported), align: "r", width: "58px" },
      { key: "ratio", label: t("adv.com.olive.colRatio"), value: (r) => r.ratio, text: (r) => perTonne(r.ratio), align: "r", width: "38px",
        tip: (r) => (fin(r.ratio) ? t("adv.com.olive.ratioTip") : t("adv.com.olive.noRatio")) },
    ],
    sort: { key: "made", dir: "desc" },
    onHover: (r) => link.hover(r ? mark(r) : null),
  });
  const b = lensButton(app, LENS, t("adv.com.olive.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    tBody.appendChild(row);
  }

  // --- exact figures and sources -----------------------------------------------------------------------------------
  const x = crossCheck(doc);
  const fBody = section(host, { title: t("adv.com.olive.foldTitle"), open: false });
  fBody.innerHTML = [
    t("adv.com.olive.fold.exports", { aeat: int(x.aeat), simo: int(x.simo), gap: pct(Math.abs(x.gap ?? 0), 1),
      from: when(doc.exports_window?.[0]), to: when(doc.exports_window?.[1]), definitive: when(doc.exports_definitive_through),
      updated: when(doc.exports_updated) }),
    t("adv.com.olive.fold.unassigned", { t: int(x.unassigned) }),
    t("adv.com.olive.fold.pomace", { t: int(x.pomace) }),
    t("adv.com.olive.fold.mills", { mills: int(s.mills), reporting: int(s.mills_reporting), made: int(s.oil_t), coop: pct(s.cooperative_t / s.oil_t, 0),
      bottlers: int(s.bottlers), large: int(s.bottlers_large), operators: int(s.operators), updated: when(doc.simo_updated) }),
    t("adv.com.olive.fold.grove", { ha: int(s.olive_ha), year: s.olive_ha_census_year }),
    t("adv.com.olive.fold.origin"),
  ].map((p) => `<p class="adv-note">${esc(p)}</p>`).join("");
}
