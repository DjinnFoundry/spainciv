// Knowledge advisor, patent and utility model applications section (Spain; patentes.json from pipeline/build/spain_patentes.py, DECISIONS A280,
// E582): Spain's applications per 100,000 residents over the last two complete years, each community's on the same
// footing in reading order (no ranking), the communities that carry the Unciv inventive trait marked, the rule in one
// line and its formula in a fold, the lens button and the sources. Nobody is singled out for being below Spain. The
// same file feeds the lens (ext/patentes), through the same cached app.loadData. Nothing shows on a map without the
// file. knowledge.js mounts it after the Science yield.
import { fixed } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, lensButton, sourcesHtml } from "../core/view.js";
import { esc } from "../core/util.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";
import { BAR as COLOR, SPAIN_BAR, communityRates } from "../../patentes/model.js";

const FILE = "patentes";
const LENS = "patentes";
const SOURCES = ["oepm_invenciones", "ine_padron"];

/** The section's bars: Spain first, then the communities in reading order, the trait's marked. */
export function rows(doc) {
  const r = communityRates(doc);
  return {
    years: r.years, science: r.science,
    rows: [{ key: "ES", label: t("adv.know.patents.spain"), value: r.spain, text: fixed(r.spain, 1), color: SPAIN_BAR },
      ...r.rows.map((c) => ({ key: c.code, label: c.name, sub: c.trait ? t("adv.know.patents.trait") : "",
                              value: c.rate, text: fixed(c.rate, 1), color: COLOR }))],
  };
}

export async function mountPatents(ctx) {
  const { app, el } = ctx;
  if (!country().data?.includes(FILE)) return; // only maps with the file
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData(FILE).catch(() => null);
  if (!ctx.el.isConnected) return host.remove(); // the advisor closed while the file loaded
  try {
    if (!doc?.trait?.years?.length || !doc.communities) throw new Error(`${FILE}.json without trait or communities`);
    render(ctx, host, doc);
  } catch (e) {
    console.warn("knowledge advisor: no patents section", e);
    host.remove();
  }
}

function render({ app, data }, host, doc) {
  const r = rows(doc);
  const [first, last] = [r.years[0], r.years.at(-1)];
  const body = section(host, { title: t("adv.know.patents.title"), kicker: t("adv.know.patents.kicker"),
    note: esc(t("adv.know.patents.note", { first, last })) });
  const b = lensButton(app, LENS, t("adv.know.patents.lens"));
  if (b) {
    const row = document.createElement("div");
    row.className = "adv-row";
    row.appendChild(b);
    body.appendChild(row);
  }
  barList(body, { rows: r.rows, compact: true, ariaLabel: t("adv.know.patents.title") });
  body.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.know.patents.traitLine", { science: r.science }))}</p>
    <details><summary>${esc(t("adv.know.patents.rule"))}</summary><p class="adv-note">${esc(doc.notes.trait)}</p></details>`);
  host.insertAdjacentHTML("beforeend", sourcesHtml(data, SOURCES, [esc(t("adv.know.patents.c1")), esc(t("adv.know.patents.c2"))]));
}
