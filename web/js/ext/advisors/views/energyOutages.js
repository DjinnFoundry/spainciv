// Energy advisor, "Power cuts" section (Spain; cortes.json from pipeline/build/spain_cortes.py, DECISIONS E585): the
// province with the most and the one with the fewest minutes without power (the mean of the series' last five years),
// Spain's rural dispersa against its urban zone, which no map shows, and the button to the lens. The lens reads the
// same file through the same cached loadData (A136). Nothing shows on a map without the file. Copy as A128/A129: one
// rounded figure per sentence.
import { esc } from "../core/util.js";
import { section, lensButton, sourcesHtml } from "../core/view.js";
import { t, lang } from "../../../i18n.js";
import { country } from "../../../app/country.js";
import { approx } from "../../../approx.js";
import * as M from "../../cortes/model.js";

const FILE = "cortes";
const SOURCE = "miteco_calidad_zonal";

/** The section's sentences for the mean: the most, the fewest, and Spain's rural dispersa against urban. `names` maps
 *  a province code to its name. */
export function sentences(doc, names, l = lang()) {
  const { top, bottom } = M.ranks(doc, M.ALL, M.MEAN, 1);
  const name = (r) => names.get(r.code) ?? r.code;
  const out = [];
  if (top[0]) out.push(t("adv.energy.outages.most", { name: name(top[0]), n: approx(M.minutes(top[0].h), l) }));
  if (bottom[0]) out.push(t("adv.energy.outages.fewest", { name: name(bottom[0]), n: approx(M.minutes(bottom[0].h), l) }));
  const r = M.ratio(doc, M.MEAN);
  if (r) out.push(t("adv.energy.outages.ratio", { n: approx(r, l) }));
  return out;
}

export async function mountOutages(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  try {
    if (!doc?.data || !doc?.mean) throw new Error(`${FILE}.json without data or mean`);
    render(ctx, host, doc);
  } catch (e) {
    console.warn("energy advisor: no power cuts section", e);
    host.remove();
  }
}

function render(ctx, host, doc) {
  const { app, data } = ctx;
  const names = new Map(app.w.raw.states.map((s) => [s.fips, s.name]));
  const body = section(host, { title: t("adv.energy.outages.title"), note: esc(t("adv.energy.outages.note")),
    kicker: t("cortes.mean", { from: doc.mean.from, to: doc.mean.to }) });
  body.insertAdjacentHTML("beforeend", sentences(doc, names).map((x) => `<p class="adv-note">${esc(x)}</p>`).join(""));
  const b = lensButton(app, FILE, t("adv.energy.outages.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, [SOURCE], [esc(doc.note)]));
}
