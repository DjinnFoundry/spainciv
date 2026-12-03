// Land advisor, "Wheat silos" section (Spain; silos.json from pipeline/build/spain_silos.py, DECISIONS E468): how many
// silos and granaries of the State's network the map has, the units put in service in each decade, the provinces with
// most of them, the capacity FEGA gives for the whole network and a button to the lens. The file is the lens's
// (ext/silos), read through app.loadData, so opening both costs one request. Nothing shows on a map without the file.
import { esc } from "../core/util.js";
import { compact, int } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, tiles, lensButton, sourcesHtml } from "../core/view.js";
import { t, lang } from "../../../i18n.js";
import { approx } from "../../../approx.js";
import { country } from "../../../app/country.js";
import { rowsHighlight } from "../core/data.js";

const FILE = "silos";
const LENS = "silos";
const SOURCES = ["wikidata_silos", "fega_silos"];
const TOP = 10; // provinces in the bars
const COLOR = "#c07f2a"; // the lens's ramp, its middle

/** Units put in service per decade (silos and granaries together), oldest first: bar rows. */
export function decadeRows(doc) {
  const by = new Map();
  for (const m of [doc?.by_year?.silos, doc?.by_year?.graneros]) {
    for (const [y, n] of Object.entries(m || {})) {
      const d = Math.floor(+y / 10) * 10;
      by.set(d, (by.get(d) || 0) + n);
    }
  }
  return [...by].sort((a, b) => a[0] - b[0]).map(([d, n]) => ({
    key: String(d), label: t("adv.land.silos.decade", { d }), value: n, text: int(n),
  }));
}

/** The provinces with most units (the file's by_province, by INE code), most first, at most `n`; each with its index
 *  in `states` (world.json's, by `fips`) as `ref`. */
export function provinceRows(doc, states, n = TOP) {
  const ref = new Map((states || []).map((s, i) => [s.fips, i]));
  return Object.entries(doc?.by_province || {})
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, n)
    .map(([code, v]) => ({ key: code, label: states?.[ref.get(code)]?.name ?? code, ref: ref.get(code), value: v, text: int(v) }));
}

/** The headline (the tiles: the units in words, the tonnes compact so they fit): units on the map, FEGA's capacity for the whole network, what FEGA still owns. */
export function headline(doc) {
  return { units: doc?.units?.qid?.length ?? 0, tonnes: doc?.fega?.tonnes ?? null, owned: doc?.fega?.owned?.tonnes ?? null };
}

export async function mountSilos(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  try {
    if (!Array.isArray(doc?.units?.qid) || !doc?.by_year) throw new Error(`${FILE}.json without units or by_year`);
    render(ctx, host, doc);
  } catch (e) {
    console.warn("land advisor: no silos section", e);
    host.remove();
  }
}

function render({ app, data, link }, host, doc) {
  const L = lang(), h = headline(doc);
  const body = section(host, { title: t("adv.land.silos.title"), kicker: t("adv.land.silos.kicker"),
    note: esc(t("adv.land.silos.note", { n: approx(h.units, L) })) });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.land.silos.units"), value: approx(h.units, L), sub: t("adv.land.silos.unitsSub"), color: COLOR },
    { label: t("adv.land.silos.tonnes"), value: t("adv.land.silos.t", { t: compact(h.tonnes) }), sub: t("adv.land.silos.tonnesSub"), color: COLOR },
    { label: t("adv.land.silos.owned"), value: t("adv.land.silos.t", { t: compact(h.owned) }), sub: t("adv.land.silos.ownedSub"), color: COLOR },
  ]));
  const b = lensButton(app, LENS, t("adv.land.silos.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }

  const dBody = section(host, { title: t("adv.land.silos.decadesTitle"), note: esc(t("adv.land.silos.decadesNote")) });
  barList(dBody, { rows: decadeRows(doc).map((r) => ({ ...r, color: COLOR })), compact: true, ariaLabel: t("adv.land.silos.decadesTitle") });

  const provinces = data.levels.states;
  const pBody = section(host, { title: t("adv.land.silos.provTitle", { n: TOP }), note: esc(t("adv.land.silos.provNote")) });
  barList(pBody, {
    rows: provinceRows(doc, app.w.raw.states || []).map((r) => ({ ...r, row: provinces?.rows?.[r.ref], color: COLOR })),
    rank: true, compact: true, ariaLabel: t("adv.land.silos.provTitle", { n: TOP }),
    onHover: (r) => link.hover(r?.row ? rowsHighlight(provinces, [r.row]) : null),
    onClick: (r) => r?.row && provinces.focus(r.row),
  });

  host.insertAdjacentHTML("beforeend", sourcesHtml(data, SOURCES, [t("adv.land.silos.c1"), t("adv.land.silos.c2", { from: doc.fega.from, to: doc.fega.to })]));
}
