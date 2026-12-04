// «Cómo creció tu pueblo»: the ground under today's buildings year by year, on a map whose data has edificado.json
// (Spain; DECISIONS A376-A377, E686-E688, E710-E712).
//
//   lens "built_by" (hectares of ground covered by the buildings standing today that were built by the end of the
//     year; log scale on a domain fixed over every year, so years compare; land with nothing that old in a light
//     grey, apart from the map's darker no-data grey) and lens "built_half" (the first year by whose end half of
//     today's dated footprint stood; null with fewer than MIN_DATED dated buildings), in the daily-life group after
//     «Viviendas construidas antes de…» (or home ownership without it); built_by carries the year in its name
//   mode "edificado" (app/lensPanel.js): the left dock with the year, Spain's hectares built each year (residential
//     under the rest), a slider, steps by year or decade, play (../playback.js), the view switch, one line in game
//     voice, a fold with the exact figures, the hexes that added the most in the year or decade (a click flies to
//     them; each named after the municipality under most of its footprint, edificado.json's `town`) and the notes;
//     the half view hides everything tied to the year; on phones the panel carries the lens's colour key (panelKey)
//   URL hash: #lens=built_by&edificado=1965; no edificado = the last year; one outside the data's span is brought
//     into it (an earlier year is «1900 o antes») and the URL rewritten once the file is in
// edificado.json loads the first time the panel opens; every year rule lives in model.js. A year change is
// Object.assign on the lens and refreshLens(), never app.invalidate(): no static layer, no building drawn, so A18 and
// A26 stand; while the slider drags, the map repaints at most every PAINT_GAP_MS (../week.js's weekPainter).
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { creditsBelowTopBar, flyToCells } from "../../app/flyToCells.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int, pct } from "../../format.js";
import { parseHex } from "../../color.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import { weekPainter } from "../week.js";
import * as M from "./model.js";

const FILE = "edificado";
const BY = "built_by";
const HALF = "built_half";
const MODE = "edificado";
const HASH_KEY = "edificado";
const AFTER = ["viviendas_antes", "homeownership"];
const ALSO_SOURCES = ["navarra_edificios", "bizkaia_edificios", "araba_edificios", "gipuzkoa_edificios"]; // credited beside the Catastro
const TICK_MS = { 1: 350, 10: 900 }; // play: a year a tick at ×1 (the whole run in about 45 s)
const TOP = 8; // hexes listed under «Dónde más se edificó»
const FLY_SCALE = 2.4;
// «Edificado en»: pale for little, dark for a lot; land with nothing that old in a light grey
const BY_RAMP = ["#f4ecd6", "#e8cf98", "#d9a865", "#c27843", "#9b4a32", "#5e2a26"];
const NOTHING = "#bdb9ae";
// «La mitad»: early dark, late light
const HALF_RAMP = ["#23324a", "#3b5577", "#5d7f97", "#8fa9a8", "#c3cfb6", "#eef0d4"];
const BAR = { res: "#c27843", other: "#7d8a96" };

