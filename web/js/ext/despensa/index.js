// «Despensa»: what households take home to eat and drink, per person, by autonomous community, on a map whose data
// has despensa.json (Spain; DECISIONS E441-E444, A164).
//
//   lens "despensa" (group food) from lenses.json, on the file's default food; its tooltip adds the community's
//     figure, its series and Spain's
//   mode "despensa" (app/lensPanel.js: opens and closes with the lens): the left dock with a chip per food, Spain's
//     figure, one sentence with one rounded figure (A129), the communities ranked (hover lights their provinces, a
//     click flies there), the exact series in a fold, the source line with MAPA's update date, and on phones the
//     lens's colour key
//   URL hash: #lens=despensa&alimento=sidra; no key or an unknown one = the default food
// despensa.json loads when the lens first opens. A food switch replaces the lens's values, unit, heading, domain and
// Spain's figure and repaints with refreshLens() only, so A18 and A26 stay intact; closing the panel puts the default
// food back, which is what the lens picker, the daily game and the expeditions read (an expedition card of this lens
// does the same, through the "expedicion" event). The rules live in model.js, shared with the prosperity advisor.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { FLY_SCALE, flyToMark, phoneCover } from "../../app/flyToCells.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, longDate } from "../../format.js";
import { approx, num } from "../../approx.js";
import { css, parseHex, rampColor } from "../../color.js";
import * as M from "./model.js";
import { amount, tipText } from "./text.js";

const MODE = "despensa";
const FILE = "despensa";
const HASH_KEY = "alimento";
const LENS_ID = "despensa";
const EXACT = 2; // decimals of the fold: the interim keeps MAPA's figures to two (mapa_panel_hogares.interim)

