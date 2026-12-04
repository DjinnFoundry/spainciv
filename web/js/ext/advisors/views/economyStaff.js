// Economy advisor, «Empleados públicos» section (Spain; empleo_publico.json from pipeline/build/spain_empleo_publico.py,
// DECISIONS A264, E567): Spain's people working for the public administrations, the rate per 1,000 residents, the staff
// abroad, each administration's share as bars, the lens button and the sources. Only Spain's figures: no ranking of
// provinces and no voice lines, as the strikes section. The same file feeds the lens (ext/empleoPublico) through the
// same cached app.loadData, so opening both costs one request. Nothing shows on a map without the file. economy.js
// mounts it right after the strikes section, which takes its place first.
import { fixed, int } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";
import { GROUP_COLORS, GROUPS, editionMonth, hatch } from "../../empleoPublico/model.js";

const FILE = "empleo_publico";
const LENS = "empleo_publico";
const SOURCES = ["epsap", "ine_ecp_provincias"];
const COLOR = GROUP_COLORS.estado;

/** The section's figures: Spain's people, rate and staff abroad. */
export const headline = (doc) => ({ total: doc.spain.total, rate: doc.spain.rate, abroad: doc.abroad });

/** Bar rows of each administration's share of Spain's staff, in per cent with one decimal; the universities hatched,
 *  as in the lens. */
export function groupRows(doc) {
  return GROUPS.map((g) => {
    const share = 100 * doc.spain.groups[g] / doc.spain.total;
    return { key: g, label: t(`empleo.group.${g}`), value: share, text: t("empleo.adv.pct", { n: fixed(share, 1) }),
             color: g === "universidades" ? hatch(GROUP_COLORS[g]) : GROUP_COLORS[g] };
  });
}

export async function mountStaff(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  if (!ctx.el.isConnected) return host.remove(); // the advisor closed while the file loaded
  try {
    if (!doc?.spain || !doc.provinces) throw new Error(`${FILE}.json without spain or provinces`);
    render(ctx, host, doc);
  } catch (e) {
    console.warn("economy advisor: no public employees section", e);
    host.remove();
  }
}

function render({ app, data }, host, doc) {
  const h = headline(doc);
  const locale = country().locale;
  const day = new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(`${doc.population.date}T00:00:00Z`));
  const body = section(host, { title: t("empleo.adv.title"), kicker: t("empleo.adv.kicker", { month: editionMonth(doc, locale) }),
    note: t("empleo.adv.note") });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("empleo.adv.total"), value: int(h.total), sub: t("empleo.adv.totalSub"), color: COLOR },
    { label: t("empleo.adv.rate"), value: fixed(h.rate, 1), sub: t("empleo.adv.rateSub", { date: day }), color: COLOR },
    { label: t("empleo.adv.abroad"), value: int(h.abroad), sub: t("empleo.adv.abroadSub"), color: COLOR },
  ]));
  const b = lensButton(app, LENS, t("empleo.adv.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }
  const bars = section(host, { title: t("empleo.adv.barsTitle"), note: t("empleo.adv.barsNote") });
  barList(bars, { rows: groupRows(doc), compact: true, max: 100, ariaLabel: t("empleo.adv.barsTitle") });
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, SOURCES, [t("empleo.adv.c1"), t("empleo.adv.c2")]));
}
