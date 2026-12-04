// Battles and sieges on the timeline, «Batallas y asedios» / «Battles and sieges», on a map whose data has
// batallas.json (Spain; DECISIONS E270-E308, A93-A104).
//
//   lens "batallas" in the heritage group, after the castles: each hex takes the battles and sieges that fell in it in
//     the chosen window, a decade, a century or every age (log ramp over a fixed domain, [1, the most of any hex over
//     all time], so a colour is the same count in every window; a hex with none is grey); its name carries the window
//     and its tooltip lists the hex's battles in date order
//   mode "batallas" (app/lensPanel.js): the window chips, a slider over the windows with previous, next and play (one
//     window a step, TICK_MS at ×1, ../playback.js), the strip of battles per window, the colour key on phones, the
//     window's battles (date, name linked to Wikipedia or Wikidata, kind, place, the wars they are part of; a click
//     flies to the hex), the rules, what is left out by reason, the source line, and a link to the great people alive
//     then
//   URL hash: #lens=batallas&batallas_anio=1808&batallas_paso=10|100|todas, the year signed as people write it
//     (-209 = 209 BC); defaults are left out ("anio" is the timeline's key)
//   overlay "batallas-dots" (timeline/dots.js): a dot on each hex with a battle in the window while the hexes are too
//     small to read
// batallas.json loads the first time the lens opens. A window change recomputes the per-hex counts over typed arrays
// and repaints with refreshLens() only (A18 and A26 stay intact); play adds no history entries. The rules live in
// model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import { flyToCells } from "../../app/flyToCells.js";
import { century, historical, ordinal, parseYear, roman, urlYear } from "../timeline/lifespan.js";
import { dotsOverlay } from "../timeline/dots.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import * as M from "./model.js";

