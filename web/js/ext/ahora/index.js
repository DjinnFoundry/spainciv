// «España ahora» / "Spain now", for a country whose page settings say `sunset: true` (the flag that says the map has
// Spain's sun and clocks: ext/sun). DECISIONS A240, A242, E540-E543.
//
//   map toggle "ahora" (🌙) in the Map menu, off by default (on in the URL as #layers=…,ahora)
//   overlay "ahora-night" (z −14: under the eclipse shadow at −12 and the explore fog at −10; not in shared images,
//     which carry no time): every hex of the grid, land and sea, shaded by the Sun's altitude at its centre this
//     minute (model.js codes; thinner over an active lens, as the fog), and the line where the Sun is on the horizon
//     along the hex edges, orange where it sets and pale gold where it rises
//   the card «España ahora» in the top-left column it shares with the explore panel (../mapCards.js), foldable to its
//     first line and folded by default on phones: the official clocks, where the Sun is setting or rising (or the
//     next first sunrise or sunset when all Spain, or all of it but the Canaries, is in night or day), the declared
//     fiestas whose date falls today (a click flies to their hexes) with the link to the month's calendar, the next
//     eclipse with a link to its lens («Ver la sombra ahora» while it is passing), and the fold «Cifras exactas y
//     fuentes»
// The night repaints on the minute, only the hexes whose code changed (../hexCanvas.js), and only while the toggle is
// on and the tab visible; its line is worked out again only when a hex crossed the horizon (DECISIONS A304); the
// static map and its cache are never touched (A18, A26). Spain's day changes at midnight on the peninsula's clock, and
// the card follows. fiestas.json and eclipses.json load the first time the toggle turns on.
import { country } from "../../app/country.js";
import { retrying } from "../../app/data.js";
import { FLY_SCALE, flyToCells } from "../../app/flyToCells.js";
import { esc } from "../../format.js";
import { t } from "../../i18n.js";
import { LENS_ALPHA } from "../explore/fog.js";
import { createHexCanvas, pixel } from "../hexCanvas.js";
import { mapCards } from "../mapCards.js";
import { isoDay, spainToday } from "../sun/solar.js";
import * as M from "./model.js";

const TOGGLE = "ahora";
const Z = -14;
const PX_PER_KM = 0.5; // a 10 km hex is 5 px across, softened by the smoothing: about 870 × 645 px for Spain's grid
const MINUTE = 60e3;
const SETTLE_MS = 50; // after the minute turns, so the tick lands inside the new minute
const LINE_PX = 2; // the line's width in css px

const storage = () => {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
};
const media = (q) => globalThis.matchMedia?.(q).matches ?? false;
// When the browser is idle, with a deadline: the first build of the night.
const idle = (f) => (globalThis.requestIdleCallback ? requestIdleCallback(f, { timeout: 300 }) : setTimeout(f, 0));
const measure = (name, t0, detail) => performance.measure?.(name, { start: t0, end: performance.now(), detail });

