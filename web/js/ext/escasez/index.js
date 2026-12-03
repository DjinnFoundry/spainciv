// Water scarcity: the official monthly scenario of each Unidad Territorial de Escasez since January 2019, on a map whose
// data has escasez.json (Spain; pipeline/build/spain_escasez.py, DECISIONS A152, E417, E418).
//
//   lens "escasez" in the hazards group, after the reservoirs (or the wildfires): each hex takes its unit's scenario in
//     the chosen month (0 Normalidad … 3 Emergencia); its tooltip names the unit, its demarcation, the scenario, the
//     index and the months in that scenario, and for a unit the 2026 plans split, each part; a hex no unit's polygon
//     touches, in the intracommunity basins or the islands, names who publishes them; a hex the polygons cover less
//     than half of says so
//   mode "escasez" (app/lensPanel.js): the month slider with steps of a month and a year, a play month by month
//     (playback.js), the units per scenario against the month before, a strip of the mapped land in Prealerta, Alerta
//     and Emergencia month by month (a click on a column picks that month), the units in Emergencia and Alerta (a click
//     flies to them; a unit smaller than half a hex paints none and its row says so), the colour key on phones, and a
//     fold with the exact figures and the sources
//   URL hash: #lens=escasez&escasez_mes=2022-08; the latest month is left out (`periodo` is trabajo's)
// escasez.json loads the first time the lens opens. A month only swaps the lens's `values` and repaints with
// refreshLens(): A18 and A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int, pct } from "../../format.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import { isMonth, monthText, parsePeriod, stepMonth, stepYear } from "../trabajo/series.js";
import * as M from "./model.js";

