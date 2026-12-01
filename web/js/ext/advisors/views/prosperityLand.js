// Prosperity advisor, "Land" section (Spain; suelo.json from pipeline/build/spain_land.py, DECISIONS E145–E146): the
// Catastro's urban cadastral value for Spain and by province, against the Ministry's price of urban land sold, which
// also covers the four foral provinces the Catastro leaves out. Nothing shows on a map without suelo.json.
import { esc, fin } from "../core/util.js";
import { money, pct, count3, int } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, tiles, segmented, lensButton, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";

const MODES = ["catastro", "mivau"];

const perM2 = (v) => (fin(v) ? t("adv.pros.land.perM2", { v: money(v) }) : "–");

/** Bar rows of the provinces for one measure: "catastro" (urban land €/m², null in the foral provinces) or "mivau"
 *  (median price of land sold over the last four quarters, with the sales). Highest first; those without a figure
 *  last, unranked, with a dash and the reason. `states` is states.json (fips, name). */
export function provinceRows(suelo, states, mode = "catastro") {
  const foral = new Set(suelo?.foral || []);
  const rows = (states || []).map((s, ref) => {
    const p = mode === "mivau" ? suelo?.mivau?.provinces?.[s.fips] : suelo?.catastro?.provinces?.[s.fips];
    const value = mode === "mivau" ? p?.price4 : p?.land_m2;
    const sub = mode === "mivau"
      ? (p ? t("adv.pros.land.sales", { n: int(p.sales4) }) : t("adv.pros.land.noPrice"))
      : (foral.has(s.fips) ? t("adv.pros.land.foral") : "");
    return { key: s.fips, label: s.name, ref, value: fin(value) ? value : null, unranked: !fin(value), text: perM2(value), sub };
  });
  return rows.sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) || a.label.localeCompare(b.label));
}

export async function mountLand(ctx) {
  const { app, data, el, link } = ctx;
  if (!country().data?.includes("suelo")) return; // the US map has no such file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const suelo = await app.loadData("suelo").catch(() => null);
  if (!suelo?.catastro) { host.remove(); return; }
  const states = app.w.raw.states || [];
  const n = suelo.catastro.nation;
  const [y, q] = suelo.mivau?.latest || [];
  const body = section(host, { title: t("adv.pros.land.title"), note: esc(t("adv.pros.land.note")) });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.pros.land.value"), value: money(n.value), sub: t("adv.pros.land.units", { n: count3(n.units) }) },
    { label: t("adv.pros.land.share"), value: pct(n.land_share, 0), sub: t("adv.pros.land.shareSub") },
    { label: t("adv.pros.land.m2"), value: perM2(n.land_m2), sub: t("adv.pros.land.m2Sub", { year: suelo.year - 1 }) },
  ]));
  const ctl = document.createElement("div");
  ctl.className = "adv-row";
  body.appendChild(ctl);
  let mode = MODES[0];
  segmented(ctl, { label: t("adv.pros.land.measure"), value: mode, options: MODES.map((m) => ({ value: m, label: t(`adv.pros.land.${m}`) })), onChange: (v) => { mode = v; draw(); } });
  for (const [id, key] of [["land_value", "adv.pros.land.landLens"], ["ponencia_age", "adv.pros.land.ageLens"], ["rural_value", "adv.pros.land.ruralLens"]]) {
    const b = lensButton(app, id, t(key));
    if (b) ctl.appendChild(b);
  }
  const caption = document.createElement("p");
  caption.className = "adv-note";
  body.appendChild(caption);
  const bars = document.createElement("div");
  body.appendChild(bars);
  const provinces = data.levels.states;
  function draw() {
    bars.innerHTML = "";
    caption.textContent = mode === "mivau" ? t("adv.pros.land.mivauNote", { q, y }) : t("adv.pros.land.catastroNote");
    const rows = provinceRows(suelo, states, mode).map((r) => ({ ...r, row: provinces.rows[r.ref] }));
    barList(bars, {
      rows, rank: true, compact: true, ariaLabel: t(`adv.pros.land.${mode}`),
      onHover: (r) => link.hover(r?.row ? rowsHighlight(provinces, [r.row]) : null),
      onClick: (r) => r?.row && provinces.focus(r.row),
    });
  }
  draw();
  body.insertAdjacentHTML("beforeend", sourcesHtml(data, ["catastro_municipios", "mivau_precio_suelo"], [
    t("adv.pros.land.c1"), t("adv.pros.land.c2"),
  ]));
  body.querySelector(".adv-sources")?.classList.add("wrap-vintage"); // a long vintage (advisors.css)
}