export function install(app) {
  if (!country().sunset) return;
  const { w } = app;
  const geo = M.hexGeo(app.data.world.country?.projection, w.grid);
  if (!geo) return;
  const placeOf = (i) => w.raw.counties?.[w.raw.county?.[i]]?.name || w.raw.states[w.raw.owner[i]]?.name || "";
  const names = new Map((w.raw.counties || []).map((c) => [c.geoid, c.name]));
  const municipality = (code) => names.get(code);
  const foldKey = `${country().product}.ahora.folded`;

  let on = false, steps = null, night = null, canvas = null, codes = null, lines = [], paths = [], timer = 0, card = null;
  let offOverlay = null;
  let day = null, moment = null, sun = null, extremes = null, rest = [], lens = null, html = {};
  let fiestas = null, eclipses = null; // a file: null while loading, false when it failed
  let shown = { fiestas: [], eclipse: null };

  // --- the night -----------------------------------------------------------------------------------------------------
  // In idle tasks, so none holds the page for long: the hexes' lon/lat and the regions' neighbours, a slice per task
  // (model.js nightSteps, an «ahora-build» each whose detail names the step), the canvas and its rasterising
  // («ahora-raster»), the first paint and the card («ahora-paint»; the canvas's own paint inside it, as in every
  // minute, is «ahora-canvas»). DECISIONS A242, A304.
  function build() {
    if (!on || night) return;
    const t0 = performance.now();
    steps ??= M.nightSteps({ grid: w.grid, owner: w.raw.owner, lonLat: geo.lonLat, region: geo.region });
    const step = steps.next();
    measure("ahora-build", t0, step.done ? "neighbours" : step.value); // the step it ran (model.js nightSteps)
    if (!step.done) return void idle(build);
    night = step.value;
    steps = null;
    idle(raster);
  }
  function raster() {
    if (!on || canvas) return;
    const t0 = performance.now();
    const all = Array.from({ length: night.n }, (_, i) => i);
    canvas = createHexCanvas(w.grid, all, { pxPerKm: PX_PER_KM, fills: M.ALPHA.map((a) => (a ? pixel(M.SHADE(a)) : 0)),
      measure: "ahora-canvas" });
    canvas.prepare();
    measure("ahora-raster", t0);
    idle(firstPaint);
  }
  function firstPaint() {
    if (!on || !canvas || canvas.painted()) return;
    const t0 = performance.now();
    tick(true);
    measure("ahora-paint", t0);
  }

  function edgesPath(edges) {
    const p = new Path2D();
    for (const [ax, ay, bx, by] of edges) {
      p.moveTo(ax, ay);
      p.lineTo(bx, by);
    }
    return p;
  }

  // A new minute: the codes, the hexes that changed, the line and the card. The line's edges and its path are built
  // again only when a hex crossed the horizon since the last minute (or on the first paint); otherwise each line keeps
  // them and only its kind is worked out again. «ahora-night» measures the whole minute, the card included. A day's
  // sunLayers (the fold's extremes and, while all Spain or all of one region is in night or day, its next first sunrise
  // or sunset) are worked out once the browser is idle, never inside the minute: the card says it is working the Sun
  // out until then.
  function tick(first = false) {
    clearTimeout(timer);
    timer = 0;
    if (!on || !canvas) return;
    const now = new Date(), t0 = performance.now();
    moment = now;
    codes = night.codes(now, codes ?? undefined);
    canvas.paint(codes);
    if (first || night.upFlips() > 0) {
      lines = night.lines(codes, now);
      paths = typeof Path2D === "function" ? lines.map((l) => ({ kind: l.kind, path: edgesPath(l.edges) })) : [];
    } else {
      lines = night.kinds(lines, now);
      paths = paths.map((p, k) => ({ kind: lines[k].kind, path: p.path }));
    }
    sun = night.sun(codes, now, lines, { lazy: true });
    const today = spainToday(now);
    if (isoDay(today) !== day) {
      day = isoDay(today);
      extremes = null;
    }
    if (!extremes || sun.kind === "wait") {
      idle(() => {
        if (!night || day !== isoDay(today)) return;
        extremes ??= night.extremes(today);
        if (sun?.kind === "wait") sun = night.sun(codes, moment, lines);
        render(new Date());
      });
    }
    render(now);
    if (!first) measure("ahora-night", t0);
    app.requestDraw?.();
    arm();
  }

  function arm() {
    clearTimeout(timer);
    if (on && !globalThis.document?.hidden) timer = setTimeout(() => tick(), MINUTE - (Date.now() % MINUTE) + SETTLE_MS);
  }

  function draw(ctx, cam) {
    if (!canvas) return;
    const l = app.state?.lens?.id ?? null;
    if (l !== lens) { // the card's eclipse countdown is exact beside the eclipse lens
      lens = l;
      queueMicrotask(() => render(new Date()));
    }
    canvas.draw(ctx, l ? LENS_ALPHA : 1);
    if (!paths.length) return;
    ctx.save();
    ctx.lineWidth = LINE_PX / (cam?.scale || 1);
    ctx.lineCap = "round";
    for (const { kind, path } of paths) {
      ctx.strokeStyle = M.LINE[kind];
      ctx.stroke(path);
    }
    ctx.restore();
  }

  // A hidden tab stops the tick; back in view, the night is painted for this minute at once.
  globalThis.document?.addEventListener?.("visibilitychange", () => {
    if (!on) return;
    if (document.hidden) clearTimeout(timer);
    else tick();
  });

  // --- the files -----------------------------------------------------------------------------------------------------
  // A file that failed is asked again the next time the layer is switched on; one that loaded is kept.
  const fetchFile = (name) => app.loadData(name).then((d) => d || false, () => false);
  const load = retrying(() => Promise.all([
    fiestas || fetchFile("fiestas").then((d) => (fiestas = d?.fiestas ? d : false)),
    eclipses || fetchFile("eclipses").then((d) => (eclipses = d?.eclipses ? d : false)),
  ]).then(() => {
    render(new Date());
    return fiestas && eclipses ? true : null;
  }));

  // --- the card ------------------------------------------------------------------------------------------------------
  const folded = () => {
    try {
      const v = storage()?.getItem(foldKey);
      if (v != null) return v === "1";
    } catch { /* not remembered */ }
    return media("(max-width: 700px)"); // a phone starts with the card folded
  };
  // `keep`: a fold the visitor chose is remembered; the default of the screen is not.
  function setFolded(v, keep = true) {
    if (keep) {
      try {
        storage()?.setItem(foldKey, v ? "1" : "0");
      } catch { /* not remembered */ }
    }
    card.classList.toggle("folded", v);
    const btn = card.querySelector(".ah-fold");
    btn.setAttribute("aria-expanded", String(!v));
    btn.setAttribute("aria-label", t(v ? "ahora.expand" : "ahora.collapse"));
    btn.textContent = v ? "▾" : "▴";
  }

  function showCard() {
    card = document.createElement("section");
    card.className = "panel ah-card";
    card.setAttribute("aria-label", t("ahora.title"));
    card.innerHTML = `<div class="ah-head"><h2>${esc(t("ahora.title"))}</h2>
        <button type="button" class="ah-fold" data-act="fold"></button></div>
      <p class="ah-clock"></p>
      <div class="ah-more">
        <p class="ah-sun"></p>
        <div class="ah-fiestas"></div>
        <div class="ah-ecl"></div>
        <details class="ah-exact"><summary>${esc(t("ahora.fold"))}</summary><div class="ah-lines"></div></details>
      </div>`;
    html = {};
    card.addEventListener("click", onClick);
    mapCards().appendChild(card);
    setFolded(folded(), false);
  }

  const fiestaItem = ({ fiesta: f, label, when }, k) => {
    const body = `<b>${esc(label)}</b> <span class="ah-when">«${esc(when)}»</span>`;
    return f.cells?.length
      ? `<li><button type="button" class="ah-link" data-act="fiesta" data-k="${k}" title="${esc(t("ahora.fiestas.show"))}">${body}</button></li>`
      : `<li>${body} <span class="muted">${esc(t("ahora.fiestas.nowhere"))}</span></li>`;
  };

  // A block's html, written only when it changes: an open «y dos más» and the focus on a button survive the minute.
  function put(sel, h) {
    if (html[sel] === h) return;
    html[sel] = h;
    card.querySelector(sel).innerHTML = h;
  }

  function render(now) {
    if (!card) return;
    const s = M.cardSentences({ sun, extremes, placeOf, municipality, fiestas, eclipses, locale: country().locale,
      exact: lens === "eclipses" }, now);
    card.querySelector(".ah-clock").textContent = s.clock;
    card.querySelector(".ah-sun").textContent = s.sun;
    const f = s.fiestas, items = f.items || [];
    rest = f.rest || [];
    shown = { fiestas: [...items, ...rest].map((x) => x.fiesta), eclipse: s.eclipse };
    put(".ah-fiestas", `<p>${esc(f.lead)}</p>
      ${items.length ? `<ul class="ah-list">${items.map(fiestaItem).join("")}</ul>` : ""}
      ${f.more ? `<details class="ah-rest"><summary>${esc(f.more)}</summary><ul class="ah-list">${rest.map((x, k) => fiestaItem(x, items.length + k)).join("")}</ul></details>` : ""}
      ${f.month ? `<p><button type="button" class="ah-link" data-act="month">${esc(f.month.text)} →</button></p>` : ""}`);
    const e = s.eclipse;
    const button = e.kind === "now" ? `<button type="button" class="btn" data-act="shadow">${esc(t("ahora.ecl.shadow"))}</button>`
      : e.id ? `<button type="button" class="ah-link" data-act="eclipse">${esc(t("ahora.ecl.open"))} →</button>` : "";
    put(".ah-ecl", `<p>${esc(e.text)}</p>${button ? `<p>${button}</p>` : ""}`);
    put(".ah-lines", s.fold.map((l) => `<p>${esc(l)}</p>`).join(""));
  }

  // A link to a lens: the hash's own keys kept (the toggle stays on), these set.
  function go(params) {
    const q = new URLSearchParams(String(location.hash).replace(/^#/, ""));
    for (const [k, v] of Object.entries(params)) q.set(k, v);
    location.hash = q.toString();
  }

  function onClick(ev) {
    const el = ev.target.closest?.("[data-act]");
    const act = el?.dataset.act;
    if (act === "fold") setFolded(!card.classList.contains("folded"));
    else if (act === "fiesta") {
      const f = shown.fiestas[+el.dataset.k];
      if (f?.cells?.length) flyToCells(app, f.cells, FLY_SCALE);
    } else if (act === "month") go({ lens: "fiestas_mes", mes: String(spainToday().m) });
    else if (act === "eclipse") go({ lens: "eclipses", eclipse: shown.eclipse.id });
    else if (act === "shadow") go({ lens: "eclipses", eclipse: shown.eclipse.id, eclipse_hora: shown.eclipse.moment });
  }

  // --- on and off ----------------------------------------------------------------------------------------------------
  function start() {
    if (on) return;
    on = true;
    showCard();
    render(new Date());
    offOverlay = app.registerOverlay({ id: "ahora-night", z: Z, snapshot: false, draw });
    load();
    if (canvas?.painted()) tick();
    else idle(canvas ? firstPaint : night ? raster : build);
  }
  function stop() {
    if (!on) return;
    on = false;
    clearTimeout(timer);
    timer = 0;
    offOverlay?.();
    offOverlay = null;
    card?.remove();
    card = null;
    app.requestDraw?.();
  }
  // For tests, the console and web/dev/perf/ahora.mjs: whether the toggle is on and the night built, a minute now, the
  // lines of the minute and the overlay's draw.
  app.ahora = { on: () => on, built: () => canvas?.painted() ?? false, tick: () => tick(), lines: () => lines, draw };

  // Last: a link with the toggle on starts the night right here, so everything above must exist.
  app.ui.addMapToggle({
    id: TOGGLE, label: t("ahora.toggle"), title: t("ahora.toggle.title"), icon: "🌙", default: false,
    get: () => on,
    set: (v) => (v ? start() : stop()),
  });
}
