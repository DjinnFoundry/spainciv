// Spain's big wildfires day by day as the VIIRS satellites saw them, on a map whose data has incendios_dia.json
// (Spain; DECISIONS E275-E278, A94).
//
//   lens "incendios_dia" in the hazards group, after the wildfires lens: each hex with a detection of a big fire takes
//     the day of that fire (1 = its first) on which the satellite first saw fire there; the picked fire's hexes first
//     seen after the day on screen are empty. Its tooltip names the fire, that day and the hex's detections
//   overlay (world space, under the city banners, only with the lens): the picked fire's EFFIS perimeter, dashed, and
//     each detection up to the day on screen as a square of the 375 m pixel (at least MIN_PX), coloured by its day;
//     the day's own squares have a light edge. Culled to the view; not part of the cached map (A18, A26)
//   mode "incendios" (app/lensPanel.js): the day slider, ◀ ▶ and play (one day a step, PLAY_MS, ../week.js's
//     weekPlayer), the day's line and passes, the detections per day, EFFIS's dates, the list of fires (a click flies
//     there), the rules and the credit
//   URL hash: #lens=incendios_dia&incendio=203513&incendio_dia=2022-06-17; the largest fire and its last day are left
//     out ("dia" is the sun lens's key)
// incendios_dia.json loads the first time the lens opens. A day or fire switch replaces the lens's `values` and repaints
// with refreshLens() only. The rules live in model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import { css, parseHex, rampColor } from "../../color.js";
import { syncPlayButton, weekPainter, weekPlayer } from "../week.js";
import * as M from "./model.js";

