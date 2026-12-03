// The "Camino" tab of the game dock: the Camino Francés stage by stage (DECISIONS A146, A147, E405-E408). Before
// setting off, the rules and a button; on the way, the next stage with its «Ver la etapa» flight and its «Ficha», the
// km and days left, the credencial and its share buttons and card; at the end, the arrival and whether it was in time
// for the Holy Year. While the tab shows, an overlay draws the route on the map: stamped stages filled, the next one
// outlined, the rest as a thin line through the hex centres. It is an overlay, never a static layer (A18, A26).
// The model is camino.js; ext/game/index.js imports this module the first time the tab opens.
import { country } from "../../app/country.js";
import { FLY_SCALE, flyToCells, phoneCover } from "../../app/flyToCells.js";
import { SANS, SERIF, copyText, fit, siteLabel } from "../../app/share.js";
import { esc } from "../../format.js";
import { t } from "../../i18n.js";
import { hexPath } from "../../render/map.js";
import * as C from "./camino.js";
import { CARD_H, CARD_W } from "./card.js";

const ROUTE_Z = 105; // over the city banners (z 100), under the guesses' numbered hexes (index.js MARK_Z 110)
const ROUTE_COLOR = "#f2c230"; // the Camino's yellow arrows
const NEXT_COLOR = "#f4e7c4";
const INK = "#7a2331"; // the stamps' ink on the card
const PAPER = ["#f3e9d2", "#e6d6b2"];
const isPhone = () => globalThis.matchMedia?.("(max-width: 700px)").matches ?? false;

/**
 * The tab's controller. ctx: {w, shown() (the tab is on screen), state() (the pilgrimage as stored now, normalized),
 * day() (today's puzzle day), begin() (set off, or start another), storageOk(), shareUrl(hashValue), downloadCard(button,
 * draw, fileName)}. Registers its map overlay once. Returns {render(el), leave()}.
 */
