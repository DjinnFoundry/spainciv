// «Andar en agosto», a section of the game's Camino tab (DECISIONS A224, A225, E524-E527): a stage as a strip (towns,
// mapped fountains, the August heat by stretch), a departure hour, and the walk shown town by town with two meters,
// water and heat. The hour is the only choice; «Siguiente pueblo» only reveals the next town. The stage select marks
// the stages that some hour loses, and the section opens on the credencial's next stage, or the first one after it
// that can be lost. While the section is open an overlay draws that stage's line, its
// fountains and the walker on the map: an overlay registered and removed like the route's (A147), never a static layer
// (A18, A26). The record (the latest departure that arrived, per stage) is stored under its own key, `<product>.agosto`.
// The model is agosto.js; caminoPanel.js imports this module the first time the tab renders on a site with
// peregrino.json.
import { phoneCover } from "../../app/flyToCells.js";
import { copyText } from "../../app/share.js";
import { esc } from "../../format.js";
import { canStore, loadSaved, save } from "../../gameStore.js";
import { t } from "../../i18n.js";
import * as A from "./agosto.js";

const STORE = "agosto";
const Z = 106; // over the Camino's route (z 105), under the guesses' numbered hexes (index.js MARK_Z 110)
const LINE_COLOR = "rgba(244,231,196,.9)";
const FOUNTAIN_COLOR = "#5ec8f2";
const CASING = "rgba(16,25,35,.85)";
const WALKER_COLOR = "#f2c230";
const PAD = { padRight: 150, padTop: 70 }; // css px around the stage on a desktop
const SVG_W = 480, SVG_H = 70, X0 = 8, X1 = SVG_W - 8; // the strip, in its own units
const T_MIN = 10, T_MAX = 35; // the heat meter's scale, °C
const isPhone = () => globalThis.matchMedia?.("(max-width: 700px)").matches ?? false;

const HEAT_LO = 22, HEAT_HI = 30; // the strip's colour scale, °C (the stages' range of August maxima)

/** A colour for an August maximum: pale gold at HEAT_LO to red at HEAT_HI. */
function heatColor(tmax) {
  const k = Math.max(0, Math.min(1, (tmax - HEAT_LO) / (HEAT_HI - HEAT_LO)));
  const mix = (a, b) => Math.round(a + (b - a) * k);
  return `rgb(${mix(242, 196)},${mix(211, 58)},${mix(138, 43)})`;
}

/**
 * The section's controller. ctx: {w, shown() (the Camino tab is on screen), nextIndex() (the credencial's next stage,
 * 0-based, or 0), shareUrl(hashValue)}. Returns {render(el), leave()}.
 */