const FILE = "incendios_dia";
const MODE = "incendios";
const LENS_ID = "incendios_dia";
const KEYS = { fire: "incendio", day: "incendio_dia" };
const PLAY_MS = 900;
const PIXEL_KM = 0.375; // VIIRS I-band pixel at nadir
// The camera stops at 6 css px per km (camera.js maxScale), where a 375 m pixel is 2.25 px: a square is drawn at
// least MIN_PX wide so it can be seen, a little larger than its pixel at the closest zoom.
const MIN_PX = 3;
const Z = 30; // world-space overlays under 100 are drawn before the city banners
// Pale yellow for the first day to dark red for the last: lightness falls all the way (CIELAB L* 92, 78, 62, 45, 28).
const RAMP = ["#fff1a8", "#fdc35a", "#ef8636", "#c94a26", "#7d1f17"];
const STOPS = RAMP.map(parseHex);
const CHART = { w: 328, h: 90, top: 6, bottom: 16, left: 30, right: 4 };

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const n = app.w.grid.size;
  const anchor = app.lensById.get("wildfires");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "hazards", name: t("incendios.lens"), emoji: "🛰️",
    format: "int", scale: "linear", domain: [1, 2], bounded: true, source: "nasa_firms_viirs", touch_details: true,
    description: t("incendios.desc"), ramp: RAMP, values: new Array(n).fill(null), null_label: t("incendios.loading"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let doc = null, byCell = null, colors = null; // the file; cell → fires; day colours of the picked fire
  let state = null; // {pick, day} on screen
  let wanted = {}; // what a link named before the data arrived
  let token = 0, el = {};
  let rings = null, days = null; // the picked fire's perimeter (Path2D) and each point's day

  const fire = () => doc.fires[state.pick];
  const monthYear = (f) => {
    const { year, month } = M.fireLabel(f);
    return new Intl.DateTimeFormat(country().locale, { month: "long", year: "numeric", timeZone: "UTC" })
      .format(new Date(Date.UTC(year, month - 1, 1)));
  };
  const points = (v) => t(v === 1 ? "incendios.point1" : "incendios.points", { n: int(v) });
  const color = (k) => css(rampColor(STOPS, k / (doc.domain[1] - 1))); // day k is the value k + 1 of [1, D]

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    const ks = doc && state && byCell.get(i);
    if (!ks) return null;
    const k = ks.includes(state.pick) ? state.pick : ks[0];
    const f = doc.fires[k], c = M.cellIn(f, i);
    const later = k === state.pick && c.first > state.day;
    return t(later ? "incendios.tip.later" : "incendios.tip", { name: f.name, when: monthYear(f), day: c.first + 1,
      date: M.dmy(f.days[c.first]), points: points(c.count) });
  };

  function paint() {
    Object.assign(lens, {
      values: M.hexValues(doc, n, state.pick, state.day), domain: doc.domain, note: doc.rules.point,
      null_label: t("incendios.none"), heading: t("incendios.heading", { name: lens.name }),
    });
    if (ours()) app.refreshLens();
    else app.requestDraw();
  }
  const painter = weekPainter(paint);

  // --- the overlay -------------------------------------------------------------------------------------------------
  function pickGeometry() {
    const f = fire();
    days = M.pointDays(f);
    colors = f.days.map((_, k) => color(k));
    rings = typeof Path2D === "function" ? new Path2D() : null;
    if (rings) for (const r of f.rings) {
      rings.moveTo(r[0], r[1]);
      for (let j = 2; j < r.length; j += 2) rings.lineTo(r[j], r[j + 1]);
      rings.closePath();
    }
  }
  app.registerOverlay({
    id: "incendios-dia", z: Z, space: "world",
    draw(ctx, cam) {
      if (!ours() || !doc || !state || !rings) return;
      const f = fire(), s = cam.scale;
      const hw = cam.w / 2 / s, hh = cam.h / 2 / s, side = Math.max(PIXEL_KM, MIN_PX / s), half = side / 2;
      const x0 = (cam.x - hw - side) * 10, x1 = (cam.x + hw + side) * 10, y0 = (cam.y - hh - side) * 10, y1 = (cam.y + hh + side) * 10;
      ctx.lineWidth = 1.4 / s;
      ctx.setLineDash([5 / s, 4 / s]);
      ctx.strokeStyle = "rgba(10,10,10,.55)";
      ctx.stroke(rings);
      ctx.lineWidth = 0.8 / s;
      ctx.strokeStyle = "rgba(245,240,225,.9)";
      ctx.stroke(rings);
      ctx.setLineDash([]);
      const { start, end } = M.pointsUpTo(f, state.day);
      // A dark backing first, so the pale first days stand out from the hexes under them (painted on the same ramp).
      const pad = 0.75 / s;
      ctx.fillStyle = "rgba(20,12,8,.75)";
      for (let j = 0; j < end; j++) {
        const x = f.x[j], y = f.y[j];
        if (x < x0 || x > x1 || y < y0 || y > y1) continue;
        ctx.fillRect(x / 10 - half - pad, y / 10 - half - pad, side + 2 * pad, side + 2 * pad);
      }
      let last = -1;
      for (let j = 0; j < end; j++) {
        const x = f.x[j], y = f.y[j];
        if (x < x0 || x > x1 || y < y0 || y > y1) continue;
        if (days[j] !== last) ctx.fillStyle = colors[(last = days[j])];
        ctx.fillRect(x / 10 - half, y / 10 - half, side, side);
      }
      // The day's own squares: a light frame over the backing, around the square.
      ctx.lineWidth = pad;
      ctx.strokeStyle = "rgba(255,252,240,.95)";
      for (let j = start; j < end; j++) {
        const x = f.x[j], y = f.y[j];
        if (x < x0 || x > x1 || y < y0 || y > y1) continue;
        ctx.strokeRect(x / 10 - half - pad / 2, y / 10 - half - pad / 2, side + pad, side + pad);
      }
    },
  });

  // --- choosing a fire and a day -----------------------------------------------------------------------------------
  function choose(next, { keepPlay = false, hash = true, final = true } = {}) {
    if (!doc) return;
    if (!keepPlay) player.stop();
    const pick = next.pick ?? state.pick;
    const f = doc.fires[pick];
    if (!f) return;
    const day = Math.max(0, Math.min(f.days.length - 1, next.day ?? (pick !== state.pick ? f.days.length - 1 : state.day)));
    const fireChanged = pick !== state.pick;
    state = { pick, day };
    if (fireChanged) {
      pickGeometry();
      build();
    }
    render();
    painter.schedule(final);
    if (hash) app.hash.update();
  }

  function fly() {
    const [x0, y0, x1, y1] = fire().bbox;
    app.fitBounds(x0, y0, x1, y1);
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("incendios.panel"), t("incendios.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("incendios.panel"),
    open(dock) {
      message(dock, "incendios.loading");
      load(++token);
    },
    close() {
      token++;
      player.stop();
      painter.cancel();
      el = {};
      wanted = {};
      app.requestDraw();
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.fires?.length) return message(panel.dock, "incendios.loadError");
    if (!doc) {
      doc = data;
      byCell = M.cellFires(doc);
    }
    const pick = wanted.fire != null ? M.parseFire(wanted.fire, doc) ?? 0 : 0;
    const f = doc.fires[pick];
    const day = wanted.day != null ? M.parseDay(wanted.day, f) ?? f.days.length - 1 : f.days.length - 1;
    state = { pick, day };
    wanted = {};
    pickGeometry();
    build();
    render();
    painter.now();
    app.hash.update();
  }

  // A key of a link opens the panel unless the link names another lens. The day is read in the link's fire (the
  // largest when the link names none), so the order the keys arrive in does not matter.
  const fromLink = () => {
    const l = app.hash.value("lens");
    if (l != null && l !== LENS_ID) return false;
    if (app.mode !== MODE) app.setMode(MODE);
    return true;
  };
  const linkedFire = () => M.parseFire(app.hash.value(KEYS.fire), doc) ?? 0;
  app.hash.register(KEYS.fire, {
    get: () => (!panel.dock ? null : doc && state ? M.hashOf(doc, state.pick, state.day).fire : wanted.fire ?? null),
    set(v) {
      if (!doc) {
        if (v != null && /^\d+$/.test(v) && fromLink()) wanted.fire = v;
        return;
      }
      if (!fromLink()) return;
      const k = v == null ? 0 : M.parseFire(v, doc);
      if (k == null) {
        if (state?.pick !== 0) choose({ pick: 0 }, { hash: false });
        return app.hash.update(); // an id the file does not have: the largest fire, and the link says so
      }
      if (state && state.pick !== k) choose({ pick: k }, { hash: false });
    },
  });
  app.hash.register(KEYS.day, {
    get: () => (!panel.dock ? null : doc && state ? M.hashOf(doc, state.pick, state.day).day : wanted.day ?? null),
    set(v) {
      if (!doc) {
        if (v != null && /^\d{4}-\d{2}-\d{2}$/.test(v) && fromLink()) wanted.day = v;
        return;
      }
      if (!state || !fromLink()) return;
      const k = linkedFire(), f = doc.fires[k];
      const d = v == null ? f.days.length - 1 : M.parseDay(v, f);
      if (d == null) return app.hash.update();
      if (k !== state.pick || d !== state.day) choose({ pick: k, day: d }, { hash: false });
    },
  });

  // --- play: one day a step, from the day after this one to the last (from day 1 at the end) ---------------------
  const player = weekPlayer({ ms: PLAY_MS, step: (d) => choose({ day: d }, { keepPlay: true, hash: false }),
    sync: (on) => {
      syncPlayButton(panel.dock, on, { play: t("incendios.play"), stop: t("incendios.stop") });
      if (!on && doc && state) app.hash.update();
    } });
  function start() {
    if (!doc || !state) return;
    const order = M.playOrder(fire(), state.day);
    player.start({ next: () => order.shift() ?? null, last: () => !order.length });
  }

  function build() {
    const dock = panel.dock;
    if (!dock || !doc || !state) return;
    const f = fire();
    const list = doc.fires.map((g, k) => `<li><button type="button" class="wk-row" data-fire="${k}" aria-pressed="${k === state.pick}"
      title="${esc(t("incendios.flyTo"))}"><span class="wk-name">${esc(g.name)}</span><span class="wk-val">${esc(t("incendios.area", { ha: int(g.area_ha) }))}</span>
      <span class="wk-amt muted">${esc(monthYear(g))} · ${esc(points(g.x.length))}</span></button></li>`).join("");
    dock.innerHTML = `
      <div class="wk-top">${panelHead(f.name, t("incendios.close"))}
      <p class="wk-sub muted" data-when></p>
      <input type="range" class="wk-slider" min="0" max="${f.days.length - 1}" step="1" aria-label="${esc(t("incendios.slider"))}">
      <div class="wk-steps av-ctl">
        <button type="button" class="icon-btn" data-step="-1" aria-label="${esc(t("incendios.prev"))}" title="${esc(t("incendios.prev"))}">◀</button>
        <button type="button" class="icon-btn" data-step="1" aria-label="${esc(t("incendios.next"))}" title="${esc(t("incendios.next"))}">▶</button>
        <button type="button" class="wk-btn" data-play aria-pressed="false" title="${esc(t("incendios.playTitle"))}"></button>
        <button type="button" class="wk-btn" data-fly>${esc(t("incendios.fly"))}</button>
      </div></div>
      ${panelKey()}
      <p class="wk-big" data-dayline></p>
      <ul class="wk-list ic-passes" data-passes></ul>
      <figure class="wk-chart">${chartSvg(f)}<figcaption class="muted">${esc(t("incendios.chart"))}</figcaption></figure>
      <p class="wk-note muted" data-effis></p>
      <h3 class="wk-h3">${esc(t("incendios.fires", { ha: int(doc.min_ha) }))}</h3>
      <ol class="wk-list" data-fires>${list}</ol>
      ${doc.unseen.length ? `<p class="wk-note muted">${esc(t("incendios.unseen", { names: doc.unseen.map((u) => u.name).join(", ") }))}</p>` : ""}
      <h3 class="wk-h3">${esc(t("incendios.rules"))}</h3>
      <p class="wk-note muted" data-rules></p>
      <p class="wk-note muted" data-credit></p>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), when: q("[data-when]"), slider: q(".wk-slider"), dayline: q("[data-dayline]"),
      passes: q("[data-passes]"), effis: q("[data-effis]"), rules: q("[data-rules]"), credit: q("[data-credit]") };
    el.slider.oninput = () => choose({ day: +el.slider.value }, { final: false, hash: false });
    el.slider.onchange = () => choose({ day: +el.slider.value });
    dock.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => choose({ day: state.day + +b.dataset.step })));
    q("[data-play]").onclick = () => (player.on ? player.stop() : start());
    q("[data-fly]").onclick = fly;
    q("[data-fires]").onclick = (e) => {
      const b = e.target.closest?.("[data-fire]");
      if (!b) return;
      choose({ pick: +b.dataset.fire });
      fly();
    };
    const svg = q(".wk-chart svg");
    svg.onclick = (e) => {
      const box = svg.getBoundingClientRect();
      const x = ((e.clientX - box.left) / box.width) * CHART.w;
      choose({ day: Math.floor(((x - CHART.left) / (CHART.w - CHART.left - CHART.right)) * fire().days.length) });
    };
    el.rules.textContent = ["point", "perimeter", "window", "days", "passes", "select", "merge"].map((k) => doc.rules[k]).join(" ");
    el.credit.textContent = doc.rules.credit;
    syncPlayButton(dock, player.on, { play: t("incendios.play"), stop: t("incendios.stop") });
  }

  function chartSvg(f) {
    const per = M.perDay(f), top = Math.max(1, ...per), w = (CHART.w - CHART.left - CHART.right) / per.length;
    const y = (v) => CHART.top + (1 - v / top) * (CHART.h - CHART.top - CHART.bottom);
    const bars = per.map((v, k) => `<rect data-bar="${k}" x="${(CHART.left + k * w + 1).toFixed(1)}" y="${y(v).toFixed(1)}"
      width="${Math.max(1, w - 2).toFixed(1)}" height="${(y(0) - y(v)).toFixed(1)}" fill="${color(k)}"/>`).join("");
    const ticks = per.map((_, k) => (k === 0 || k === per.length - 1 || (k + 1) % 5 === 0
      ? `<text class="wk-axis" x="${(CHART.left + (k + 0.5) * w).toFixed(1)}" y="${CHART.h - 4}" text-anchor="middle">${k + 1}</text>` : "")).join("");
    return `<svg viewBox="0 0 ${CHART.w} ${CHART.h}" role="img" aria-label="${esc(t("incendios.chart"))}">
      <line class="wk-grid" x1="${CHART.left}" x2="${CHART.w - CHART.right}" y1="${y(top)}" y2="${y(top)}"/>
      <text class="wk-axis" x="${CHART.left - 4}" y="${y(top) + 3}" text-anchor="end">${esc(int(top))}</text>
      <text class="wk-axis" x="${CHART.left - 4}" y="${y(0) + 3}" text-anchor="end">0</text>${bars}${ticks}
      <rect class="ic-cursor" data-cursor y="${CHART.top - 2}" height="${CHART.h - CHART.top - CHART.bottom + 4}" width="${w.toFixed(1)}"/></svg>`;
  }

  function render() {
    if (!doc || !state || !el.slider) return;
    const f = fire(), { day } = state, s = M.dayStats(f, day);
    const date = M.dmy(f.days[day]);
    el.title.textContent = f.name;
    el.when.textContent = t("incendios.when", { when: monthYear(f), ha: int(f.area_ha) });
    el.slider.value = String(day);
    el.slider.setAttribute("aria-valuetext", t("incendios.dayOf", { date, day: day + 1, of: f.days.length }));
    panel.dock.querySelector('[data-step="-1"]').disabled = day <= 0;
    panel.dock.querySelector('[data-step="1"]').disabled = day >= f.days.length - 1;
    el.dayline.innerHTML = `<b>${esc(date)}</b> ${esc(t("incendios.dayline", { day: day + 1, of: f.days.length,
      points: points(s.count), passes: t(s.passes.length === 1 ? "incendios.pass1" : "incendios.passes", { n: int(s.passes.length) }),
      cumulative: int(s.cumulative) }))}`;
    el.passes.innerHTML = s.passes.length ? s.passes.map((p) => `<li class="wk-amt">${esc(t("incendios.pass", {
      sat: doc.satellites[p.sat] ?? p.sat, time: p.time, points: points(p.n), frp: int(p.frp) }))}</li>`).join("")
      : `<li class="wk-amt muted">${esc(t("incendios.noPasses"))}</li>`;
    const w = (CHART.w - CHART.left - CHART.right) / f.days.length;
    panel.dock.querySelector("[data-cursor]")?.setAttribute("x", (CHART.left + day * w).toFixed(1));
    el.effis.textContent = t("incendios.effis", { start: M.dmy(f.effis_start), end: M.dmy(f.effis_end), ha: int(f.area_ha) });
    panel.dock.querySelectorAll("[data-fire]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.fire === state.pick)));
    if (ours()) panel.updateKey(lens, t("incendios.key", { name: f.name }));
  }
}