export function install(app) {
  const lens = app.lensById.get(LENS_ID);
  if (!country().data?.includes(FILE) || !lens) return;
  // The default food as lenses.json has it: what closing the panel puts back.
  const base = { values: lens.values, unit: lens.unit, heading: lens.heading, domain: lens.domain,
    national: lens.national, decimals: lens.decimals };
  const owner = app.w.raw.owner, states = app.w.raw.states;
  let doc = null, cur = null, wanted = null, token = 0, el = {};
  let pinned = null; // the community a click flew to: its ring stays until another click or the panel closes

  const food = () => M.foodOf(doc, cur);
  const communityOf = (i) => (owner[i] >= 0 ? doc.community_of[states[owner[i]].fips] : null);
  lens.tip = (i) => (doc && cur ? tipText(doc, food(), communityOf(i)) : null);

  function paint() {
    const f = food();
    Object.assign(lens, cur === doc.default ? base
      : M.foodLens(base, doc, f, { owner, states, heading: f.heading }));
    if (app.state.lens === lens) app.refreshLens();
  }

  function setFood(id, { hash = true } = {}) {
    if (!doc || !M.foodOf(doc, id)) return;
    cur = id;
    paint();
    render();
    if (hash) app.hash.update();
  }

  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("despensa.title"), t("despensa.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("despensa.title"),
    open(dock) {
      message(dock, "despensa.loading");
      load(++token);
    },
    close() {
      token++;
      el = {};
      wanted = null;
      clearMark();
      if (doc && cur !== doc.default) {
        cur = doc.default;
        paint();
      }
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.foods?.length) return message(panel.dock, "despensa.loadError");
    doc = data;
    cur ??= doc.default;
    const w = wanted;
    wanted = null;
    build();
    setFood(w != null ? M.parseFood(w, doc) : cur, { hash: true });
  }

  // A link with a food opens the panel unless it names another lens; without the key, our lens means the default.
  app.hash.register(HASH_KEY, {
    get: () => {
      if (!panel.dock) return null;
      if (!doc) return wanted;
      return cur === doc.default ? null : cur;
    },
    set(v) {
      if (v == null) {
        wanted = null;
        if (doc && panel.dock && app.hash.value("lens") === LENS_ID) setFood(doc.default, { hash: false });
        return;
      }
      const l = app.hash.value("lens");
      if (l != null && l !== LENS_ID) return;
      if (!doc) {
        wanted = v;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      if (app.mode !== MODE) app.setMode(MODE);
      setFood(M.parseFood(v, doc), { hash: false });
    },
  });

  // An expedition card of this lens speaks of the default food: show that one before the card reads the lens.
  app.on("expedicion", (entry) => {
    if (entry?.card?.lens === LENS_ID && doc && cur !== doc.default) setFood(doc.default);
  });

  // --- the panel ---------------------------------------------------------------------------------------------------
  function clearMark() {
    const ours = app.state.highlight && app.state.highlight === pinned;
    pinned = null;
    if (ours || app.state.highlight?.despensa) app.setHighlight(null);
  }
  const markOf = (code) => ({ states: new Set(M.statesOf(doc, code, states)), label: doc.names[code], despensa: true });

  function build() {
    const dock = panel.dock;
    if (!dock) return;
    const chips = doc.foods.map((f) => `<button type="button" class="chip dp-chip" data-food="${esc(f.id)}" aria-pressed="false">
      <span aria-hidden="true">${esc(f.emoji)}</span> ${esc(f.label)}</button>`).join("");
    dock.innerHTML = `
      ${panelHead(t("despensa.title"), t("despensa.close"))}
      <p class="wk-sub muted">${esc(t("despensa.sub", { year: doc.year }))}</p>
      <div class="chips dp-chips" role="group" aria-label="${esc(t("despensa.pick"))}">${chips}</div>
      ${panelKey()}
      <p class="wk-big"><span class="wk-where muted">${esc(t("despensa.spain"))}</span> <b data-spain></b></p>
      <p class="dp-say" data-say></p>
      <h3 class="wk-h3">${esc(t("despensa.ranked", { year: doc.year }))}</h3>
      <ol class="wk-list" data-rank></ol>
      <details class="dp-fold"><summary>${esc(t("despensa.exact"))}</summary><table class="cl-table" data-table></table></details>
      <p class="wk-note muted" data-source></p>`;
    const q = (s) => dock.querySelector(s);
    el = { chips: q(".dp-chips"), spain: q("[data-spain]"), say: q("[data-say]"), rank: q("[data-rank]"),
      table: q("[data-table]"), source: q("[data-source]") };
    el.chips.onclick = (e) => {
      const b = e.target.closest("[data-food]");
      if (b) setFood(b.dataset.food);
    };
    el.rank.onclick = (e) => {
      const b = e.target.closest("[data-code]");
      if (!b) return;
      pinned = flyToMark(app, markOf(b.dataset.code), FLY_SCALE, app.isMobile?.() ? phoneCover(app) : {});
    };
    el.rank.onmouseover = (e) => {
      const b = e.target.closest("[data-code]");
      if (b) app.setHighlight(markOf(b.dataset.code));
    };
    el.rank.onmouseleave = () => app.setHighlight(pinned);
  }

  function render() {
    if (!doc || !el.rank) return;
    const f = food(), rows = M.ranked(doc, f), top = rows[0], lg = lang();
    for (const b of el.chips.querySelectorAll("[data-food]")) b.setAttribute("aria-pressed", String(b.dataset.food === cur));
    for (const b of el.chips.querySelectorAll("[data-food]")) b.classList.toggle("on", b.dataset.food === cur);
    el.spain.textContent = amount(f, f.spain[f.spain.length - 1]);
    el.say.textContent = t(`despensa.say.${f.unit}`, { place: t(`expedicion.community.${top.code}`), food: f.name,
      fig: M.sayFigure(top.value, lg, approx, num), year: doc.year });
    const stops = lens.ramp.map(parseHex), [lo, hi] = f.domain;
    el.rank.innerHTML = rows.map((r) => {
      const share = (r.value - lo) / (hi - lo);
      return `<li><button type="button" class="wk-row" data-code="${esc(r.code)}" title="${esc(t("despensa.flyTo"))}">
        <span class="wk-name">${esc(doc.names[r.code])}</span><span class="wk-val">${esc(amount(f, r.value))}</span>
        <span class="wk-bar"><i style="width:${Math.max(2, 100 * r.value / top.value).toFixed(1)}%;background:${css(rampColor(stops, share))}"></i></span></button></li>`;
    }).join("");
    const cells = (series) => series.map((v) => `<td>${esc(fixed(v, EXACT))}</td>`).join("");
    el.table.innerHTML = `<caption>${esc(t("despensa.tableCaption", { unit: f.unit_text }))}</caption>
      <thead><tr><th scope="col"></th>${doc.years.map((y) => `<th scope="col">${y}</th>`).join("")}</tr></thead>
      <tbody><tr><th scope="row">${esc(t("despensa.spain"))}</th>${cells(f.spain)}</tr>
      ${rows.map((r) => `<tr><th scope="row">${esc(doc.names[r.code])}</th>${cells(f.values[r.code])}</tr>`).join("")}</tbody>`;
    const [y, m, d] = (doc.updated[doc.year] || "").split("-").map(Number);
    el.source.textContent = t("despensa.source", { first: doc.years[0], last: doc.year, updated: y ? longDate(y, m, d) : "–" });
    if (app.state.lens === lens) panel.updateKey(lens, t("despensa.key", { food: f.label }));
  }
}
