// Land advisor, "Land classification" section (Spain; clasificacion_suelo.json from pipeline/build/spain_zoning.py,
// DECISIONS E275–E277): the classes of the town plans as the Ministry's SIU publishes them for Spain and by province,
// how many municipalities have a map, the planning instruments in force and how old the SIU's data is. Nothing shows
// on a map without the file.
import { esc, fin } from "../core/util.js";
import { pct, int } from "../core/fmt.js";
import { barList, shareBar } from "../core/charts.js";
import { section, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";

const FIGURES = ["plan_general", "normas_subsidiarias", "delimitacion", "sin_planeamiento"];
const LENSES = [["suelo_urbano", "adv.land.zoning.urbanLens"], ["suelo_urbanizable", "adv.land.zoning.zonedLens"],
  ["plan_age", "adv.land.zoning.ageLens"]];

/** Bar rows of the provinces by the share of their classified land zoned for development (Σ km² ÷ Σ km², from the
 *  file), highest first; a province without a SIU map goes last, unranked. `partial` marks a province where fewer
 *  than half the municipalities have a map (its share is theirs alone). `states` is states.json (fips, name). */
export function provinceRows(doc, states) {
  const rows = (states || []).map((s, ref) => {
    const p = doc?.provinces?.[s.fips];
    const value = p?.shares?.urbanizable;
    const partial = fin(value) && p.municipalities * 2 < p.of;
    return {
      key: s.fips, label: partial ? `${s.name} *` : s.name, ref, value: fin(value) ? value : null, unranked: !fin(value), partial,
      text: fin(value) ? pct(value, 1) : "–",
      sub: p ? t("adv.land.zoning.mapped", { n: p.of, mapped: int(p.municipalities), of: int(p.of) }) : "",
    };
  });
  return rows.sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) || a.label.localeCompare(b.label));
}

/** Bar rows of the municipalities by planning instrument in force, in the SIU's order. */
export function figureRows(doc) {
  const f = doc?.plans?.figures || {};
  return FIGURES.map((k) => ({ key: k, label: t(`adv.land.zoning.fig.${k}`), value: f[k] ?? 0, text: int(f[k] ?? 0) }));
}

/** Bar rows of a {"1960": n, …} count of years by decade, oldest first; the last decade ends at `last` (the year of
 *  the plan list), not after it. */
export function decadeRows(counts, last) {
  return Object.keys(counts || {}).sort().map((y) => ({
    key: y, label: t("adv.land.zoning.decade", { from: y, to: String(Math.min(+y + 9, last ?? Infinity)) }),
    value: counts[y], text: int(counts[y]),
  }));
}

export async function mountZoning(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes("clasificacion_suelo")) return; // only maps with the SIU file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData("clasificacion_suelo").catch(() => null);
  try {
    if (!doc?.classes) throw new Error("clasificacion_suelo.json without classes");
    render(ctx, host, doc);
  } catch (e) {
    console.warn("land advisor: no land classification section", e);
    host.remove();
  }
}

function render({ app, data, link }, host, doc) {
  const cls = Object.fromEntries(doc.classes.map((c) => [c.id, c]));
  const c = doc.coverage;
  const body = section(host, { title: t("adv.land.zoning.title"), kicker: t("adv.land.zoning.kicker"), note: esc(t("adv.land.zoning.note")) });
  body.insertAdjacentHTML("beforeend", tiles([
    ...doc.classes.map((k) => ({ label: k.short || k.name, value: pct(k.share, 1), sub: t("adv.land.zoning.ofClassified"), color: k.color })),
    { label: t("adv.land.zoning.coverage"), value: int(c.municipalities), sub: t("adv.land.zoning.coverageSub", { of: int(c.of) }) },
    { label: t("adv.land.zoning.coveragePop"), value: pct(c.population_share, 1), sub: t("adv.land.zoning.coverageArea", { area: pct(c.area_share, 0) }) },
  ]));
  // No legend: it rescales to 100 %, and the published row adds up to 100.23 %; the tiles give the shares as published.
  shareBar(body, { legend: false, parts: doc.classes.map((k) => ({ key: k.id, label: k.name, value: k.share, color: k.color, text: pct(k.share, 1) })) });
  const lensRow = document.createElement("div");
  lensRow.className = "adv-row";
  for (const [id, key] of LENSES) {
    const b = lensButton(app, id, t(key));
    if (b) lensRow.appendChild(b);
  }
  body.appendChild(lensRow);

  // --- provinces by land zoned for development ---------------------------------------------------------------
  const pBody = section(host, { title: t("adv.land.zoning.provTitle"), note: esc(t("adv.land.zoning.provNote")) });
  const provinces = data.levels.states;
  const color = cls.urbanizable?.color;
  barList(pBody, {
    rows: provinceRows(doc, app.w.raw.states || []).map((r) => ({ ...r, row: provinces.rows[r.ref], color: r.partial && color ? `${color}66` : color })),
    rank: true, compact: true, ariaLabel: t("adv.land.zoning.provTitle"),
    onHover: (r) => link.hover(r?.row ? rowsHighlight(provinces, [r.row]) : null),
    onClick: (r) => r?.row && provinces.focus(r.row),
  });

  // --- planning instruments, and how they relate to the map ---------------------------------------------------
  const plans = doc.plans, m = plans.mismatch, u = doc.updated;
  const fBody = section(host, { title: t("adv.land.zoning.plansTitle"), note: esc(t("adv.land.zoning.plansNote", {
    day: plans.day, median: plans.median_year, n: int(m.municipalities), mapped: int(m.of), newer: int(m.newer),
    first: u.first, last: u.last, updatedMedian: u.median,
  })) });
  barList(fBody, { rows: figureRows(doc), compact: true, ariaLabel: t("adv.land.zoning.plansTitle") });
  fBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(t("adv.land.zoning.decadesTitle"))}</h4>`);
  barList(fBody, { rows: decadeRows(plans.decades, +plans.snapshot.slice(0, 4)), compact: true, ariaLabel: t("adv.land.zoning.decadesTitle") });

  // --- what each class means ----------------------------------------------------------------------------------
  const lBody = section(host, { title: t("adv.land.zoning.lawTitle"), note: esc(doc.law) });
  lBody.insertAdjacentHTML("beforeend", doc.classes.map((k) => `<p class="adv-note"><span class="dot" style="background:${esc(k.color)}"></span><b>${esc(k.name)}</b>: ${esc(k.description)}</p>`).join(""));
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, ["siu_clases_suelo"], [
    t("adv.land.zoning.c1"), t("adv.land.zoning.c2"),
  ]));
  host.querySelector(".adv-sources")?.classList.add("wrap-vintage");
}
