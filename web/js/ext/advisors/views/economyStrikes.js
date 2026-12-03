// Economy advisor, «Huelgas» section (Spain; huelgas.json from pipeline/build/spain_huelgas.py, DECISIONS A154, E423):
// Spain's days not worked due to strikes in the last complete year, the rate per 1,000 employees and the years the file
// covers, Spain's rate by year (the incomplete year hatched, as in the lens), the lens button and the sources. Only
// Spain's figures: no ranking of provinces and no voice lines. The same file feeds the lens (ext/huelgas), through the
// same cached app.loadData, so opening both costs one request. Nothing shows on a map without the file. economy.js
// mounts it once the Hacienda section has its place, so it comes after it.
import { fixed, int } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";
import { BAR as COLOR, hatch, isPartial, shortLabel } from "../../huelgas/model.js";

const FILE = "huelgas";
const LENS = "huelgas";
const SOURCES = ["mites_huelgas", "ss_afiliados_regimenes"];

/** The section's figures: Spain in the default (last complete) year and the span of years. */
export function headline(doc) {
  const k = doc.years.indexOf(doc.default_year);
  const partial = Object.keys(doc.partial || {}).map(Number);
  return { year: doc.default_year, days: doc.spain.days[k], rate: doc.spain.rate[k], first: doc.years[0],
           last: doc.default_year, partial: partial[0] ?? null };
}

/** Bar rows of Spain's rate by year: a partial year says so in its label and has a hatched bar, a provisional one says
 *  so in its label. */
export function yearRows(doc) {
  return doc.years.map((y, k) => ({
    key: String(y), label: shortLabel(doc, y), value: doc.spain.rate[k], text: fixed(doc.spain.rate[k], 1),
    color: isPartial(doc, y) ? hatch(COLOR) : COLOR,
  }));
}

export async function mountStrikes(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  if (!ctx.el.isConnected) return host.remove(); // the advisor closed while the file loaded
  try {
    if (!Array.isArray(doc?.years) || !doc.spain) throw new Error(`${FILE}.json without years or spain`);
    render(ctx, host, doc);
  } catch (e) {
    console.warn("economy advisor: no strikes section", e);
    host.remove();
  }
}

function render({ app, data }, host, doc) {
  const h = headline(doc);
  const body = section(host, { title: t("adv.eco.strikes.title"), kicker: t("adv.eco.strikes.kicker"),
    note: t("adv.eco.strikes.note") });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.eco.strikes.days", { year: shortLabel(doc, h.year) }), value: int(h.days), sub: t("adv.eco.strikes.daysSub"), color: COLOR },
    { label: t("adv.eco.strikes.rate", { year: shortLabel(doc, h.year) }), value: fixed(h.rate, 1), sub: t("adv.eco.strikes.rateSub"), color: COLOR },
    { label: t("adv.eco.strikes.years"), value: `${h.first}–${h.last}`,
      sub: h.partial ? t("adv.eco.strikes.yearsSub", { year: h.partial }) : "", color: COLOR },
  ]));
  const b = lensButton(app, LENS, t("adv.eco.strikes.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }
  const bars = section(host, { title: t("adv.eco.strikes.barsTitle"), note: t("adv.eco.strikes.barsNote") });
  barList(bars, { rows: yearRows(doc), compact: true, ariaLabel: t("adv.eco.strikes.barsTitle") });
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, SOURCES, [t("adv.eco.strikes.c1"), t("adv.eco.strikes.c2")]));
  host.querySelector(".adv-sources")?.classList.add("wrap-vintage"); // the editions' long vintage (advisors.css)
}