export function agostoSection(app, ctx) {
  const { w } = ctx;
  let doc = null, failed = false, loading = null;
  let el = null, open = false, offOverlay = null;
  let stageIdx = null, hour = A.HOURS[1], result = null, walkedHour = null, shown = 0;
  const sunCache = new Map(), losableCache = new Map();
  const storageOk = canStore();
  const read = () => A.normalize(loadSaved(STORE), doc?.stages.map((s) => s.id));

  const stage = () => doc.stages[stageIdx];
  const sun = (s) => {
    const year = new Date().getFullYear();
    if (!sunCache.has(s.id)) sunCache.set(s.id, A.sunFor(s, year));
    return sunCache.get(s.id);
  };
  const losable = (s) => {
    if (!losableCache.has(s.id)) losableCache.set(s.id, A.losable(s, sun(s)));
    return losableCache.get(s.id);
  };
  /** The credencial's next stage, or the first from it on (wrapping) that some departure hour loses. */
  const firstStage = () => {
    const n = doc.stages.length, from = Math.min(n - 1, Math.max(0, ctx.nextIndex()));
    for (let k = 0; k < n; k++) if (losable(doc.stages[(from + k) % n])) return (from + k) % n;
    return from;
  };

  // --- the walk -----------------------------------------------------------------------------------------------------
  /** The walk's events that reveal a step: each town, the end, or where the water ran out. */
  const steps = () => (result ? result.events.filter((e) => e.kind !== "start" && e.kind !== "fountain") : []);
  const finished = () => !!result && shown >= steps().length;
  /** The event on screen: the last step revealed, or the start. */
  const current = () => (result ? (steps()[shown - 1] ?? result.events[0]) : null);

  // --- the map ------------------------------------------------------------------------------------------------------
  /** The walker's km: the event on screen, or the start before setting off. */
  const walkerKm = () => current()?.km ?? 0;
  const pointAt = (s, km) => A.trackPoint(s.track, doc.track_km, s.km, km);
  const overlay = {
    id: "game-agosto", z: Z,
    draw(g, cam) {
      if (!ctx.shown() || !open || !doc || stageIdx == null) return;
      const s = stage(), px = 1 / cam.scale;
      g.save();
      g.lineJoin = g.lineCap = "round";
      g.beginPath();
      s.track.forEach(([x, y], k) => g[k ? "lineTo" : "moveTo"](x, y));
      g.strokeStyle = CASING;
      g.lineWidth = 4 * px;
      g.stroke();
      g.strokeStyle = LINE_COLOR;
      g.lineWidth = 2 * px;
      g.stroke();
      g.fillStyle = FOUNTAIN_COLOR;
      g.strokeStyle = CASING;
      g.lineWidth = 1 * px;
      for (const f of s.fountains) {
        g.beginPath();
        g.arc(f.x, f.y, 2.6 * px, 0, 2 * Math.PI);
        g.fill();
        g.stroke();
      }
      const [x, y] = pointAt(s, walkerKm());
      g.beginPath();
      g.arc(x, y, 6 * px, 0, 2 * Math.PI);
      g.fillStyle = WALKER_COLOR;
      g.fill();
      g.lineWidth = 2 * px;
      g.stroke();
      g.restore();
    },
  };

  function frameStage() {
    const xs = stage().track.map((p) => p[0]), ys = stage().track.map((p) => p[1]);
    app.fitBounds(Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), isPhone() ? phoneCover(app) : PAD);
  }

  function setOpen(now) {
    if (now === open) return;
    open = now;
    if (open) {
      offOverlay ||= app.registerOverlay(overlay);
      if (doc) frameStage();
    } else {
      offOverlay?.();
      offOverlay = null;
    }
    app.requestDraw();
  }

  /** Reveals the next step; the record is saved when the last one shows. */
  function reveal() {
    shown += 1;
    if (finished() && storageOk) save(A.record(read(), stage().id, walkedHour, result.outcome), STORE);
    app.requestDraw();
  }

  function reset() {
    result = null;
    walkedHour = null;
    shown = 0;
  }

  // --- the dock -----------------------------------------------------------------------------------------------------
  const para = (text, cls = "") => (text ? `<p${cls ? ` class="${cls}"` : ""}>${esc(text)}</p>` : "");

  function strip(s) {
    const x = (km) => X0 + ((X1 - X0) * km) / s.km;
    const heat = s.heat.map((h, k) => {
      const end = s.heat[k + 1]?.km ?? s.km;
      return `<rect x="${x(h.km).toFixed(1)}" y="50" width="${Math.max(0.5, x(end) - x(h.km)).toFixed(1)}" height="12" fill="${heatColor(h.tmax)}"><title>${esc(t("game.agosto.stripHeat", { tmax: A.exact(h.tmax, 1) }))}</title></rect>`;
    }).join("");
    const towns = s.towns.map((tw) => `<g><line x1="${x(tw.km).toFixed(1)}" x2="${x(tw.km).toFixed(1)}" y1="20" y2="42" class="gm-agosto-town"/><title>${esc(t("game.agosto.stripTown", { name: tw.name, km: A.exact(tw.km) }))}</title></g>`).join("");
    const drops = s.fountains.map((f) => `<path d="M${x(f.km).toFixed(1)} 23 q-4 6 0 9 q4 -3 0 -9z" class="gm-agosto-drop"><title>${esc(t("game.agosto.stripFountain", { km: A.exact(f.km) }))}</title></path>`).join("");
    const walker = result ? `<circle cx="${x(walkerKm()).toFixed(1)}" cy="31" r="6" class="gm-agosto-walker"/>` : "";
    return `<svg class="gm-agosto-strip" viewBox="0 0 ${SVG_W} ${SVG_H}" role="img" aria-label="${esc(t("game.agosto.strip", { from: s.from, to: s.to }))}">
      <line x1="${X0}" x2="${X1}" y1="31" y2="31" class="gm-agosto-axis"/>${heat}${towns}${drops}${walker}
      <text x="${X0}" y="13" class="gm-agosto-label">${esc(s.from)}</text>
      <text x="${X1}" y="13" text-anchor="end" class="gm-agosto-label">${esc(s.to)}</text></svg>
      ${para(t("game.agosto.stripCaption", { lo: HEAT_LO, hi: HEAT_HI }), "muted gm-agosto-caption")}
      ${s.towns.length > 1 ? para(t("game.agosto.stripTowns", { list: s.towns.slice(0, -1).map((x) => x.name).join(", ") }), "muted gm-agosto-caption") : ""}`;
  }

  function meters(e) {
    const water = Math.max(0, Math.floor(e.water * 100 + 1e-6) / 100), pctW = (100 * water) / A.BOTTLE_L;
    const pos = (v) => (100 * (Math.max(T_MIN, Math.min(T_MAX, v)) - T_MIN)) / (T_MAX - T_MIN);
    const marks = A.BANDS.slice(0, -1).map((b) => `<span class="gm-agosto-mark" style="left:${pos(b.below).toFixed(1)}%"></span>`).join("");
    return `<div class="gm-agosto-meters">
      <div class="gm-agosto-meter"><span class="gm-agosto-mlabel">${esc(t("game.agosto.waterLabel"))}</span>
        <span class="gm-agosto-bar"><span class="gm-agosto-fill gm-agosto-water" style="width:${pctW.toFixed(1)}%"></span></span>
        <span class="gm-agosto-val">${esc(t("game.agosto.litres", { l: A.exact(water, 2) }))}</span></div>
      <div class="gm-agosto-meter" title="${esc(t("game.agosto.heatMarks"))}"><span class="gm-agosto-mlabel">${esc(t("game.agosto.heatLabel"))}</span>
        <span class="gm-agosto-bar"><span class="gm-agosto-fill gm-agosto-hot" style="width:${pos(e.temp).toFixed(1)}%"></span>${marks}</span>
        <span class="gm-agosto-val">${esc(t("game.agosto.degrees", { t: A.exact(e.temp, 1) }))}</span></div></div>`;
  }

  function fold(s) {
    const lines = A.foldLines(doc, s, sun(s));
    const a = doc.attribution, link = (href, text) => `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(text)}</a>`;
    return `<details class="gm-camino-how gm-agosto-fold"><summary>${esc(t("game.agosto.fold"))}</summary>
      ${lines.map((x) => para(x)).join("")}
      <p>${link(t("game.agosto.fold.nioshUrl"), t("game.agosto.fold.nioshLink"))} ·
        ${link("https://doi.org/10.1016/0002-1571(81)90105-9", t("game.agosto.fold.parton"))}</p>
      <p class="muted">${link(a.osm_url, a.openstreetmap)} · ${esc(a.aemet)} · ${esc(t("game.agosto.fold.credits"))} ${link(a.feaacs_url, a.feaacs)}</p></details>`;
  }

  function townBlock(s, e) {
    const say = A.townSentences(s, e);
    return `${meters(e)}<p class="gm-agosto-say">${[say.hour, say.heat, say.water, say.fountain].map(esc).join(" ")}</p>`;
  }

  /** The towns already passed, one line each, above the one on screen. */
  function timeline(s) {
    const past = steps().slice(0, Math.max(0, shown - 1)).filter((e) => e.kind === "town");
    return past.length ? `<ol class="gm-agosto-timeline">${past.map((e) => `<li>${esc(A.townSentences(s, e).hour)}</li>`).join("")}</ol>` : "";
  }

  function body() {
    if (failed) return para(t("game.agosto.unavailable"), "muted");
    if (!doc) return para(t("game.agosto.loading"), "muted");
    const s = stage(), saved = read()[s.id];
    const option = (x) => t(losable(x) ? "game.agosto.stageLosable" : "game.agosto.stageOption", { n: x.n, from: x.from, to: x.to });
    const stageSel = `<label class="gm-agosto-field"><span>${esc(t("game.agosto.stage"))}</span>
      <select class="gm-agosto-stage">${doc.stages.map((x, k) => `<option value="${k}"${k === stageIdx ? " selected" : ""}>${esc(option(x))}</option>`).join("")}</select></label>`;
    const hourSel = `<label class="gm-agosto-field"><span>${esc(t("game.agosto.depart"))}</span>
      <select class="gm-agosto-hour">${A.HOURS.map((h) => `<option value="${h}"${h === hour ? " selected" : ""}>${esc(t("game.agosto.hourOption", { h }))}</option>`).join("")}</select></label>`;
    let walkHtml = "";
    if (!result) {
      walkHtml = `<div class="gm-agosto-pick">${hourSel}<button type="button" class="btn gm-agosto-go">${esc(t("game.agosto.go"))}</button></div>`;
    } else if (!finished()) {
      walkHtml = timeline(s) + townBlock(s, current()) + `<div class="gm-buttons">
        <button type="button" class="btn gm-agosto-next">${esc(t("game.agosto.next"))}</button></div>`;
    } else {
      const best = saved ?? null, say = A.sentences(s, result, best, best == null ? null : A.latestHour(s, sun(s)));
      walkHtml = `${timeline(s)}${meters(current())}<section class="gm-end">${para(say.verdict, "gm-verdict")}${para(say.best)}${para(say.latest)}</section>
        <div class="gm-buttons"><button type="button" class="btn gm-agosto-again">${esc(t("game.agosto.again"))}</button>
          <button type="button" class="btn gm-agosto-copy">${esc(t("game.agosto.copy"))}</button>
          ${typeof navigator.share === "function" ? `<button type="button" class="btn gm-agosto-native">${esc(t("game.share"))}</button>` : ""}</div>`;
    }
    return `${para(t("game.agosto.intro"))}${stageSel}${strip(s)}${walkHtml}
      ${storageOk ? "" : para(t("game.agosto.noStorage"), "muted gm-camino-note")}
      ${para(t("game.agosto.fixed", { m: A.bufferMetres(doc) }), "muted gm-agosto-fixed")}${fold(s)}`;
  }

  function load() {
    loading ||= app.loadData("peregrino").then((d) => {
      if (!d) throw new Error("peregrino.json: not on this map");
      doc = d;
      stageIdx ??= firstStage();
      if (open) frameStage();
      render();
      app.requestDraw();
    }).catch((err) => {
      console.warn(err);
      failed = true;
      render();
    });
  }

  function render(into = el) {
    el = into;
    if (!el) return;
    if (!doc && !failed) load();
    if (open) offOverlay ||= app.registerOverlay(overlay); // back on the tab with the section open (leave() kept `open`)
    el.innerHTML = `<details class="gm-agosto"${open ? " open" : ""}><summary class="gm-sub">${esc(t("game.agosto.title"))}
      <span class="gm-agosto-teaser">${esc(t("game.agosto.teaser"))}</span></summary>
      <div class="gm-agosto-body">${body()}</div></details>`;
    const details = el.querySelector(".gm-agosto");
    details.addEventListener("toggle", () => setOpen(details.open));
    const on = (sel, fn) => {
      const b = el.querySelector(sel);
      if (b) b.onclick = fn;
    };
    const stageSel = el.querySelector(".gm-agosto-stage");
    if (stageSel) stageSel.onchange = () => {
      stageIdx = Number(stageSel.value);
      reset();
      frameStage();
      render();
      app.requestDraw();
    };
    const hourSel = el.querySelector(".gm-agosto-hour");
    if (hourSel) hourSel.onchange = () => (hour = Number(hourSel.value));
    on(".gm-agosto-go", () => {
      walkedHour = hour;
      result = A.walk(stage(), walkedHour, sun(stage()));
      shown = 0;
      reveal();
      render();
    });
    on(".gm-agosto-next", () => {
      reveal();
      render();
    });
    on(".gm-agosto-again", () => {
      reset();
      render();
    });
    const text = () => A.shareText(stage(), walkedHour, result, ctx.shareUrl("camino"));
    on(".gm-agosto-copy", async () => app.ui.toast(t((await copyText(text())) ? "game.agosto.copied" : "game.copyFailed")));
    on(".gm-agosto-native", () => navigator.share({ text: text() }).catch(() => {}));
  }

  return {
    render,
    /** The Camino tab is left or the game closed: the overlay goes; the section keeps its stage, its walk and whether
     *  it is open, and the next render puts the overlay back if it is. */
    leave() {
      el = null;
      offOverlay?.();
      offOverlay = null;
    },
  };
}