export function install(app) {
  const after = AFTER.map((id) => app.lensById.get(id)).find(Boolean);
  if (!country().data?.includes(FILE) || !after) return;
  const owner = app.w.raw.owner, n = owner.length;
  const empty = () => new Array(n).fill(null);
  const nothing = parseHex(NOTHING);
  const common = { group: after.group, emoji: "🧱", source: "catastro_inspire", also_sources: ALSO_SOURCES, higher_is: "neutral",
    values: empty(), null_label: t("edificado.loading") };
  const byLens = { ...common, id: BY, name: t("edificado.by.name"), format: "float", scale: "log", domain: null,
    ramp: BY_RAMP, unit: t("edificado.by.unit"), description: t("edificado.by.desc"),
    colorAt: (c) => (byLens.values[c] === 0 ? nothing : undefined) };
  const halfLens = { ...common, id: HALF, name: t("edificado.half.name"), format: "year", scale: "linear", domain: null,
    bounded: true, ramp: HALF_RAMP, unit: t("edificado.half.unit"), description: t("edificado.half.desc", { n: M.MIN_DATED }) };
  app.addLens(byLens, { after: after.id });
  app.addLens(halfLens, { after: BY });
  const ours = (l) => l === byLens || l === halfLens;

  let P = null, year = null, painted = null, committed = null, step = 1, el = {}, mark = null, token = 0;

  /** A hex's name: the municipality under most of its footprint (`town`), else the one at its centre, else its
   * province. */
  const hexName = (cell) => {
    const c = P?.doc.town?.[cell] ?? app.w.raw.county?.[cell];
    return c != null && c >= 0 ? app.w.raw.counties[c].name : app.w.raw.states[owner[cell]].name;
  };

  // --- the lenses ------------------------------------------------------------------------------------------------
  function paint(refresh = true) {
    painter.cancel();
    painted = year;
    const label = M.yearLabel(P, year);
    Object.assign(byLens, {
      values: M.valuesAt(P, year, owner), name: t("edificado.by.nameYear", { year: label }),
      format_value: (v) => (v === 0 ? t("edificado.none", { year }) : M.haText(v)),
      tip: (c) => M.hexTip(P, c, year, hexName(c)),
    });
    if (refresh && ours(app.state.lens)) app.refreshLens();
    updateView(); // the phone's key names the painted year: a slider let go on the year it shows repaints only here
  }
  // While the slider drags, at most every PAINT_GAP_MS (A31) and once a frame.
  const painter = weekPainter(() => paint());
  function schedulePaint(final) {
    if (painted === year) return painter.cancel();
    painter.schedule(final);
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const fromHash = () => { const l = app.lensById.get(app.hash.value("lens")); return ours(l) ? l : null; };
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("edificado.by.name"), t("edificado.close"))}<p class="muted">${esc(t(key))}</p>`;
  };

  const panel = lensPanel(app, [byLens, halfLens], {
    mode: MODE, label: t("edificado.title"),
    open(dock) {
      message(dock, "edificado.loading");
      load(++token);
    },
    close() {
      token++;
      stop();
      painter.cancel();
      if (mark && app.state.highlight === mark) app.setHighlight(null);
      mark = null;
      el = {};
      committed = null; // opened again from the picker, the panel starts at the last year
      if (P && year !== P.to) {
        year = P.to;
        paint(false);
      }
    },
  });
  app.on("lens", (l) => { if (ours(l)) updateView(); });

  async function load(my) {
    const doc = P?.doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!doc?.cells) return message(panel.dock, "edificado.loadError");
    if (!P) {
      P = M.pack(doc);
      const nullLabel = t("edificado.half.null", { n: M.MIN_DATED });
      Object.assign(byLens, { domain: M.domain(P), no_data: doc.no_data, null_label: t("core.lens.noData") });
      Object.assign(halfLens, { values: M.halfYear(P, owner), domain: [P.from, P.to], no_data: doc.no_data,
        null_label: nullLabel, format_value: (v) => M.yearLabel(P, Math.round(v)), // a legend tick can fall mid-year
        tip: (c) => M.halfTip(P, c) });
      if (app.state.lens === halfLens) app.refreshLens();
    }
    const asked = committed; // a link read before the file was in names any four-digit year
    committed = M.clampYear(committed, P);
    if (committed !== asked) app.hash.update();
    year = committed ?? P.to;
    build();
    painter.now();
    render();
  }

  /** Show year y; `commit` (a manual change) also puts it in the URL; `final` paints the map now. */
  function setYear(y, { commit = false, final = true } = {}) {
    if (P) y = Math.min(P.to, Math.max(P.from, y));
    if (commit) {
      committed = y;
      app.hash.update();
    }
    if (!P || y === year) return P && schedulePaint(final);
    year = y;
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
    schedulePaint(final);
    render();
  }

  // Registered after the panel, so a link's lens is on before the year (A60). No edificado means the last year, one
  // outside the data the nearest year in it; with neither edificado nor one of the lenses the lens key decides.
  app.hash.register(HASH_KEY, {
    get: () => (app.mode === MODE && committed != null ? String(committed) : null),
    set(v) {
      const y = P ? M.clampYear(v, P) : M.yearOf(v);
      if (y == null && !fromHash()) return;
      stop();
      committed = y;
      if (P && y != null && String(y) !== v) app.hash.update();
      if (P) setYear(committed ?? P.to);
      if (app.mode !== MODE) app.setMode(MODE);
    },
  });

  // --- play (../playback.js, as ext/railHistory) -------------------------------------------------------------------
  const player = makePlayer({
    ms: () => TICK_MS[step], stopOnInput: false,
    step: (y) => setYear(y),
    settle: () => setYear(year, { commit: true }),
    sync: () => render(),
  });
  function play() {
    if (player.on || !P) return;
    if (year >= P.to) setYear(P.from);
    let first = true;
    player.start({
      next: () => (first ? ((first = false), year) : M.next(year, step, P.from, P.to)),
      last: (y) => y >= P.to,
    });
  }
  const stop = player.stop;
  function pause() {
    if (stop()) setYear(year, { commit: true });
  }

  function show(cell) {
    mark = flyToCells(app, [cell], FLY_SCALE, { padTop: 24 + creditsBelowTopBar(app) });
    panel.dock?.querySelectorAll(".dk-item[aria-current]").forEach((b) => b.removeAttribute("aria-current"));
    panel.dock?.querySelector(`.dk-item[data-cell="${cell}"]`)?.setAttribute("aria-current", "true");
  }

  // --- the dock: built once per opening, then updated in place --------------------------------------------------
  /** Spain's hectares built each year, residential under the rest; the first year (everything older) is drawn to the
   * top and clipped, so the scale follows the years after it. */
  function strip() {
    const nat = P.doc.national, H = 40, nY = P.n;
    const tot = nat.res.map((r, i) => r + nat.other[i]), top = Math.max(...tot.slice(1)) || 1;
    const y = (v) => Math.max(0, H - (v / top) * H).toFixed(2);
    const bars = tot.map((v, i) => `<rect x="${i + 0.1}" width="0.8" y="${y(nat.res[i])}" height="${(H - y(nat.res[i])).toFixed(2)}" fill="${BAR.res}"/>`
      + `<rect x="${i + 0.1}" width="0.8" y="${y(v)}" height="${Math.max(0, y(nat.res[i]) - y(v)).toFixed(2)}" fill="${BAR.other}"/>`);
    return { svg: bars.join(""), nY };
  }

  function build() {
    const dock = panel.dock, d = P.doc, left = d.left_out, lg = lang();
    const { svg, nY } = strip();
    const btn = (cls, text) => `<button type="button" class="tl-btn ${cls}">${text}</button>`;
    const note = (key, vars) => `<p class="tl-note muted">${esc(t(key, vars))}</p>`;
    const tenths = (x) => fixed(10 * x, 10 * x < 10 ? 1 : 0);
    const [ours, censo] = d.census.spain;
    const km2 = Math.round(1.5 * Math.sqrt(3) * app.w.grid.R ** 2);
    dock.innerHTML = `
      ${panelHead("", t("edificado.close"))}
      <div class="ed-year-tools">
        <p class="tl-year"><b class="tl-y"></b></p>
        <div class="tl-strip">
          <svg viewBox="0 0 ${nY} 40" preserveAspectRatio="none" role="img"
            aria-label="${esc(t("edificado.strip", { from: P.from, to: P.to }))}">${svg}<line class="tl-now" y1="0" y2="40"/></svg>
        </div>
        <p class="tl-note muted">${esc(t("edificado.stripKey"))}</p>
        <input type="range" class="tl-slider" min="${P.from}" max="${P.to}" step="1" aria-label="${esc(t("edificado.year"))}">
        <div class="tl-controls">
          ${btn("tl-prev", "‹")}
          ${btn("tl-next", "›")}
          ${playControl({ cls: "tl-btn" })}
          <span class="tl-seg" role="group" aria-label="${esc(t("edificado.step"))}">
            <button type="button" class="tl-btn" data-step="1">${esc(t("edificado.step.year"))}</button><button type="button" class="tl-btn" data-step="10">${esc(t("edificado.step.decade"))}</button></span>
        </div>
      </div>
      <div class="tl-seg tl-view" role="group" aria-label="${esc(t("edificado.view"))}">
        <button type="button" class="tl-btn ed-view-by" data-lens="${BY}"></button><button type="button" class="tl-btn" data-lens="${HALF}">${esc(t("edificado.view.half"))}</button></div>
      ${panelKey()}
      <p class="tl-note muted ed-half-note" hidden>${esc(t("edificado.half.note"))}</p>
      <div class="ed-year-figures">
        <p class="tl-sum"></p>
        <details class="tl-note ed-exact"><summary>${esc(t("edificado.exact"))}</summary><p class="ed-exact-body"></p></details>
        <h3 class="tl-h3 ed-top-h"></h3>
        <ol class="dk-list ed-top"></ol>
      </div>
      ${note("edificado.note.grain", { km2 })}
      ${note("edificado.note.survivors")}
      ${note("edificado.note.oldest")}
      ${note("edificado.note.round", { x: tenths(d.heaping.round), even: tenths(d.heaping.even) })}
      ${note("edificado.note.reform")}
      ${note("edificado.note.lag")}
      ${note("edificado.note.ground")}
      ${note("edificado.note.gipuzkoa")}
      ${note("edificado.note.coverage", { pct: Math.round(100 * d.coverage) })}
      ${note("edificado.note.half", { n: M.MIN_DATED })}
      ${note("edificado.note.census", { ours: pct(ours, 0), censo: pct(censo, 0) })}
      ${note("edificado.note.notBuilding", { n: int(left.not_a_building) })}
      ${note("edificado.leftOut", { noYear: int(left.no_year), bad: int(left.bad_year), ruin: int(left.ruin),
        noGeom: int(left.no_geometry), after: int(left.after_end), to: P.to,
        off: int(left.off_map) })}
      ${note("edificado.vintage", { vintage: d.vintage, to: P.to })}
      ${note("edificado.source")}`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), y: q(".tl-y"), now: q(".tl-now"), svg: q(".tl-strip svg"), slider: q(".tl-slider"),
      prev: q(".tl-prev"), next: q(".tl-next"), viewBy: q(".ed-view-by"), sum: q(".tl-sum"), exact: q(".ed-exact-body"),
      topH: q(".ed-top-h"), top: q(".ed-top"), halfNote: q(".ed-half-note"), yearTools: q(".ed-year-tools"),
      yearFigures: q(".ed-year-figures"), lang: lg };
    el.slider.oninput = () => { stop(); setYear(+el.slider.value, { final: false }); };
    el.slider.onchange = () => setYear(+el.slider.value, { commit: true });
    el.svg.onclick = (e) => {
      const r = el.svg.getBoundingClientRect();
      const i = Math.floor(((e.clientX - r.left) / r.width) * nY);
      stop();
      setYear(P.from + Math.max(0, Math.min(nY - 1, i)), { commit: true });
    };
    el.prev.onclick = () => { stop(); setYear(M.prev(year, step, P.from, P.to), { commit: true }); };
    el.next.onclick = () => { stop(); setYear(M.next(year, step, P.from, P.to), { commit: true }); };
    bindPlayControl(dock, { toggle: () => (player.on ? pause() : play()) });
    dock.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => { step = +b.dataset.step; render(); }));
    dock.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
    el.top.onclick = (e) => {
      const b = e.target.closest("button[data-cell]");
      if (b) show(+b.dataset.cell);
    };
  }

  /** What follows the lens: the pressed view, the title, the year's tools and figures (hidden in the half view, which
   * does not follow the year, and says so) and the phone's colour key. */
  function updateView() {
    const l = app.state.lens;
    panel.dock?.querySelectorAll("[data-lens]").forEach((b) => b.setAttribute("aria-pressed", String(l?.id === b.dataset.lens)));
    if (!el.slider || !ours(l)) return;
    const half = l === halfLens;
    el.title.textContent = half ? t("edificado.half.name") : t("edificado.by.nameYear", { year: M.yearLabel(P, year) });
    el.halfNote.hidden = !half;
    el.yearTools.hidden = el.yearFigures.hidden = half;
    panel.updateKey(l, half ? t("edificado.half.name") : t("edificado.key.by", { year: painted ?? year }));
  }

  function topTitle() {
    const [a, b] = M.period(P, year, step);
    if (a <= P.from) return t("edificado.top.upTo", { year: b });
    return a === b ? t("edificado.top.year", { year: a }) : t("edificado.top.decade", { a, b });
  }

  function render() {
    const dock = panel.dock;
    if (!dock || !P || !el.slider) return;
    const i = year - P.from, label = M.yearLabel(P, year);
    el.y.textContent = label;
    el.slider.value = String(year);
    const nat = M.nationalAt(P, year);
    el.slider.setAttribute("aria-valuetext", t("edificado.valuetext", { year: label, ha: M.haText(nat.ha) }));
    el.now.setAttribute("x1", i + 0.5);
    el.now.setAttribute("x2", i + 0.5);
    const unit = step === 1 ? "year" : "decade";
    for (const [b, dir] of [[el.prev, "prev"], [el.next, "next"]]) {
      const text = t(`edificado.${dir}.${unit}`);
      b.setAttribute("aria-label", text);
      b.title = text;
    }
    el.prev.disabled = year <= P.from;
    el.next.disabled = year >= P.to;
    syncPlayControl(dock, player.on, t("edificado.play"));
    dock.querySelectorAll("[data-step]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.step === step)));
    el.viewBy.textContent = t("edificado.view.by", { year: label });
    updateView();
    el.sum.setAttribute("aria-live", player.on ? "off" : "polite");
    el.sum.textContent = M.summary(P, year, el.lang);
    el.exact.textContent = t("edificado.exact.body", { year: label, ha: M.haText(nat.ha), res: M.haText(nat.res),
      other: M.haText(nat.other), pct: pct(nat.share, 1), n: nat.n, count: int(nat.n) });
    el.topH.textContent = topTitle();
    const top = M.topAdded(P, year, step, TOP), grid = app.w.grid;
    const names = M.namesApart(top.map(({ cell }) => ({ name: hexName(cell), x: grid.cx(cell), y: grid.cy(cell) })));
    const amount = M.period(P, year, step)[0] <= P.from ? "edificado.top.remains" : "edificado.top.added";
    el.top.innerHTML = top.map(({ cell, ha }, i) => `<li><button type="button" class="dk-item" data-cell="${cell}" title="${esc(t("edificado.show"))}">
        <b class="dk-name">${esc(names[i])}</b><span class="dk-when">${esc(t(amount, { ha: M.haText(ha) }))}</span></button></li>`).join("")
      || `<li class="dk-where">${esc(t("edificado.top.none"))}</li>`;
  }
}