export function caminoTab(app, doc, ctx) {
  const { w } = ctx;
  const provinceName = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  let el = null, mark = null;
  let state = ctx.state(); // the pilgrimage as last read, for the overlay (read again on every render, not every frame)

  // --- the map ------------------------------------------------------------------------------------------------------
  const route = doc.stages.flatMap((s) => s.cells).filter((c, k, a) => !k || a[k - 1] !== c);
  app.registerOverlay({
    id: "game-camino", z: ROUTE_Z,
    draw(g, cam) {
      if (!ctx.shown()) return;
      const p = C.progress(doc, state), s = cam.scale;
      g.save();
      g.beginPath();
      route.forEach((c, k) => g[k ? "lineTo" : "moveTo"](w.grid.cx(c), w.grid.cy(c)));
      g.strokeStyle = ROUTE_COLOR;
      g.globalAlpha = 0.85;
      g.lineWidth = 2 / s;
      g.setLineDash([6 / s, 4 / s]);
      g.lineJoin = "round";
      g.stroke();
      g.setLineDash([]);
      g.globalAlpha = 0.55;
      g.fillStyle = ROUTE_COLOR;
      for (const c of new Set(doc.stages.slice(0, p.stage).flatMap((x) => x.cells))) {
        hexPath(g, w.grid, c, 0.92);
        g.fill();
      }
      g.globalAlpha = 1;
      if (p.next) {
        g.strokeStyle = NEXT_COLOR;
        g.lineWidth = 2.5 / s;
        for (const c of p.next.cells) {
          hexPath(g, w.grid, c, 0.92);
          g.stroke();
        }
      }
      g.restore();
    },
  });

  function flyTo(stage) {
    mark = flyToCells(app, stage.cells, FLY_SCALE, isPhone() ? phoneCover(app) : {});
  }

  // --- the dock -----------------------------------------------------------------------------------------------------
  const dateText = (day) => {
    const { y, m, d } = C.dateOf(day);
    return new Date(Date.UTC(y, m, d)).toLocaleDateString(country().locale, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  };
  const para = (text, cls = "") => (text ? `<p${cls ? ` class="${cls}"` : ""}>${esc(text)}</p>` : "");

  function credencial(state) {
    const boxes = doc.stages.map((s, k) => {
      const day = state.stamps[k];
      if (day == null) return `<li class="gm-camino-box" aria-label="${esc(t("game.camino.unstamped", { n: s.n }))}"><span class="gm-camino-n">${s.n}</span></li>`;
      const province = provinceName.get(s.province) || "";
      return `<li class="gm-camino-box stamped" aria-label="${esc(t("game.camino.stamp", { n: s.n, to: s.to, province, date: dateText(day) }))}">
        <span class="gm-camino-n">${s.n}</span><b>${esc(s.to)}</b><span>${esc(province)}</span><span class="muted">${esc(dateText(day))}</span></li>`;
    }).join("");
    return `<h3 class="gm-sub">${esc(t("game.camino.credencial"))}</h3>
      <ol class="gm-camino-grid" aria-label="${esc(t("game.camino.credencialLabel", { n: state.stamps.length, total: doc.stages.length }))}">${boxes}</ol>`;
  }

  function ficha(s) {
    const km = s.km.toLocaleString(country().locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const parts = [t("game.camino.ficha.km", { km }), t("game.camino.ficha.id", { id: s.id }), t("game.camino.ficha.hexes", { n: s.cells.length })];
    const notes = [s.n === 1 ? t("game.camino.ficha.france") : null,
      s.line_km != null ? t("game.camino.ficha.retraced", { km: s.line_km.toLocaleString(country().locale) }) : null];
    return `<details class="gm-camino-ficha"><summary>${esc(t("game.camino.ficha"))}</summary>
      <p>${parts.map(esc).join(" · ")}${s.url ? ` · <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(t("game.camino.ficha.page"))}</a>` : ""}</p>
      ${notes.map((n) => para(n, "muted")).join("")}</details>`;
  }

  function how(lines) {
    return `<details class="gm-camino-how"><summary>${esc(t("game.camino.how"))}</summary>
      ${lines.map((x) => para(x)).join("")}
      <p><a href="${esc(doc.holy_year_source)}" target="_blank" rel="noopener">${esc(t("game.camino.how.holySource"))}</a></p>
      <p class="muted"><a href="${esc(doc.attribution_url)}" target="_blank" rel="noopener">${esc(doc.attribution)}</a></p></details>`;
  }

  const text = (state) => C.shareText(doc, state, ctx.shareUrl("camino"));

  function render(into = el) {
    el = into;
    if (!el) return;
    state = ctx.state();
    const p = C.progress(doc, state), say = C.sentences(doc, state, ctx.day());
    const storage = ctx.storageOk() ? "" : para(t("game.camino.noStorage"), "muted gm-camino-note");
    const startBtn = (key) => `<div class="gm-buttons"><button type="button" class="btn gm-camino-start">${esc(t(key))}</button></div>`;
    let body;
    if (state.start == null) {
      const first = doc.stages[0];
      body = `${say.intro.map((x) => para(x)).join("")}
        ${ctx.storageOk() ? startBtn("game.camino.start") : storage}
        <p class="gm-camino-next">${esc(say.next)}</p>
        <div class="gm-buttons"><button type="button" class="btn gm-camino-see" data-n="${first.n}">${esc(t("game.camino.see"))}</button></div>
        ${ficha(first)}`;
    } else {
      const head = `<h3 class="gm-sub">${esc(t("game.camino.heading", { route: doc.route.name, n: p.stage, total: doc.stages.length }))}</h3>`;
      const trips = state.trips.length ? para(t("game.camino.trips", { n: state.trips.length }), "muted") : "";
      body = head + storage + (p.next
        ? `<p class="gm-camino-next">${esc(say.next)}</p>
           <div class="gm-buttons"><button type="button" class="btn gm-camino-see" data-n="${p.next.n}">${esc(t("game.camino.see"))}</button></div>
           ${ficha(p.next)}${para(say.kmLeft)}${para(say.daysLeft)}`
        : `<section class="gm-end">${para(say.arrived, "gm-verdict")}${para(say.verdict)}</section>`)
        + credencial(state) + trips + `
        <pre class="gm-share">${esc(text(state))}</pre>
        <div class="gm-buttons"><button type="button" class="btn gm-camino-copy">${esc(t("game.camino.copy"))}</button>
          ${typeof navigator.share === "function" ? `<button type="button" class="btn gm-camino-native">${esc(t("game.share"))}</button>` : ""}
          <button type="button" class="btn gm-camino-image">${esc(t("game.image"))}</button></div>
        ${p.done && ctx.storageOk() ? startBtn("game.camino.again") : ""}`;
    }
    el.innerHTML = `<section class="gm-camino">${body}${how(say.how)}</section>`;
    el.querySelectorAll(".gm-camino-start").forEach((b) => (b.onclick = () => { ctx.begin(); render(); app.requestDraw(); }));
    el.querySelectorAll(".gm-camino-see").forEach((b) => (b.onclick = () => flyTo(doc.stages[b.dataset.n - 1])));
    const copy = el.querySelector(".gm-camino-copy");
    if (copy) copy.onclick = async () => app.ui.toast(t((await copyText(text(state))) ? "game.camino.copied" : "game.copyFailed"));
    const native = el.querySelector(".gm-camino-native");
    if (native) native.onclick = () => navigator.share({ text: text(state) }).catch(() => {});
    const image = el.querySelector(".gm-camino-image");
    if (image) image.onclick = () => ctx.downloadCard(image, () => credencialCard(doc, state, dateText),
      t("game.camino.imageName", { product: country().product }));
  }

  return {
    render,
    /** The tab is left or the game closed: the stage's ring goes. */
    leave() {
      el = null;
      if (mark && app.state.highlight === mark) app.setHighlight(null);
      mark = null;
    },
  };
}

// --- the card -------------------------------------------------------------------------------------------------------

/** A town's name in at most two lines of `maxW` px, split where the lines come out most even. */
function twoLines(g, name, maxW) {
  const words = name.split(" ");
  if (words.length < 2 || g.measureText(name).width <= maxW) return [fit(g, name, maxW)];
  let best = null;
  for (let k = 1; k < words.length; k++) {
    const a = words.slice(0, k).join(" "), b = words.slice(k).join(" ");
    const wide = Math.max(g.measureText(a).width, g.measureText(b).width);
    if (!best || wide < best.wide) best = { wide, lines: [a, b] };
  }
  return best.lines.map((x) => fit(g, x, maxW));
}

/** The credencial as a 1200 × 630 card: a sheet of paper with a round ink stamp per stage walked, each with its
 *  number, town and date, and an empty dashed ring for each stage to come; the route, the site and the FEAACS credit. */
export function credencialCard(doc, state, dateText) {
  const cv = document.createElement("canvas");
  cv.width = CARD_W;
  cv.height = CARD_H;
  const g = cv.getContext("2d");
  const bg = g.createRadialGradient(CARD_W / 2, CARD_H / 2, 80, CARD_W / 2, CARD_H / 2, CARD_W * 0.7);
  bg.addColorStop(0, PAPER[0]);
  bg.addColorStop(1, PAPER[1]);
  g.fillStyle = bg;
  g.fillRect(0, 0, CARD_W, CARD_H);
  // A folded sheet: two faint creases.
  g.strokeStyle = "rgba(120,95,60,.18)";
  g.lineWidth = 2;
  for (const x of [CARD_W / 3, (2 * CARD_W) / 3]) {
    g.beginPath();
    g.moveTo(x, 0);
    g.lineTo(x, CARD_H);
    g.stroke();
  }

  g.fillStyle = "#3b2a1a";
  g.textBaseline = "alphabetic";
  g.font = `bold 34px ${SERIF}`;
  g.fillText(fit(g, t("game.camino.card.title"), 640), 48, 66);
  g.font = `italic 22px ${SERIF}`;
  g.fillStyle = "#6b5236";
  const p = C.progress(doc, state);
  g.fillText(fit(g, `${doc.route.name} · ${p.stage}/${doc.stages.length}`, 460), 48, 100);
  g.textAlign = "right";
  g.font = `bold 20px ${SERIF}`;
  g.fillText(fit(g, siteLabel(), 420), CARD_W - 48, 66);
  g.font = `18px ${SERIF}`;
  g.fillText(fit(g, t("game.title"), 420), CARD_W - 48, 96);

  // 33 stamps in three rows of eleven.
  const cols = 11, r = 46, x0 = 56 + r / 2, dx = (CARD_W - 2 * x0) / (cols - 1), y0 = 190, dy = 128;
  g.textAlign = "center";
  doc.stages.forEach((s, k) => {
    const x = x0 + (k % cols) * dx, y = y0 + Math.floor(k / cols) * dy, day = state.stamps[k];
    g.save();
    g.translate(x, y);
    if (day == null) {
      g.setLineDash([4, 5]);
      g.strokeStyle = "rgba(107,82,54,.45)";
      g.lineWidth = 1.5;
      g.beginPath();
      g.arc(0, 0, r, 0, 2 * Math.PI);
      g.stroke();
      g.fillStyle = "rgba(107,82,54,.5)";
      g.font = `20px ${SERIF}`;
      g.textBaseline = "middle";
      g.fillText(String(s.n), 0, 0);
      g.restore();
      return;
    }
    g.rotate((((k * 37) % 21) - 10) * (Math.PI / 180)); // each stamp pressed a little askew
    g.strokeStyle = INK;
    g.fillStyle = INK;
    g.globalAlpha = 0.82;
    g.lineWidth = 3;
    g.beginPath();
    g.arc(0, 0, r, 0, 2 * Math.PI);
    g.stroke();
    g.lineWidth = 1;
    g.beginPath();
    g.arc(0, 0, r - 6, 0, 2 * Math.PI);
    g.stroke();
    g.textBaseline = "middle";
    g.font = `bold 15px ${SERIF}`;
    g.fillText(String(s.n), 0, -r + 17);
    // The town in the largest size that fits it whole in two lines (twoLines cuts it at the smallest).
    let lines, px;
    for (px of [12, 11, 10, 9]) {
      g.font = `bold ${px}px ${SANS}`;
      lines = twoLines(g, s.to, 2 * r - 18);
      if (lines.join(" ") === s.to) break;
    }
    lines.forEach((line, i) => g.fillText(line, 0, (i - (lines.length - 1) / 2) * (px + 2) + 1));
    g.font = `10px ${SANS}`;
    g.fillText(fit(g, dateText(day), 2 * r - 22), 0, r - 16);
    g.restore();
  });

  g.textAlign = "left";
  g.textBaseline = "alphabetic";
  g.fillStyle = "#6b5236";
  g.font = `14px ${SANS}`;
  g.fillText(fit(g, doc.attribution, CARD_W - 96), 48, CARD_H - 30);
  g.strokeStyle = "rgba(122,35,49,.6)";
  g.lineWidth = 3;
  g.strokeRect(14, 14, CARD_W - 28, CARD_H - 28);
  return cv;
}
