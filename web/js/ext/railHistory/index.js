// The railway network through time, "La red de tren en {año}" / "The railway network in {year}", on a map whose data
// has tren_historia.json (Spain; DECISIONS E266–E269, A91).
//
//   lens "rail_year" (categorical: con estación, solo vía, perdió el tren, nunca tuvo tren) and lens "rail_arrival"
//     (the year the hex's first station opened, a ramp over the data's span), after "rail_madrid" (or "commuters"
//     when the train lens is absent) in the picker; rail_year carries the year in its name. The hexes outside the
//     data (Canarias, Ceuta, Melilla: doc.outside) are the lenses' no_data, so they read "sin datos", never "no rail"
//   mode "tren" (app/lensPanel.js): the left dock with the year, a strip of km open per year by gauge, a slider, steps
//     by year or decade, play, the view switch, the sections that open and close that year (a click flies to them)
//     and the notes on coverage; on phones the panel carries the lens's colour key (panelKey)
//   static layers, while rail_year is on: "rail-history-track" (z 56, the year's open track by gauge, high speed on
//     top) and "rail-history-stations" (z 69, the year's open stations as dots), both signed with the year, so a year
//     change repaints them in the same repaint as the lens; the map's own rail layer hides (hides_layers)
//   URL hash: #lens=rail_year&tren=1900; no tren (or one outside the data's span, checked once the file is in) = the
//     last year of the data
// tren_historia.json loads the first time the panel opens; the year rule and every number derived from it live in
// model.js. A year change is Object.assign on the lens and refreshLens(), never app.invalidate() (A18, A26 stand);
// while the slider drags, the map repaints at most every PAINT_GAP_MS and the panel at once; play adds no history.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { creditsBelowTopBar, flyToCells } from "../../app/flyToCells.js";
import { t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import { buildPieces, visibleTiles, strokeAll } from "../../render/art/improvements.js";
import { tapShows } from "../../ui/tooltip.js";
import { linkIndex, hitLink } from "../layers/links.js";
import * as M from "./model.js";

const FILE = "tren_historia";
const YEAR = "rail_year";
const ARRIVAL = "rail_arrival";
const MODE = "tren";
const HASH_KEY = "tren";
const AFTER = ["rail_madrid", "commuters"];
// play: one step per tick (a year: the whole run in about a minute); the timeline's control, until feat/velocidad's
const TICK_MS = { 1: 350, 10: 900 };
const PAINT_GAP_MS = 120; // while the slider drags, the map repaints at most this often (A31)
const CACHE_YEARS = 12; // years whose track pieces are kept
const TOP = 8; // sections listed per change list
const FLY_SCALE = 2.4;
const DETAIL_RPX = 14; // below this hex radius, no casings and no dot outlines (as the train lens, A18's 3 ms a layer)
// Hex colours: a station, track only, lost, never had rail (a light grey, apart from the map's darker no-data grey);
// the year's track by class over them (high speed, Iberian, narrow).
const CAT_COLORS = ["#2f979c", "#c2e39f", "#d9a35f", "#a9a59b"];
const TRACK_COLORS = ["#c8372d", "#1d1a18", "#6b4a2e"];
// "Llegada del tren": early dark, late light (the train lens's ramp, reversed).
const ARRIVAL_RAMP = ["#1b2f57", "#1f5f86", "#2f979c", "#74c49f", "#c2e39f", "#f6f9cf"];
const DRAW_ORDER = [2, 1, 0]; // narrow first, high speed on top

export function install(app) {
  const after = AFTER.map((id) => app.lensById.get(id)).find(Boolean);
  if (!country().data?.includes(FILE) || !after) return;
  const n = app.w.raw.owner.length;
  const empty = () => new Array(n).fill(null);
  const common = { group: after.group, icon: "t-rail", emoji: "🚆", source: "ferrocarril_historico", values: empty() };
  // a categorical lens as lenses.json writes one: the colours are its ramp, the category index its value
  const yearLens = { ...common, id: YEAR, name: t("railHistory.year.name"), format: "category", scale: "linear",
    higher_is: "neutral", ramp: CAT_COLORS, domain: [0, CAT_COLORS.length - 1], unit: t("railHistory.year.unit"),
    description: t("railHistory.year.desc"), hides_layers: ["rail"],
    categories: M.CATEGORIES.map((k, i) => ({ name: t(`railHistory.cat.${k}`), description: t(`railHistory.cat.${k}.desc`), color: CAT_COLORS[i] })) };
  // no domain until the file is in (world.js and the legend wait for it): the span is the data's
  const arrivalLens = { ...common, id: ARRIVAL, name: t("railHistory.arrival.name"), format: "year", scale: "linear",
    domain: null, bounded: true, ramp: ARRIVAL_RAMP, higher_is: "neutral", unit: t("railHistory.arrival.unit"),
    description: t("railHistory.arrival.desc"), null_label: t("railHistory.arrival.null") };
  app.addLens(yearLens, { after: after.id });
  app.addLens(arrivalLens, { after: YEAR });
  const ours = (l) => l === yearLens || l === arrivalLens;

  let P = null, series = null, arr = null, state = null;
  let year = null; // the year on the panel
  let painted = null; // the year the lens and the layers hold
  let committed = null; // the year in the URL (a manual change; null = the last year)
  let step = 1, playing = false, timer = 0, raf = 0, paintTimer = 0, paintRaf = 0, lastPaint = 0;
  let el = {}, mark = null, token = 0;
  const cache = new Map(); // year → {tiles, index, stations, dots}

  // --- the lenses ------------------------------------------------------------------------------------------------
  function paint(refresh = true) {
    clearTimeout(paintTimer);
    cancelAnimationFrame(paintRaf);
    lastPaint = performance.now();
    painted = year;
    state = M.hexState(P, year, app.w.raw.owner);
    Object.assign(yearLens, { values: state.values, name: t("railHistory.year.nameYear", { year }), tip: (c) => M.hexTip(P, state, c) });
    if (refresh && ours(app.state.lens)) app.refreshLens();
  }

  function schedulePaint(final) {
    clearTimeout(paintTimer);
    cancelAnimationFrame(paintRaf);
    if (painted === year) return;
    if (final) return paint();
    const wait = Math.max(0, PAINT_GAP_MS - (performance.now() - lastPaint));
    paintTimer = setTimeout(() => (paintRaf = requestAnimationFrame(() => paint())), wait);
  }

  /** The year's drawing: track pieces, their hit index and the open stations, built once per year (a few kept). */
  function pieces(y) {
    let c = cache.get(y);
    if (c) {
      cache.delete(y);
      cache.set(y, c); // most recently used last
      return c;
    }
    const links = M.linksAt(P, y);
    c = { tiles: buildPieces(app.w, links, DRAW_ORDER), index: linkIndex(links.map(([a, b, cls, k]) => ({ a, b, cls, k }))),
          stations: M.stationsAt(P, y).sort((a, b) => P.T.cls[b] - P.T.cls[a]), dots: null };
    cache.set(y, c);
    if (cache.size > CACHE_YEARS) cache.delete(cache.keys().next().value);
    return c;
  }

  const on = () => app.state.lens === yearLens && !!P && painted != null;
  const sig = () => String(painted);

  app.registerStaticLayer({
    id: "rail-history-track", z: 56, visible: on, sig,
    draw(ctx, vp, w, o) {
      const s = vp.s, tiles = visibleTiles(pieces(painted).tiles, vp, 4 / s);
      if (!tiles.length) return;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      if (o.Rpx >= DETAIL_RPX) {
        ctx.strokeStyle = "rgba(255,250,238,.8)";
        for (const c of DRAW_ORDER) {
          ctx.lineWidth = (M.lineWidth(c, o.Rpx) + 1.6) / s;
          strokeAll(ctx, tiles, c);
        }
      }
      for (const c of DRAW_ORDER) {
        ctx.strokeStyle = TRACK_COLORS[c];
        ctx.lineWidth = M.lineWidth(c, o.Rpx) / s;
        strokeAll(ctx, tiles, c);
      }
    },
    hit(x, y, Rpx) {
      const it = hitLink(pieces(painted).index, app.w.grid, x, y, Rpx, (q) => M.lineWidth(q.cls, Rpx));
      return it ? { k: it.k } : null;
    },
    tooltip: (it) => M.linkTip(P, it.k),
    click: tapShows((it) => M.linkTip(P, it.k)),
  });

  app.registerStaticLayer({
    id: "rail-history-stations", z: 69, visible: on, sig,
    draw(ctx, vp, w, o) {
      // One path per class, built once per (year, zoom): a drag repaints strips at the same zoom (A18).
      const c = pieces(painted), s = vp.s, detail = o.Rpx >= DETAIL_RPX;
      if (c.dots?.Rpx !== o.Rpx) {
        const r = M.dotRadius(o.Rpx) / s;
        c.dots = { Rpx: o.Rpx, paths: M.CLASSES.map(() => new Path2D()) };
        for (const k of c.stations) {
          const p = c.dots.paths[P.T.cls[k]];
          p.moveTo(P.T.x[k] + r, P.T.y[k]);
          p.arc(P.T.x[k], P.T.y[k], r, 0, 2 * Math.PI);
        }
      }
      ctx.lineWidth = 1 / s;
      for (const cls of DRAW_ORDER) {
        ctx.fillStyle = detail ? "#fffaf0" : TRACK_COLORS[cls];
        ctx.strokeStyle = TRACK_COLORS[cls];
        ctx.fill(c.dots.paths[cls]);
        if (detail) ctx.stroke(c.dots.paths[cls]);
      }
    },
    hit: (x, y, Rpx) => {
      const k = M.hitStation(P, pieces(painted).stations, x, y, Rpx, app.w.grid.R);
      return k == null ? null : { k };
    },
    tooltip: (it) => M.stationTip(P, it.k),
    click: tapShows((it) => M.stationTip(P, it.k)),
  });

  // --- the panel ---------------------------------------------------------------------------------------------------
  const fromHash = () => { const l = app.lensById.get(app.hash.value("lens")); return ours(l) ? l : null; };
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("railHistory.year.name"), t("railHistory.close"))}<p class="muted">${esc(t(key))}</p>`;
  };

  const panel = lensPanel(app, [yearLens, arrivalLens], {
    mode: MODE, label: t("railHistory.year.name"),
    open(dock) {
      message(dock, "railHistory.loading");
      document.addEventListener("visibilitychange", onVisibility);
      load(++token);
    },
    close() {
      token++;
      stop();
      clearTimeout(paintTimer);
      cancelAnimationFrame(paintRaf);
      document.removeEventListener("visibilitychange", onVisibility);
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
    if (!doc?.sections) return message(panel.dock, "railHistory.loadError");
    if (!P) {
      P = M.pack(doc);
      series = M.kmSeries(P);
      arr = M.arrival(P, n);
      yearLens.no_data = doc.outside;
      Object.assign(arrivalLens, { values: arr.values, domain: [P.from, P.to], no_data: doc.outside, tip: (c) => M.arrivalTip(P, arr, c) });
      if (app.state.lens === arrivalLens) app.refreshLens();
    }
    committed = M.parseYear(committed, P); // a link read before the file was in names any four-digit year
    year = committed ?? P.to;
    build();
    paint();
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

  // Registered after the panel, so a link's lens is on before the year (A60). No tren, or one outside the data, means
  // the last year (before the file is in, any four-digit year is kept and load() checks it against the span); with
  // neither tren nor one of the lenses the lens key decides.
  app.hash.register(HASH_KEY, {
    get: () => (app.mode === MODE && committed != null ? String(committed) : null),
    set(v) {
      const y = P ? M.parseYear(v, P) : M.yearOf(v);
      if (y == null && !fromHash()) return;
      stop();
      committed = y;
      if (P) setYear(committed ?? P.to);
      if (app.mode !== MODE) app.setMode(MODE);
    },
  });

  // --- play (ext/timeline's control) ------------------------------------------------------------------------------
  function play() {
    if (playing || !P) return;
    playing = true;
    if (year >= P.to) setYear(P.from);
    afterFrames();
    render();
  }
  function stop() {
    if (!playing) return false;
    playing = false;
    clearTimeout(timer);
    cancelAnimationFrame(raf);
    render();
    return true;
  }
  function pause() {
    if (stop()) setYear(year, { commit: true });
  }
  function afterFrames() {
    raf = requestAnimationFrame(() => (raf = requestAnimationFrame(() => (timer = setTimeout(tick, TICK_MS[step])))));
  }
  function tick() {
    if (!playing) return;
    setYear(M.next(year, step, P.from, P.to));
    if (year >= P.to) pause();
    else afterFrames();
  }
  function onVisibility() {
    if (document.hidden) pause();
  }

  /** Fly to the sections of a list item (`ks`, its data-k) and mark it. */
  function show(ks) {
    const cells = ks.split(",").flatMap((k) => M.sectionCells(P, +k));
    mark = flyToCells(app, cells, FLY_SCALE, { padTop: 24 + creditsBelowTopBar(app) });
    panel.dock?.querySelectorAll(".dk-item[aria-current]").forEach((b) => b.removeAttribute("aria-current"));
    panel.dock?.querySelector(`.dk-item[data-k="${ks}"]`)?.setAttribute("aria-current", "true");
  }

  // --- the dock: built once per opening, then updated in place --------------------------------------------------
  function strip() {
    const top = Math.max(...series.total), H = 40, nY = series.years.length;
    let base = new Array(nY).fill(0);
    const shapes = [1, 2, 0].map((c) => { // Iberian at the bottom, then narrow, high speed on top
      const lower = base, upper = base.map((b, i) => b + series.km[c][i]);
      base = upper;
      const pts = upper.map((v, i) => `${i + 0.5},${(H - (v / top) * H).toFixed(2)}`)
        .concat(lower.map((v, i) => `${i + 0.5},${(H - (v / top) * H).toFixed(2)}`).reverse());
      return `<polygon points="${pts.join(" ")}" fill="${TRACK_COLORS[c]}" fill-opacity="${c === 1 ? 0.55 : 0.8}"/>`;
    });
    return { svg: shapes.join(""), nY };
  }

  function build() {
    const dock = panel.dock, d = P.doc, left = d.left_out;
    const { svg, nY } = strip();
    const btn = (cls, text) => `<button type="button" class="tl-btn ${cls}">${text}</button>`;
    const corr = d.corrections.map((c) => `<li>${esc(M.correctionText(c))} (<a href="${esc(c.source)}" target="_blank" rel="noopener">${esc(t("railHistory.correctionSource"))}</a>)</li>`).join("");
    dock.innerHTML = `
      ${panelHead("", t("railHistory.close"))}
      <p class="tl-year"><b class="tl-y"></b></p>
      <div class="tl-strip">
        <svg viewBox="0 0 ${nY} 40" preserveAspectRatio="none" role="img"
          aria-label="${esc(t("railHistory.strip", { from: P.from, to: P.to }))}">${svg}<line class="tl-now" y1="0" y2="40"/></svg>
      </div>
      <input type="range" class="tl-slider" min="${P.from}" max="${P.to}" step="1" aria-label="${esc(t("railHistory.year"))}">
      <div class="tl-controls">
        ${btn("tl-prev", "‹")}
        <button type="button" class="tl-btn tl-play" aria-pressed="false"></button>
        ${btn("tl-next", "›")}
        <span class="tl-seg" role="group" aria-label="${esc(t("railHistory.step"))}">
          <button type="button" class="tl-btn" data-step="1">${esc(t("railHistory.step.year"))}</button><button type="button" class="tl-btn" data-step="10">${esc(t("railHistory.step.decade"))}</button></span>
      </div>
      <div class="tl-seg tl-view" role="group" aria-label="${esc(t("railHistory.view"))}">
        <button type="button" class="tl-btn tl-view-year" data-lens="${YEAR}"></button><button type="button" class="tl-btn" data-lens="${ARRIVAL}">${esc(t("railHistory.view.arrival"))}</button></div>
      ${panelKey()}
      <p class="tl-note muted rh-arrival-note" hidden>${esc(t("railHistory.arrival.note"))}</p>
      <p class="tl-sum"></p>
      <h3 class="tl-h3 rh-open-h"></h3>
      <ol class="dk-list rh-open"></ol>
      <h3 class="tl-h3 rh-closed-h"></h3>
      <ol class="dk-list rh-closed"></ol>
      <p class="tl-note muted rh-hint" hidden>${esc(t("railHistory.hint"))}</p>
      <p class="tl-note muted">${esc(t("railHistory.rule"))}</p>
      <p class="tl-note muted">${esc(t("railHistory.stations"))}</p>
      <p class="tl-note muted">${esc(t("railHistory.coverage"))}</p>
      <p class="tl-note muted">${esc(t("railHistory.leftOut", { noYear: int(left.stations_no_year), noCoords: int(left.stations_no_coords),
        bad: int(left.stations_bad_years), noSection: int(left.no_section), inconsistent: int(left.inconsistent),
        stubs: int(left.sections_stub) }))}</p>
      ${corr ? `<p class="tl-note muted">${esc(t("railHistory.corrections"))}</p><ul class="tl-note muted">${corr}</ul>` : ""}
      <p class="tl-note muted">${esc(t("railHistory.source"))}</p>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), y: q(".tl-y"), now: q(".tl-now"), svg: q(".tl-strip svg"), slider: q(".tl-slider"),
      prev: q(".tl-prev"), next: q(".tl-next"), play: q(".tl-play"), viewYear: q(".tl-view-year"), sum: q(".tl-sum"),
      openH: q(".rh-open-h"), open: q(".rh-open"), closedH: q(".rh-closed-h"), closed: q(".rh-closed"), hint: q(".rh-hint"),
      arrivalNote: q(".rh-arrival-note") };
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
    el.play.onclick = () => (playing ? pause() : play());
    dock.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => { step = +b.dataset.step; render(); }));
    dock.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
    const pick = (e) => {
      const b = e.target.closest("button[data-k]");
      if (b) show(b.dataset.k);
    };
    el.open.onclick = pick;
    el.closed.onclick = pick;
  }

  /** What follows the lens: the pressed view, the title (the arrival view does not follow the year, and says so)
   * and the phone's colour key. */
  function updateView() {
    const l = app.state.lens;
    panel.dock?.querySelectorAll("[data-lens]").forEach((b) => b.setAttribute("aria-pressed", String(l?.id === b.dataset.lens)));
    if (!el.slider || !ours(l)) return;
    const arrival = l === arrivalLens;
    el.title.textContent = arrival ? t("railHistory.arrival.name") : t("railHistory.title", { year });
    el.arrivalNote.hidden = !arrival;
    panel.updateKey(l, arrival ? t("railHistory.key.arrival") : t("railHistory.key.year", { year: painted ?? year }));
  }

  const list = (items) => {
    const shown = items.slice(0, TOP), rest = items.slice(TOP);
    const html = shown.map(({ ks, km }) => `<li><button type="button" class="dk-item" data-k="${ks.join(",")}" title="${esc(t("railHistory.show"))}">
        <b class="dk-name">${esc(M.sectionShort(P, ks[0]))}</b><span class="dk-when">${esc(M.kmText(km))} · ${esc(M.className(P.S.cls[ks[0]]))}</span></button></li>`);
    if (rest.length) html.push(`<li class="dk-where">${esc(t("railHistory.more", { n: rest.length, count: int(rest.length), km: M.kmText(M.kmOf(rest)) }))}</li>`);
    return html.join("") || `<li class="dk-where">${esc(t("railHistory.nothing"))}</li>`;
  };

  function render() {
    const dock = panel.dock;
    if (!dock || !P || !el.slider) return;
    const i = year - P.from, km = series.total[i];
    el.y.textContent = String(year);
    el.slider.value = String(year);
    el.slider.setAttribute("aria-valuetext", t("railHistory.valuetext", { year, km: int(km) }));
    el.now.setAttribute("x1", i + 0.5);
    el.now.setAttribute("x2", i + 0.5);
    const unit = step === 1 ? "year" : "decade";
    for (const [b, dir] of [[el.prev, "prev"], [el.next, "next"]]) {
      const label = t(`railHistory.${dir}.${unit}`);
      b.setAttribute("aria-label", label);
      b.title = label;
    }
    el.prev.disabled = year <= P.from;
    el.next.disabled = year >= P.to;
    el.play.setAttribute("aria-pressed", String(playing));
    el.play.innerHTML = `<span aria-hidden="true">${playing ? "❚❚" : "▶"}</span> ${esc(playing ? t("railHistory.pause") : t("railHistory.play"))}`;
    dock.querySelectorAll("[data-step]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.step === step)));
    el.viewYear.textContent = t("railHistory.view.year", { year });
    updateView();
    const stations = M.stationCount(P, year);
    const parts = [1, 2, 0].filter((c) => series.km[c][i] >= 0.05)
      .map((c) => t("railHistory.summary.part", { km: int(series.km[c][i]), class: M.className(c) })).join(", ");
    el.sum.setAttribute("aria-live", playing ? "off" : "polite");
    el.sum.textContent = km >= 0.05 ? t("railHistory.summary", { year, km: int(km), parts, n: stations, count: int(stations) })
      : t("railHistory.summary.none", { year });
    const ch = M.changesIn(P, year);
    el.openH.textContent = t("railHistory.opened", { year });
    el.open.innerHTML = list(ch.opened);
    el.closedH.textContent = t("railHistory.closed", { year });
    el.closed.innerHTML = list(ch.closed);
    el.hint.hidden = !!(ch.opened.length || ch.closed.length);
  }
}
