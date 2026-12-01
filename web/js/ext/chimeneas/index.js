// Chimneys: what each industrial complex declared to have released to air in 2024 to PRTR-España, on a map whose data
// has chimeneas.json (Spain; DECISIONS A99, E296-E302).
//
//   lenses chimeneas_co2, _nox, _sox, _pm10, _nh3, _ch4 in the hazards group, after the air-quality lenses: each hex
//     with complexes takes the sum of the tonnes they declared of the pollutant (masses add up); every other hex stays
//     without a value, which does not mean clean air. Log scale, its domain from chimeneas.json (a map convention).
//   static layer "chimneys" (z 69, only with these lenses): every complex at its published position in the lens's
//     colour, sized by the quarter of the scale its amount falls in and shaped by sector group (square energy, triangle
//     industry, diamond waste, circle farming and food), with its own tooltip, which a tap on a touch screen shows too;
//     over the city banners from the region view in (over_banners), as the air stations, only those in the camera's view
//   mode "chimeneas" (app/lensPanel.js, over the six lenses): the pollutant tabs, the sector chips, the colour key on
//     phones, the declared total and complexes, each sector's share, the ten largest emitters (a click flies to one
//     and shows its figures under the list) and the rules
//   URL hash: #lens=chimeneas_co2&sector=1 (sector: todos, 1-9; todos is left out)
// chimeneas.json loads the first time a lens opens. The lens values and the marks are rebuilt only when the pollutant
// or the sector changes; the rules live in facilities.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { css, parseHex, rampColor } from "../../color.js";
import { esc, localeNum, pct } from "../../format.js";
import { tapShows } from "../../ui/tooltip.js";
import { lensScale } from "../../world.js";
import * as F from "./facilities.js";