const FILE = "batallas";
const MODE = "batallas";
const LENS_ID = "batallas";
const KEYS = { year: "batallas_anio", step: "batallas_paso" };
const PEOPLE = "great_people_year"; // the great people timeline, for «¿Quién vivía entonces?»
const TICK_MS = { 10: 400, 100: 1000 }; // play: one window a step at ×1 (playback.js divides it by the speed)
const FLY_SCALE = 2.4; // css px per km at most when a battle's hex flies into view
// Rising lightness and chroma, magenta to a bright ember, apart from the terrain colours; one battle already reads
// against the grey of a hex with none and the dark terrain (most hexes of a decade have one or two), and the dots get
// a light rim (HALO) so a single one stands out on the whole-country view.
const RAMP = ["#a23d8f", "#c03f78", "#d84c5c", "#e86a3e", "#f39a3c", "#ffcf6b"];
const HALO = "rgba(255,246,232,.95)";
// Dots bigger than the timeline's: at the default desktop zoom a hex is about 4 px across its radius, and a decade's
// single battles must still get a dot.
const DOTS = { min: 5, per: 1.2, max: 10 };
const REASONS = ["abroad", "gibraltar", "sea_far", "area", "spread", "no_coordinates", "excluded", "no_date", "inconsistent"];

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const n = app.w.raw.owner.length;
  const anchor = app.lensById.get("castles");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "heritage", name: t("batallas.lens"), emoji: "⚔️", format: "int",
    unit: t("batallas.unit"), unit_one: t("batallas.unitOne"), scale: "log", domain: [1, 2], higher_is: "neutral",
    source: "wikidata_batallas", description: t("batallas.desc"), ramp: RAMP, values: new Array(n).fill(null),
    null_label: t("batallas.loading"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let doc = null, P = null, names = null, wins = null, perWin = null;
  let state = null; // {year (any year of the window; kept under «todas»), step} on screen
  let linked = null; // the {year, step} in the URL: changed by a manual change or a link, never by play
  let wanted = {}; // what a link named before the data arrived
  let token = 0, el = {}, mark = null, cells = [];

  // --- words -------------------------------------------------------------------------------------------------------
  const yearText = (y) => { const h = historical(y); return h.bc ? t("timeline.bc", { n: h.n }) : String(h.n); };
  const centuryWords = (y) => {
    const { c, bc } = century(y);
    return t(bc ? "batallas.centuryBc" : "batallas.century", { c: lang() === "es" ? roman(c) : ordinal(c) });
  };
  /** The window as the lens name and the panel write it: «1800–1809», «209–200 a. C.», «siglo XIX», «todas las épocas». */
  function windowText(w, step) {
    if (step === M.ALL) return t("batallas.all");
    if (step === 100) return centuryWords(w[0]);
    const a = historical(w[0]), b = historical(w[1]);
    if (a.bc && b.bc) return t("batallas.spanBc", { from: a.n, to: b.n });
    return a.bc ? t("batallas.spanAcross", { from: a.n, to: b.n }) : t("batallas.span", { from: a.n, to: b.n });
  }
  /** The window in running text: «1800–1809», «el siglo XIX», «todas las épocas». */
  const windowIn = (w, step) => (step === 100 ? t("batallas.the", { window: windowText(w, step) }) : windowText(w, step));
  const lensName = (w, step) => (step === M.ALL ? t("batallas.lens.all")
    : t(step === 10 ? "batallas.lens.decade" : "batallas.lens.century", { window: windowText(w, step) }));
  const day = (iso) => new Intl.DateTimeFormat(country().locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(iso + "T00:00:00Z"));

  // --- the lens ----------------------------------------------------------------------------------------------------
  const current = () => M.window(state.year, state.step, doc.range);
  function paint() {
    const w = current(), layer = M.layer(P, n, M.inWindow(P, w));
    cells = [];
    layer.count.forEach((v, c) => v && cells.push([c, v]));
    Object.assign(lens, { values: layer.count, labels: layer.labels, names, domain: doc.domain, note: doc.note,
      name: lensName(w, state.step), null_label: t("batallas.none", { window: windowIn(w, state.step) }) });
    state.total = layer.total;
    if (ours()) app.refreshLens();
  }

  // Over the cached map, while the hexes are too small to read (timeline/dots.js).
  const dots = dotsOverlay(app, { id: "batallas-dots", z: 40, active: ours, cells: () => cells, stroke: HALO, size: DOTS });
  let offDots = null;

  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("batallas.lens"), t("batallas.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("batallas.lens"),
    open(dock) {
      message(dock, "batallas.loading");
      offDots = app.registerOverlay(dots);
      load(++token);
    },
    close() {
      token++;
      stop(false);
      offDots?.();
      offDots = null;
      unmark();
      el = {};
      wanted = {};
      if (doc) {
        state = { year: doc.default.anio, step: doc.default.paso };
        linked = null;
        paint(); // the picker names the lens with the window it opens at
      }
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    if (!data?.battles?.length) return message(panel.dock, "batallas.loadError");
    if (!doc) {
      doc = data;
      P = M.pack(doc.battles);
      names = doc.battles.map((b) => `${b.name} (${b.date})`);
      perWin = {};
      wins = {};
      for (const s of [10, 100]) {
        wins[s] = M.windows(s, doc.range);
        perWin[s] = M.strip(P, wins[s]);
      }
      const out = REASONS.reduce((s, r) => s + (doc.left_out[r] || 0), 0);
      lens.description = `${t("batallas.desc")} ${t("batallas.descCounts", { shown: int(doc.battles.length), out: int(out) })}`;
    }
    const step = wanted.step ?? doc.default.paso;
    state = { year: wanted.year ?? doc.default.anio, step };
    linked = { ...state };
    wanted = {};
    paint();
    build();
    render();
    app.hash.update();
  }

  // A year outside the battles' range (a link from the timeline's 2026) is kept: its window opens empty and says so.
  const start = (x) => M.window(x.year, x.step === M.ALL ? 10 : x.step)[0]; // the first year of a state's window
  /** Put the window on screen in the URL. */
  function writeLink() {
    linked = { year: state.year, step: state.step };
    app.hash.update();
  }
  /** Show another window (`year` any year in it) or step; a manual change (`commit`) also writes the URL. */
  function choose(next, commit = true) {
    if (!doc) return;
    const s = { ...state, ...next };
    const same = s.step === state.step && (s.step === M.ALL || M.window(s.year, s.step)[0] === M.window(state.year, state.step)[0]);
    state = s;
    if (!same) {
      unmark();
      paint();
      render();
    }
    if (commit) writeLink();
  }

  // Each key of a link opens the panel unless the link names another lens; a missing key is its default.
  const linkFor = (key, parse) => ({
    get() {
      if (!panel.dock) return null;
      if (!doc || !linked) return wanted[key] != null ? String(key === "year" ? urlYear(wanted.year) : wanted.step) : null;
      if (key === "step") return linked.step === doc.default.paso ? null : String(linked.step);
      if (linked.step === M.ALL || (linked.step === 10 && start(linked) === doc.default.anio)) return null;
      return urlYear(start(linked));
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l != null && l !== LENS_ID) return;
      // A link without this key on a closed panel (pasted, or Back to a view without it) leaves it closed.
      if (v == null && app.mode !== MODE) return;
      const value = v == null ? null : parse(v);
      if (v != null && value == null) return app.hash.update(); // not a year or a step: the link shows what is on screen
      if (!doc) {
        if (value == null) delete wanted[key];
        else wanted[key] = value;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      if (app.mode !== MODE) app.setMode(MODE);
      stop(false);
      choose({ [key]: value ?? (key === "year" ? doc.default.anio : doc.default.paso) }, false);
      linked = { year: state.year, step: state.step }; // what the link names, without writing it back
    },
  });
  // Registered after the panel, so a link's lens (applied in lensPanel's microtask) is on before the window.
  app.hash.register(KEYS.year, linkFor("year", (v) => parseYear(v, -Infinity, Infinity)));
  app.hash.register(KEYS.step, linkFor("step", M.parseStep));

  // --- play: one window a step, from the next to the last (from the first at the end); no history entries ----------
  // Input on the map does not stop it (a reader pans to follow the battles); the panel's own controls do. The toggle,
  // the end and a hidden tab pause it and put the window in the URL; the first step comes after a wait, as the window
  // shown is the first.
  const player = makePlayer({
    ms: () => TICK_MS[state.step], stopOnInput: false,
    step: (year) => choose({ year }, false),
    settle: writeLink,
    sync: () => render(),
  });
  function play() {
    if (player.on || !doc || state.step === M.ALL) return;
    const list = wins[state.step], last = list.length - 1;
    if (M.indexOf(list, state.year) >= last) choose({ year: list[0][0] }, false);
    let first = true;
    player.start({
      next: () => (first ? ((first = false), state.year) : list[Math.min(last, M.indexOf(list, state.year) + 1)][0]),
      last: (year) => M.indexOf(list, year) >= last,
    });
  }
  /** Stop a play (`commit`: and put the window in the URL); whether it was playing. */
  function stop(commit = true) {
    if (!player.stop()) return false;
    if (commit) writeLink();
    return true;
  }

  // --- a battle on the map -----------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function show(k) {
    mark = flyToCells(app, [P.cell[k]], FLY_SCALE);
    panel.dock?.querySelectorAll("[data-k][aria-current]").forEach((b) => b.removeAttribute("aria-current"));
    panel.dock?.querySelector(`[data-k="${k}"]`)?.setAttribute("aria-current", "true");
  }

  // --- the dock: built once per opening, then updated in place (a slider being dragged keeps its focus) ------------
  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const chip = (s, key) => `<button type="button" class="tl-btn" data-step="${s}" aria-pressed="false">${esc(t(key))}</button>`;
    const left = REASONS.filter((r) => doc.left_out[r]);
    const out = left.reduce((s, r) => s + doc.left_out[r], 0);
    const reasons = left.map((r) => t(`batallas.left.${r}`, { n: int(doc.left_out[r]) })).join(", ");
    dock.innerHTML = `
      ${panelHead("", t("batallas.close"))}
      <p class="tl-year"><b class="tl-y"></b></p>
      <span class="tl-seg" role="group" aria-label="${esc(t("batallas.step"))}">
        ${chip(10, "batallas.step.decade")}${chip(100, "batallas.step.century")}${chip(M.ALL, "batallas.step.all")}</span>
      <div class="tl-strip"><svg preserveAspectRatio="none" role="img"></svg><span class="tl-scale muted">${esc(t("batallas.logScale"))}</span></div>
      <input type="range" class="tl-slider" min="0" step="1" aria-label="${esc(t("batallas.slider"))}">
      <div class="tl-controls">
        <button type="button" class="tl-btn tl-prev">‹</button>
        <button type="button" class="tl-btn tl-next">›</button>
        ${playControl({ cls: "tl-btn" })}
      </div>
      ${panelKey()}
      <p class="tl-sum"></p>
      <p class="tl-note bt-who"><a data-who href="#"></a></p>
      <h3 class="tl-h3">${esc(t("batallas.list"))}</h3>
      <ol class="dk-list bt-list"></ol>
      <h3 class="tl-h3">${esc(t("batallas.rules"))}</h3>
      <p class="tl-note muted">${esc(doc.rules)}</p>
      <p class="tl-note muted">${esc(doc.note)}</p>
      ${out ? `<p class="tl-note muted">${esc(t("batallas.leftOut", { n: out, count: int(out), reasons }))}</p>` : ""}
      <p class="tl-note muted">${esc(t("batallas.source", { day: day(doc.retrieved) }))}</p>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), y: q(".tl-y"), svg: q(".tl-strip svg"), slider: q(".tl-slider"), prev: q(".tl-prev"),
      next: q(".tl-next"), play: q("[data-playback]"), sum: q(".tl-sum"), who: q("[data-who]"), whoP: q(".bt-who"), list: q(".bt-list"), strip: null };
    el.slider.oninput = () => { stop(false); choose({ year: wins[state.step][+el.slider.value][0] }, false); };
    el.slider.onchange = () => choose({ year: wins[state.step][+el.slider.value][0] });
    el.svg.onclick = (e) => {
      if (state.step === M.ALL) return;
      const r = el.svg.getBoundingClientRect(), list = wins[state.step];
      const i = Math.floor(((e.clientX - r.left) / r.width) * list.length);
      stop(false);
      choose({ year: list[Math.max(0, Math.min(list.length - 1, i))][0] });
    };
    el.prev.onclick = () => { stop(false); step(-1); };
    el.next.onclick = () => { stop(false); step(1); };
    bindPlayControl(dock, { toggle: () => (player.on ? stop() : play()) });
    dock.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => {
      stop(false);
      choose({ step: M.parseStep(b.dataset.step), year: M.keptYear(state.year, state.step, current()) });
    }));
    el.list.onclick = (e) => {
      if (e.target.closest?.("a")) return; // the name's link opens the article
      const row = e.target.closest?.("[data-k]");
      if (row) show(+row.dataset.k);
    };
  }

  function step(d) {
    const list = wins[state.step];
    if (!list) return;
    const i = M.neighbour(list, state.year, d);
    if (i >= 0) choose({ year: list[i][0] });
  }

  function row(k) {
    const b = doc.battles[k];
    const parts = b.parts.map((i) => doc.conflicts[i].name).join(", ");
    return `<li class="dk-item bt-row" data-k="${k}">
      <span class="dk-when">${esc(b.date)} · ${esc(doc.kinds[b.kind].name)}</span>
      <a class="dk-name" href="${esc(b.wiki)}" target="_blank" rel="noopener">${esc(b.name)}</a>
      <button type="button" class="bt-place" title="${esc(t("batallas.show"))}">${esc(b.place)}</button>
      ${parts ? `<span class="dk-where">${esc(t("batallas.partOf", { parts }))}</span>` : ""}
      ${b.legendary ? `<span class="dk-where">${esc(t("batallas.legendary"))}</span>` : ""}</li>`;
  }

  function render() {
    if (!doc || !state || !el.slider) return;
    const w = current(), s = state.step, all = s === M.ALL, list = all ? null : wins[s];
    const text = windowText(w, s);
    el.title.textContent = lens.name;
    el.y.textContent = text[0].toUpperCase() + text.slice(1); // «Siglo XIX», «Todas las épocas»
    panel.dock.querySelectorAll("[data-step]").forEach((b) => b.setAttribute("aria-pressed", String(M.parseStep(b.dataset.step) === s)));
    // The strip: battles per window of the step (per century under «todas»).
    const stripStep = all ? 100 : s, counts = perWin[stripStep], strip = wins[stripStep];
    const top = Math.max(1, ...counts), h = (c) => (c ? Math.log1p(c) / Math.log1p(top) : 0);
    if (el.strip !== stripStep) {
      el.strip = stripStep;
      el.svg.setAttribute("viewBox", `0 0 ${counts.length} 40`);
      el.svg.setAttribute("aria-label", t(stripStep === 10 ? "batallas.strip.decade" : "batallas.strip.century",
        { from: yearText(doc.range[0]), to: yearText(doc.range[1]) }));
      el.svg.innerHTML = counts.map((c, i) => (c ? `<rect x="${i}" y="${(1 - h(c)) * 40}" width="1" height="${h(c) * 40}"/>` : "")).join("")
        + `<line class="tl-now" y1="0" y2="40"/>`;
    }
    const now = el.svg.querySelector(".tl-now");
    if (now) {
      const inside = w[1] >= doc.range[0] && w[0] <= doc.range[1];
      const x = all || !inside ? -1 : M.indexOf(strip, state.year) + 0.5;
      now.setAttribute("x1", x);
      now.setAttribute("x2", x);
    }
    el.slider.hidden = all;
    el.prev.hidden = el.next.hidden = el.play.hidden = all;
    if (!all) {
      const i = M.indexOf(list, state.year);
      el.slider.max = String(list.length - 1);
      el.slider.value = String(i);
      el.slider.setAttribute("aria-valuetext", t("batallas.valuetext", { window: text, n: state.total, count: int(state.total) }));
      const unit = s === 10 ? "decade" : "century";
      for (const [b, dir] of [[el.prev, "prev"], [el.next, "next"]]) {
        const label = t(`batallas.${dir}.${unit}`);
        b.setAttribute("aria-label", label);
        b.title = label;
      }
      el.prev.disabled = M.neighbour(list, state.year, -1) < 0;
      el.next.disabled = M.neighbour(list, state.year, 1) < 0;
      syncPlayControl(panel.dock, player.on, t("batallas.play"));
    }
    el.sum.setAttribute("aria-live", player.on ? "off" : "polite");
    const shown = M.list(P, w), approx = shown.filter((k) => doc.battles[k].approx).length;
    el.sum.textContent = t(all ? "batallas.summaryAll" : "batallas.summary", { n: shown.length, count: int(shown.length), window: windowIn(w, s), total: int(P.n) })
      + (approx && !all ? " " + t("batallas.approx", { n: approx, count: int(approx) }) : ""); // every age holds them whole
    el.list.innerHTML = shown.length ? shown.map(row).join("") : `<li class="muted">${esc(t("batallas.empty"))}</li>`;
    const people = !all && app.lensById.has(PEOPLE);
    el.whoP.hidden = !people;
    if (people) {
      el.who.textContent = t("batallas.who");
      el.who.setAttribute("href", `#lens=${PEOPLE}&anio=${urlYear(w[0])}`);
    }
    if (ours()) panel.updateKey(lens, t("batallas.key"));
  }
}