const FILE = "escasez";
const MODE = "escasez";
const LENS_ID = "escasez";
const HASH_KEY = "escasez_mes";
const SOURCE = "miteco_escasez";
const PLAY_MS = 700; // a month a step at ×1
const STRIP = { w: 328, h: 56, bottom: 14 };

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const n = app.w.grid.size;
  const anchor = app.lensById.get("embalses") ?? app.lensById.get("wildfires");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "hazards", name: t("escasez.lens"), emoji: "🚱", format: "category",
    scale: "linear", domain: [0, 3], higher_is: "bad", source: SOURCE, touch_details: true, unit: "",
    description: t("escasez.loading"), ramp: ["#f3eeec", "#fbc2c6", "#fb8796", "#ff2e4f"], categories: [],
    values: new Array(n).fill(null), null_label: t("escasez.loading"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;
  const locale = country().locale;

  let doc = null, unitOf = null, outside = null, month = null, wanted = null, token = 0, el = {}, mark = null;
  const latest = () => doc.months.length - 1;
  const fmtMonth = (k) => monthText(doc.months[k], locale);
  const scenarioName = (s) => doc.categories[s].name;
  const months = (r) => t(r.atLeast ? "escasez.monthsAtLeast" : "escasez.months", { n: int(r.months) });

  // --- the lens --------------------------------------------------------------------------------------------------
  function tip(i) {
    if (!doc || month == null) return null;
    const u = unitOf[i];
    if (u < 0) {
      const o = app.w.raw.owner?.[i];
      if (!(o >= 0)) return null; // sea
      if (!outside[i]) return t("escasez.tip.edge"); // the polygons touch it but cover less than half its land
      const x = M.excludedFor(doc, app.w.raw.states[o]?.fips);
      if (!x) return null;
      return x.agency ? t("escasez.tip.agency", { area: x.name, agency: x.agency }) : t("escasez.tip.islands", { area: x.name });
    }
    const f = M.tip(doc, u, month);
    const lines = [t("escasez.tip.unit", { name: f.name, district: f.district })];
    if (f.scenario == null) lines.push(t("escasez.tip.noMonth"));
    else if (!f.parts.length) {
      lines.push(t("escasez.tip.scenario", { scenario: scenarioName(f.scenario), months: months(f) }));
      if (f.index != null) lines.push(t("escasez.tip.index", { v: f.index.toLocaleString(locale, { minimumFractionDigits: 3 }) }));
    } else {
      lines.push(t("escasez.tip.split"));
      for (const p of f.parts) lines.push(t("escasez.tip.part", { name: p.name, scenario: scenarioName(p.scenario), months: months(p) }));
    }
    return lines.join(" · ");
  }
  lens.tip = tip;

  function paint() {
    Object.assign(lens, {
      values: M.values(doc, unitOf, month), period: doc.months[month],
      heading: t("escasez.heading", { name: lens.name, month: fmtMonth(month) }),
    });
    if (ours()) app.refreshLens();
  }

  function choose(k, { keepPlay = false, hash = true } = {}) {
    if (!doc || k == null || k < 0 || k > latest()) return;
    if (!keepPlay) stop();
    if (k === month) return;
    month = k;
    paint();
    render();
    if (hash) app.hash.update();
  }

  // --- the panel -------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("escasez.panel"), t("escasez.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("escasez.panel"),
    open(dock) {
      message(dock, "escasez.loading");
      load(++token);
    },
    close() {
      token++;
      stop();
      unmark();
      el = {};
      wanted = null;
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.months?.length) return message(panel.dock, "escasez.loadError");
    if (!doc) {
      doc = data;
      unitOf = M.unitIndex(doc, n);
      outside = M.outsideMask(doc, n);
      Object.assign(lens, { categories: doc.categories, ramp: doc.categories.map((c) => c.color), note: doc.note,
                            description: doc.description, null_label: doc.null_label });
    }
    month = wanted != null ? parsePeriod(wanted, doc.months) : month ?? latest();
    wanted = null;
    paint();
    build();
    render();
    app.hash.update();
  }

  // A month in a link opens the panel unless the link names another lens; one without it is the latest month.
  app.hash.register(HASH_KEY, {
    get: () => (!panel.dock ? null : doc && month != null ? (month === latest() ? null : doc.months[month]) : wanted),
    set(v) {
      const l = app.hash.value("lens");
      const asked = isMonth(v) ? v : null;
      if (l != null ? l !== LENS_ID : asked == null) return;
      if (!doc) wanted = asked;
      if (app.mode !== MODE) app.setMode(MODE);
      if (doc) choose(asked == null ? latest() : parsePeriod(asked, doc.months), { hash: false });
    },
  });

  // --- play: a month a step, from the next month to the last (from the first at the end) ---------------------------
  let order = [];
  const player = makePlayer({
    ms: PLAY_MS,
    step: (k) => choose(k, { keepPlay: true, hash: false }),
    sync(on) {
      if (!on && doc) app.hash.update();
      syncPlayControl(panel.dock, on, t("escasez.play"));
    },
  });
  function start() {
    if (!doc || player.on) return;
    const from = month >= latest() ? 0 : month + 1;
    order = Array.from({ length: latest() - from + 1 }, (_, i) => from + i);
    player.start({ next: () => order.shift() ?? null, last: () => !order.length });
  }
  const stop = player.stop;

  // --- flying to a unit --------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function fly(u) {
    const cells = M.cellsOf(unitOf, u);
    if (!cells.length) return;
    unmark();
    mark = { cells: new Set(cells) };
    app.setHighlight(mark);
    const b = app.highlightBounds(mark);
    if (b) app.fitBounds(b.x0, b.y0, b.x1, b.y1);
  }

  // --- the dock --------------------------------------------------------------------------------------------------
  // Prealerta, Alerta and Emergencia stacked from the bottom; Normalidad is the empty rest of the column. Each column
  // has a full-height hit area with the month as its <title>, and a click picks it.
  function stripSvg() {
    const w = STRIP.w / doc.months.length, h = STRIP.h - STRIP.bottom;
    const cols = doc.months.map((_, k) => {
      let y = h;
      const bars = M.shares(doc, unitOf, k).map((s, c) => {
        const bh = c === 0 ? 0 : s * h;
        y -= bh;
        return bh > 0 ? `<rect x="${(k * w).toFixed(2)}" y="${y.toFixed(2)}" width="${(w + 0.05).toFixed(2)}" height="${bh.toFixed(2)}" fill="${doc.categories[c].color}"/>` : "";
      }).join("");
      return `<g data-month="${k}"><title>${esc(fmtMonth(k))}</title><rect x="${(k * w).toFixed(2)}" y="0" width="${(w + 0.05).toFixed(2)}" height="${h}" fill="transparent"/>${bars}</g>`;
    }).join("");
    const years = doc.months.map((m, k) => (m.endsWith("-01") ? `<text class="wk-axis" x="${(k * w).toFixed(1)}" y="${STRIP.h - 2}">${m.slice(0, 4)}</text>` : "")).join("");
    return `<svg viewBox="0 0 ${STRIP.w} ${STRIP.h}" role="img" aria-label="${esc(t("escasez.strip"))}">${cols}${years}
      <line class="wk-cursor" data-cursor y1="0" y2="${h}" pointer-events="none"/></svg>`;
  }

  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const btn = (attr, step, key, glyph) =>
      `<button type="button" class="icon-btn" ${attr}="${step}" aria-label="${esc(t(key))}" title="${esc(t(key))}">${glyph}</button>`;
    const excluded = doc.excluded.map((x) => `<li>${esc(x.name)}: ${x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.agency)}</a>`
      : esc(t("escasez.fold.noAgency"))}</li>`).join("");
    dock.innerHTML = `
      <div class="wk-top">${panelHead("", t("escasez.close"))}
      <div class="em-time">
        <input type="range" class="wk-slider" min="0" max="${latest()}" step="1" aria-label="${esc(t("escasez.slider"))}">
        <div class="wk-steps">
          ${btn("data-year", -1, "escasez.prevYear", "«")}${btn("data-step", -1, "escasez.prev", "‹")}
          ${btn("data-step", 1, "escasez.next", "›")}${btn("data-year", 1, "escasez.nextYear", "»")}
          ${playControl({ cls: "wk-btn", title: t("escasez.playTitle") })}
          <button type="button" class="wk-btn" data-latest>${esc(t("escasez.latest"))}</button>
        </div>
      </div></div>
      <p class="muted wk-note">${esc(doc.note)}</p>
      ${panelKey()}
      <p class="wk-big" data-now></p>
      <p class="muted" data-before></p>
      <figure class="wk-chart">${stripSvg()}<figcaption class="muted">${esc(t("escasez.strip"))}</figcaption></figure>
      <h3 class="wk-h3">${esc(t("escasez.listTitle"))}</h3>
      <ol class="wk-list" data-list></ol>
      <details class="wk-note"><summary>${esc(t("escasez.fold"))}</summary>
        <p class="muted" data-exact></p>
        <p class="muted">${esc(doc.description)}</p>
        <h3 class="wk-h3">${esc(t("escasez.fold.excluded"))}</h3>
        <ul class="wk-list">${excluded}</ul>
      </details>
      <p class="muted wk-note">${esc(t("escasez.source", { month: fmtMonth(latest()) }))}</p>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), slider: q(".wk-slider"), now: q("[data-now]"), before: q("[data-before]"),
      list: q("[data-list]"), exact: q("[data-exact]"), cursor: q("[data-cursor]") };
    el.slider.oninput = () => choose(+el.slider.value);
    dock.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => choose(stepMonth(month, +b.dataset.step, doc.months.length))));
    dock.querySelectorAll("[data-year]").forEach((b) => (b.onclick = () => choose(stepYear(month, +b.dataset.year, doc.months.length))));
    q("[data-latest]").onclick = () => choose(latest());
    bindPlayControl(dock, { toggle: () => (player.on ? stop() : start()) });
    el.list.onclick = (e) => {
      const b = e.target.closest("[data-unit]");
      if (b) fly(+b.dataset.unit);
    };
    q(".wk-chart svg").onclick = (e) => {
      const g = e.target.closest?.("[data-month]");
      if (g) choose(+g.dataset.month);
    };
  }

  function render() {
    if (!doc || month == null || !el.slider) return;
    el.title.textContent = t("escasez.title", { month: fmtMonth(month) });
    el.slider.value = String(month);
    el.slider.setAttribute("aria-valuetext", fmtMonth(month));
    syncPlayControl(panel.dock, player.on, t("escasez.play"));
    const now = M.tally(doc, month);
    el.now.textContent = `${t("escasez.now", { n: int(now[M.EMERGENCIA]) })} ${t("escasez.nowAlert", { n: int(now[M.ALERTA]) })}`;
    const before = month > 0 ? M.tally(doc, month - 1) : null;
    el.before.textContent = !before ? t("escasez.first")
      : [t("escasez.before", { month: fmtMonth(month - 1), n: int(before[M.EMERGENCIA]) }),
        doc.plans?.[month] !== doc.plans?.[month - 1] ? t("escasez.planChange") : ""].filter(Boolean).join(" ");
    const rows = M.worst(doc, month);
    // A unit smaller than half a hex paints none: a row that cannot fly, with the reason in its last line.
    el.list.innerHTML = rows.length ? rows.map((r) => {
      const painted = doc.units[r.u].hexes > 0;
      const inner = `<span class="wk-name">${esc(r.name)}</span><span class="wk-val">${esc(scenarioName(r.scenario))}</span>
      <span class="wk-amt muted">${esc([doc.districts[doc.units[r.u].district], months(r), ...(painted ? [] : [t("escasez.noHex")])].join(" · "))}</span>`;
      return painted ? `<li><button type="button" class="wk-row" data-unit="${r.u}" title="${esc(t("escasez.flyTo"))}">${inner}</button></li>`
        : `<li><div class="wk-row wk-fixed wk-off">${inner}</div></li>`;
    }).join("") : `<li class="muted">${esc(t("escasez.listNone"))}</li>`;
    const share = M.shares(doc, unitOf, month);
    el.exact.textContent = [t("escasez.fold.exact", {
      month: fmtMonth(month), n: int(now[0]), p: int(now[1]), a: int(now[2]), e: int(now[3]),
      sa: pct(share[2], 1), se: pct(share[3], 1),
    }), before ? t("escasez.fold.before", { month: fmtMonth(month - 1), a: int(before[M.ALERTA]), e: int(before[M.EMERGENCIA]) }) : ""]
      .filter(Boolean).join(" ");
    const x = ((month + 0.5) * STRIP.w) / doc.months.length;
    el.cursor.setAttribute("x1", x.toFixed(1));
    el.cursor.setAttribute("x2", x.toFixed(1));
    if (ours()) panel.updateKey(lens, lens.heading);
  }
}