const FILE = "chimeneas";
const MODE = "chimeneas";
const LAYER = "chimneys";
const HASH_KEY = "sector";
const LENS_ID = Object.fromEntries(F.POLLUTANTS.map((p) => [p, `chimeneas_${p}`]));
const EMOJI = "🏭";
// Rising lightness from a smoky violet to a pale flame; no colour reads as "safe", as no mass has a safe value.
const RAMP = ["#3a2c45", "#6b3b5a", "#a5504a", "#da7f3e", "#f7cf7a"]; // CIELAB L* 22, 33, 46, 64, 85
const MARK_PX = [5, 7, 9.5, 12.5]; // a mark's size, css px across, by size class
const HEX_LISTED = 3; // a hex's tooltip lists this many of its complexes
const OVER_BANNERS_Z = 110; // as the air stations (ext/aire): the marks a city banner covers, drawn again over it
const OVER_BANNERS_RPX = 14;
// Below this hex radius (css px: the country view) only the largest size classes are drawn, the two largest on a
// desktop and the largest alone on a phone, whose country view has hexes nearly as large (4 px against 4.5) on a
// screen a quarter as wide: some 3,800 farms would otherwise cover the inland plains and the hexes' colour under them.
// Every hex keeps its colour and tooltip.
const SMALL_FROM_RPX = 7;
const FAR_MIN_CLASS = { desktop: 2, phone: 3 };

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const anchor = app.lensById.get("aire_o3") ?? app.lensById.get("embalses") ?? app.lensById.get("wildfires");
  const less = t("chimeneas.lessThanG");
  const amount = (v) => F.amountText(v, less);

  const lenses = new Map(F.POLLUTANTS.map((p) => [p, {
    id: LENS_ID[p], group: anchor?.group ?? "hazards", name: t(`chimeneas.lens.${p}`), emoji: EMOJI,
    format: "float", format_value: amount, unit: t("chimeneas.unit"), scale: "log", domain: null, higher_is: "bad",
    // the domain comes with chimeneas.json (E296); until then the Almanac gives the kind of scale only
    source: "miteco_prtr", touch_details: true, description: t(`chimeneas.desc.${p}`), ramp: RAMP,
    values: new Array(n).fill(null), null_label: t("chimeneas.loading"),
  }]));
  let after = anchor?.id;
  for (const lens of lenses.values()) {
    app.addLens(lens, { after });
    after = lens.id;
  }
  const pollutantOf = (l) => F.POLLUTANTS.find((p) => lenses.get(p) === l) ?? null;

  let doc = null; // chimeneas.json once loaded
  let pollutant = "co2", sector = F.ALL, wanted = null; // wanted: a sector the URL named before the data arrived
  let visible = []; // the complexes of the sector that declared the pollutant, smallest first (drawn so)
  let picked = null, mark = null, token = 0;

  const nameOf = (f) => f.name ?? t("chimeneas.farm");
  const sectorName = (s) => doc.sectors[s];
  const value = (f, p = pollutant) => amount(F.valueOf(f, p));
  // A count in a sentence: {n} picks the plural form, {count} is written with the locale's separators ("2,184").
  const counted = (key, n, vars = {}) => t(key, { ...vars, n, count: localeNum(n) });

  // --- the lenses ------------------------------------------------------------------------------------------------
  function paint() {
    for (const [p, lens] of lenses) {
      const mine = F.shown(doc.facilities, sector, p), byCell = F.byCell(mine, p);
      Object.assign(lens, { values: F.hexValues(mine, p, n), note: doc.lenses[lens.id]?.note,
                            null_label: t(sector === F.ALL ? "chimeneas.none" : "chimeneas.noneSector"),
                            tip: (i) => hexTip(i, p, byCell) });
      if (p === pollutant) visible = F.ascending(mine, p);
      if (app.state.lens === lens) app.refreshLens();
    }
    app.requestDraw?.();
  }

  function hexTip(i, p, byCell) {
    const here = byCell.get(i);
    if (!here) return [];
    const lines = here.slice(0, HEX_LISTED).map((f) =>
      t("chimeneas.tip.hexFacility", { name: nameOf(f), sector: sectorName(f.sector), value: value(f, p) }));
    if (here.length > HEX_LISTED) lines.push(counted("chimeneas.tip.more", here.length - HEX_LISTED));
    lines.push(counted("chimeneas.tip.hexTotal", here.length, { value: amount(here.reduce((s, f) => s + F.valueOf(f, p), 0)) }));
    return lines;
  }

  // --- the complex marks -----------------------------------------------------------------------------------------
  const lensOn = () => pollutantOf(app.state.lens) != null;
  function shape(ctx, kind, x, y, r) {
    ctx.beginPath();
    if (kind === "square") ctx.rect(x - r * 0.88, y - r * 0.88, r * 1.76, r * 1.76);
    else if (kind === "triangle") {
      ctx.moveTo(x, y - r * 1.1);
      ctx.lineTo(x + r * 1.05, y + r * 0.75);
      ctx.lineTo(x - r * 1.05, y + r * 0.75);
      ctx.closePath();
    } else if (kind === "diamond") {
      ctx.moveTo(x, y - r * 1.15);
      ctx.lineTo(x + r * 1.15, y);
      ctx.lineTo(x, y + r * 1.15);
      ctx.lineTo(x - r * 1.15, y);
      ctx.closePath();
    } else ctx.arc(x, y, r, 0, 2 * Math.PI);
  }
  const sizeOf = (f) => F.sizeClass(F.valueOf(f, pollutant), lenses.get(pollutant).domain);
  const minClass = (rpx) => (rpx >= SMALL_FROM_RPX ? 0 : FAR_MIN_CLASS[app.isMobile?.() ? "phone" : "desktop"]);
  const drawn = (f, rpx) => sizeOf(f) >= minClass(rpx);
  // The marks of `list` (smallest first, so the largest of a crowded estate stays on top) at s css px per km.
  function marks(ctx, list, s) {
    const lens = lenses.get(pollutant), scale = lensScale(lens), stops = lens.ramp.map(parseHex);
    const rpx = w.grid.R * s;
    for (const f of list) {
      if (!drawn(f, rpx)) continue;
      const r = MARK_PX[sizeOf(f)] / 2 / s, kind = F.SHAPE[f.sector];
      shape(ctx, kind, f.x, f.y, r);
      ctx.fillStyle = css(rampColor(stops, scale(F.valueOf(f, pollutant))));
      ctx.fill();
      ctx.lineWidth = 1.2 / s;
      ctx.strokeStyle = "rgba(10,12,14,.85)";
      ctx.stroke();
      if (f === picked) {
        shape(ctx, kind, f.x, f.y, r + 3 / s);
        ctx.lineWidth = 1.6 / s;
        ctx.strokeStyle = "#ecd08e";
        ctx.stroke();
      }
    }
  }
  const overBanners = () => w.grid.R * (app.cam?.scale ?? 0) >= OVER_BANNERS_RPX;
  app.registerStaticLayer({
    id: LAYER, z: 69, // above the site icons (65-68), as the air stations
    get over_banners() { return overBanners(); },
    visible: () => !!doc && lensOn(),
    sig: () => `${pollutant}:${sector}:${picked?.code ?? ""}:${app.isMobile?.() ? "phone" : ""}`,
    draw(ctx, vp, _w, o) {
      const R = w.grid.R, pad = MARK_PX[3] / vp.s;
      const { r0, r1, c0, c1 } = o.range;
      const x0 = (c0 - 1) * Math.sqrt(3) * R - pad, x1 = (c1 + 2) * Math.sqrt(3) * R + pad;
      const y0 = (r0 - 1) * 1.5 * R - pad, y1 = (r1 + 1) * 1.5 * R + pad;
      marks(ctx, visible.filter((f) => f.x >= x0 && f.x <= x1 && f.y >= y0 && f.y <= y1), vp.s);
    },
    hit(x, y, Rpx) {
      const kmPerPx = w.grid.R / Rpx;
      let best = null, bd = Infinity;
      for (const f of visible) {
        if (!drawn(f, Rpx)) continue;
        const d = Math.hypot(f.x - x, f.y - y);
        if (d <= (MARK_PX[sizeOf(f)] / 2 + 2) * kmPerPx && d <= bd) [best, bd] = [f, d];
      }
      return best;
    },
    tooltip: (f) => facilityTip(f),
    click: tapShows((f) => facilityTip(f)),
  });
  app.registerOverlay?.({
    id: `${LAYER}_over`, z: OVER_BANNERS_Z, space: "world",
    draw(ctx, cam) {
      if (!doc || !lensOn() || !overBanners()) return;
      // the camera's view first: a few hundred complexes instead of every one, before the banner test
      const v = cam.view(), pad = MARK_PX[3] / cam.scale;
      marks(ctx, visible.filter((f) => f.x >= v.x0 - pad && f.x <= v.x1 + pad && f.y >= v.y0 - pad && f.y <= v.y1 + pad
                                 && app.hitCity(...cam.toScreen(f.x, f.y))), cam.scale);
    },
  });

  function facilityTip(f) {
    const lines = [`<b>${esc(nameOf(f))}</b> <span class="muted">· ${esc(f.municipality)}</span>`,
      `<span class="muted">${esc(sectorName(f.sector))} · ${esc(t("chimeneas.tip.year", { year: doc.year }))}</span>`];
    for (const p of F.POLLUTANTS) {
      const e = f.r[p];
      if (!e) continue;
      const line = `${esc(doc.pollutants[p].short)}: ${esc(amount(e[0]))} <span class="muted">${esc(t(`chimeneas.method.${e[1]}`))}</span>`;
      lines.push(p === pollutant ? `<b>${line}</b>` : line);
    }
    lines.push(`<span class="muted">${esc(t(f.repaired ? "chimeneas.tip.repaired" : "chimeneas.tip.position"))}</span>`);
    return lines.join("<br>");
  }

  // --- the panel -------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, [...lenses.values()], {
    mode: MODE, label: t("chimeneas.mode"), pick: () => lenses.get(pollutant),
    open(dock) {
      dock.innerHTML = `<p class="muted">${esc(t("chimeneas.loading"))}</p>`;
      load(++token);
    },
    close() {
      token++;
      unpick();
      wanted = null;
    },
  });

  async function load(my) {
    const data = await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    const { dock } = panel;
    if (!data?.facilities?.length) {
      dock.innerHTML = `<p class="muted">${esc(t("chimeneas.loadError"))}</p>`;
      return;
    }
    if (!doc) {
      doc = data;
      for (const [p, lens] of lenses) lens.domain = doc.pollutants[p].domain;
    }
    pollutant = pollutantOf(app.state.lens) ?? pollutant;
    if (wanted) sector = wanted;
    wanted = null;
    build(dock);
    paint();
    update();
    app.hash.update();
  }

  app.on("lens", (l) => {
    const p = pollutantOf(l);
    if (!p || p === pollutant) return;
    pollutant = p;
    unpick();
    if (doc) {
      visible = F.ascending(F.shown(doc.facilities, sector, p), p);
      update();
    }
  });

  function unpick() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = picked = null;
    const card = panel.dock?.querySelector("[data-pick]");
    if (card) card.innerHTML = "";
  }

  function setSector(s) {
    if (s === sector) return;
    sector = s;
    unpick();
    if (doc && panel.dock) {
      paint();
      update();
    }
    app.hash.update();
  }

  // A sector in a link opens the lenses, unless the link names another lens. No sector is all of them.
  app.hash.register(HASH_KEY, {
    get() {
      const s = !panel.dock ? null : doc ? sector : wanted ?? sector; // the link's, while loading
      return s === F.ALL ? null : s;
    },
    set(v) {
      if (v == null) {
        wanted = null;
        if (doc) setSector(F.ALL);
        return;
      }
      const s = F.parseSector(v);
      if (!s) return;
      const l = app.hash.value("lens");
      if (l != null && !Object.values(LENS_ID).includes(l)) return;
      if (!doc) wanted = s;
      if (app.mode !== MODE) app.setMode(MODE);
      if (doc) setSector(s);
    },
  });

  // A complex of the top ten: ringed, flown to, and its figures under the list.
  function show(f) {
    unpick();
    picked = f;
    mark = { cells: new Set([f.cell]) };
    app.setHighlight(mark);
    const R = w.grid.R * 3;
    app.fitBounds(f.x - R, f.y - R, f.x + R, f.y + R);
    const card = panel.dock?.querySelector("[data-pick]");
    if (card) card.innerHTML = facilityTip(f);
    app.requestDraw?.();
  }

  function build(dock) {
    const tabs = F.POLLUTANTS.map((p) => `<button type="button" class="cl-tab" role="tab" data-p="${p}">${esc(doc.pollutants[p].short)}</button>`).join("");
    const chips = [F.ALL, ...F.SECTORS].map((s) => `<button type="button" class="wk-btn" data-s="${s}" aria-pressed="false"
      title="${esc(s === F.ALL ? t("chimeneas.sector.all") : sectorName(s))}">${esc(t(s === F.ALL ? "chimeneas.sector.all" : `chimeneas.sector.short.${s}`))}</button>`).join("");
    dock.innerHTML = `
      ${panelHead(t("chimeneas.title", { year: doc.year }), t("chimeneas.close"))}
      <div class="cl-tabs ch-tabs" role="tablist" aria-label="${esc(t("chimeneas.pollutants"))}">${tabs}</div>
      <div class="wk-jumps ch-sectors" role="group" aria-label="${esc(t("chimeneas.sectors"))}">${chips}</div>
      <p class="muted ch-sector" data-sector></p>
      ${panelKey()}
      <p class="ch-sum" data-sum></p>
      <h3 class="wk-h3">${esc(t("chimeneas.shares"))}</h3>
      <ol class="wk-list" data-shares></ol>
      <h3 class="wk-h3">${esc(t("chimeneas.top"))}</h3>
      <ol class="wk-list" data-top></ol>
      <p class="ch-pick" data-pick aria-live="polite"></p>
      <h3 class="wk-h3">${esc(t("chimeneas.rules"))}</h3>
      <p class="muted ch-rules" data-rules></p>
      <p class="muted ch-credit">${esc(t("chimeneas.credit", { vintage: doc.vintage }))}</p>`;
    dock.querySelector(".cl-tabs").onclick = (e) => {
      const b = e.target.closest("[data-p]");
      if (b) app.setLens(lenses.get(b.dataset.p));
    };
    dock.querySelector(".ch-sectors").onclick = (e) => {
      const b = e.target.closest("[data-s]");
      if (b) setSector(b.dataset.s);
    };
    dock.querySelector("[data-shares]").onclick = (e) => {
      const b = e.target.closest("[data-s]");
      if (b) setSector(b.dataset.s);
    };
    dock.querySelector("[data-top]").onclick = (e) => {
      const b = e.target.closest("[data-code]");
      const f = b && visible.find((x) => x.code === b.dataset.code);
      if (f) show(f);
    };
  }

  function update() {
    const dock = panel.dock;
    if (!dock || !doc || !dock.querySelector("[data-top]")) return;
    const p = pollutant, lens = lenses.get(p), info = doc.pollutants[p];
    dock.querySelectorAll("[data-p]").forEach((b) => {
      const on = b.dataset.p === p;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", String(on));
    });
    dock.querySelectorAll(".ch-sectors [data-s]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.s === sector)));
    dock.querySelector("[data-sector]").textContent = sector === F.ALL ? t("chimeneas.sector.allHint") : sectorName(sector);
    panel.updateKey(lens, lens.name);
    const every = [...doc.facilities, ...doc.unplaced];
    const mine = sector === F.ALL ? every : every.filter((f) => f.sector === sector);
    const sum = F.total(mine, p), lost = F.total(doc.unplaced.filter((f) => sector === F.ALL || f.sector === sector), p);
    dock.querySelector("[data-sum]").textContent = !sum.n ? t("chimeneas.summary.empty")
      : counted("chimeneas.summary", sum.n, { name: info.name, value: amount(sum.t), year: doc.year })
        + (lost.n ? " " + counted("chimeneas.summary.unplaced", lost.n, { value: amount(lost.t) }) : "");
    dock.querySelector("[data-shares]").innerHTML = F.sectorShares(every, p).map((x) => `<li><button type="button" class="wk-row" data-s="${x.sector}" aria-pressed="${x.sector === sector}">
        <span class="wk-name">${esc(sectorName(x.sector))}</span><span class="wk-val">${esc(x.share < 0.001 ? `< ${pct(0.001, 1)}` : pct(x.share, x.share < 0.01 ? 1 : 0))}</span>
        <span class="wk-amt muted">${esc(counted("chimeneas.shareLine", x.n, { value: amount(x.t) }))}</span></button></li>`).join("");
    dock.querySelector("[data-top]").innerHTML = F.top(visible, p).map((f) => `<li><button type="button" class="wk-row" data-code="${esc(f.code)}" title="${esc(t("chimeneas.topShow"))}">
        <span class="wk-name">${esc(nameOf(f))}</span><span class="wk-val">${esc(value(f))}</span>
        <span class="wk-amt muted">${esc(f.municipality)} · ${esc(sectorName(f.sector))}</span></button></li>`).join("");
    dock.querySelector("[data-rules]").textContent =
      ["what", "scope", "since2017", "hex", "position", "method", "privacy", "air"].map((k) => doc.rules[k]).join(" ");
  }
}
