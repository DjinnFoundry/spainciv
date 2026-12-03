// Prosperity advisor, "Household pantry" section (Spain; despensa.json from pipeline/build/spain_despensa.py, DECISIONS
// E444, A165): Spain's fish, fresh fruit and olive oil per person, a food picker and the communities ranked for that
// food. Picking a food colours the map with it through ctx.setLens (the viewer's lens comes back when the advisor
// closes), with a lens object of its own built by the pantry's model (ext/despensa/model.js), outside the picker, so
// the lens's panel does not open over the advisor; opening the advisor leaves the map as it was. Nothing shows on a
// map without despensa.json or the lens.
import { esc } from "../core/util.js";
import { barList } from "../core/charts.js";
import { section, tiles, selectBox, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";
import * as M from "../../despensa/model.js";
import { amount, tipText } from "../../despensa/text.js";

const TILES = ["pescado", "fruta", "aceite"];
const ADVISOR_LENS = "despensa_hogares"; // the id of the advisor's lens objects: not one of lenses.json

export async function mountPantry(ctx) {
  const { app, data, el, link } = ctx;
  const lens = app.lensById.get("despensa");
  if (!country().data?.includes("despensa") || !lens) return;
  const host = document.createElement("div"); // keeps the section's place while the file loads
  el.appendChild(host);
  const doc = await app.loadData("despensa").catch(() => null);
  if (!doc?.foods?.length) { host.remove(); return; }
  const owner = app.w.raw.owner, states = app.w.raw.states;
  const provinces = data.levels.states;
  const latest = (f) => f.spain[f.spain.length - 1];

  const body = section(host, { title: t("adv.pros.pantry.title"), note: esc(t("adv.pros.pantry.note", { year: doc.year })) });
  body.insertAdjacentHTML("beforeend", tiles(TILES.map((id) => M.foodOf(doc, id)).filter(Boolean).map((f) => ({
    label: `${f.emoji} ${f.label}`, value: amount(f, latest(f)), sub: t("adv.pros.pantry.tileSub", { year: doc.year }) }))));

  // One lens object per food, made once, so the lens dock's histogram cache stays valid.
  const lenses = new Map();
  const lensOf = (f) => {
    if (!lenses.has(f.id)) {
      const l = M.foodLens({ ...lens, id: ADVISOR_LENS }, doc, f, { owner, states, heading: f.heading });
      l.tip = (i) => (owner[i] >= 0 ? tipText(doc, f, doc.community_of[states[owner[i]].fips]) : null);
      lenses.set(f.id, l);
    }
    return lenses.get(f.id);
  };

  let cur = doc.default;
  const ctl = document.createElement("div");
  ctl.className = "adv-row";
  body.appendChild(ctl);
  selectBox(ctl, { label: t("adv.pros.pantry.food"), value: cur, onChange: (v) => { cur = v; draw(true); },
    options: doc.foods.map((f) => ({ value: f.id, label: `${f.emoji} ${f.label}` })) });
  const bars = document.createElement("div");
  body.appendChild(bars);
  const rowsOf = (code) => M.statesOf(doc, code, states).map((k) => provinces.rows[k]).filter(Boolean);
  const mark = (code) => rowsHighlight(provinces, rowsOf(code), { label: doc.names[code] });

  function draw(paint = false) {
    const f = M.foodOf(doc, cur);
    if (paint) ctx.setLens(lensOf(f));
    bars.innerHTML = "";
    barList(bars, {
      rank: true, compact: true, ariaLabel: t("adv.pros.pantry.aria", { food: f.name }),
      rows: M.ranked(doc, f).map((r) => ({ key: r.code, label: doc.names[r.code], value: r.value, text: amount(f, r.value) })),
      onHover: (r) => link.hover(r ? mark(r.key) : null),
      onClick: (r) => { ctx.setLens(lensOf(f)); link.base(mark(r.key)); link.frame(); },
    });
  }
  draw();
  body.insertAdjacentHTML("beforeend", sourcesHtml(data, [doc.source], [
    t("adv.pros.pantry.c1"), t("adv.pros.pantry.c2", { first: doc.years[0], last: doc.year }),
  ]));
}
