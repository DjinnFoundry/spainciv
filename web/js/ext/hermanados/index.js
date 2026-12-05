// «Hermanados» / "Twinned towns", on a map whose data has hermanados.json (Spain; DECISIONS A370, A371, E680-E682).
//
//   lens "hermanados" in the lens picker (Gobierno / Government, after "social_trust"): each land hex coloured by
//     how many twinnings Wikidata records for the municipalities whose capital it holds, in classes (BINS); `spots`
//     rings the few hexes with one at the national view (ext/spots). The tooltip names up to three of its towns with
//     their count, or says none is recorded.
//   mode "hermanados" (app/lensPanel.js): the left dock, a bottom sheet on phones. A town search (cien's), the
//     national sentences with the exact figures in a fold, the chosen town's sentences and its partners by country,
//     the source's limits and the rule of the rays. A tap on a hex picks its town with the most twinnings, or the
//     municipality of the hex, which then has none.
//   static layer "hermanados-lines" (z 85, as migration's arcs; the two lenses are never on together): from the
//     chosen town, a line and a dot to each Spanish partner and to each partner abroad inside the map. It depends on
//     the scale only, so a drag that repaints strips draws it the same (A18, A26); it is drawn again when the town
//     changes.
//   overlays "hermanados-rays" (z 20, under the city banners) and "hermanados-labels" (z 110, over them), in screen
//     px, drawn each frame over the cached map: one ray per country for the partners outside the map, from the town
//     to the edge of the part of the screen that nothing covers (the legend, the toolbar, the bottom sheet), with a
//     chip «Cuba · 3»; the names of the town and of the places abroad inside the map. A few dozen shapes, laid out
//     again only when the camera, the window or a covering panel changes (A371). The lens's `spots` are off and the
//     minimap hidden while a town with twinnings is chosen.
//   URL hash: #lens=hermanados&hermano=11012 (an INE code; `ayto` is cien's).
// hermanados.json loads the first time the lens opens; a failed load is asked again on the next open (app.loadData
// forgets it). The rules live in model.js.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { phoneCover } from "../../app/flyToCells.js";
import { t } from "../../i18n.js";
import { esc, int, longDate } from "../../format.js";
import { search, RESULTS } from "../cien/model.js";
import * as M from "./model.js";

const FILE = "hermanados", LENS_ID = "hermanados", AFTER = "social_trust", MODE = "hermanados", KEY = "hermano";
const LINES_Z = 85; // over the lens and the sites, under the province names (90), as migration's arcs
const RAYS_Z = 20, LABELS_Z = 110; // overlays: the rays under the city banners (100), their chips and names over them
const COVERS = ["#legend", "#lens-dock", "#minimap-wrap", "#city-panel", ".map-credits"]; // what floats over the map; plus a phone's sheet
const FLY_SCALE = 5; // css px per km at most when a town and its partners fly into view
const RAMP = ["#3a3f4b", "#3f7f8c", "#6fb3a6", "#e2c26e", "#f08a4b"]; // slate for none, then sea green to saffron
const INK = { spain: "#f6d28b", abroad: "#9fe0d0", casing: "rgba(18,14,8,.85)", chip: "rgba(24,20,14,.92)", text: "#f8efd8" };
const FONT = "600 11px system-ui, sans-serif";

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const after = app.lensById.get(AFTER);
  const world = app.data.world, counties = world.counties, owner = app.w.raw.owner;
  const frame = [world.width, world.height];
  const lens = {
    id: LENS_ID, group: after?.group ?? "government", name: t("hermanados.title"), emoji: "🔗", format: "category",
    categories: M.BINS.map((_, k) => ({ id: k, name: t(`hermanados.bin.${k}`), color: RAMP[k] })), ramp: RAMP,
    domain: [0, M.BINS.length - 1], scale: "linear", spots: true, higher_is: "neutral", unit: t("hermanados.unit"),
    source: "wikidata_hermanamientos", also_sources: ["siane"], touch_details: true, heading: t("hermanados.heading"),
    description: t("hermanados.about"), note: t("hermanados.note"), null_label: t("hermanados.loading"),
    values: new Array(owner.length).fill(null),
  };
  app.addLens(lens, { after: after?.id });

  let doc = null, towns = null, byCell = null, failed = false;
  let town = null; // the county index the panel shows (a town with or without twinnings)
  let el = {};
  let mark = null; // the ring on the chosen town's hex
  let layout = null; // the rays, chips and labels of `town` on screen, for one camera and one set of covers
  const bySize = (k) => towns?.get(k)?.links.length ?? 0; // search results: the most twinned first

  // --- the lens ------------------------------------------------------------------------------------------------------
  lens.tip = (i) => (doc && owner[i] >= 0 ? M.townTip(byCell.get(i), counties) : null);

  function ready(d) {
    doc = d;
    towns = M.townIndex(d);
    byCell = M.cellTowns(towns);
    Object.assign(lens, {
      values: M.cellValues(M.cellCounts(byCell, owner)), null_label: undefined,
      description: t("hermanados.description", { towns: int(d.spain.towns), twinnings: int(d.spain.twinnings),
        spanish: int(d.spain.between_spanish), date: dateOf(d) }),
    });
    if (app.state.lens === lens) app.refreshLens();
    render();
    syncTown();
    if (town != null && app.state.lens === lens) flyTo(town); // a link's town, now that its partners are known
  }
  const dateOf = (d) => longDate(...d.date.split("-").map(Number));

  // A failed load is forgotten (retryable): the next open asks again.
  const load = retryable(() => app.loadData(FILE).catch(() => null).then((d) => {
    if (d?.towns?.rows) {
      failed = false;
      if (!doc) ready(d);
      return true;
    }
    failed = true;
    Object.assign(lens, { description: t("hermanados.loadError"), null_label: t("hermanados.loadError") });
    if (app.state.lens === lens) app.refreshLens();
    render();
    return false;
  }));
  app.on("lens", (l) => { if (l === lens) load(); });

  // --- choosing a town -------------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }

  function pick(k, { hash = true, fly = true } = {}) {
    if (k !== town) unmark();
    town = k;
    layout = null;
    if (el.input) el.input.value = "";
    render();
    syncTown();
    app.invalidate?.();
    if (fly && k != null && doc) flyTo(k);
    if (hash) app.hash.update();
  }

  app.hash.register(KEY, {
    get: () => (app.state.lens === lens && town != null ? counties[town].geoid : null),
    set(v) { pick(M.parseTown(v, counties), { hash: false, fly: !!doc }); }, // before the data, ready() flies
  });

  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc) return false;
    const cell = ev.city ? ev.city.cell : ev.cell;
    if (cell == null || cell < 0 || owner[cell] < 0) return true; // the sea or abroad: the panel keeps the tap
    const here = byCell.get(cell);
    const k = here?.length ? here[0].county : world.county?.[cell];
    if (k != null && k >= 0) pick(k);
    return true;
  });

  /** The town and its partners inside the map in view; the whole map when a ray leaves it. */
  function flyTo(k) {
    const row = towns.get(k);
    mark = { cells: new Set([row ? row.cell : cellOf(k)].filter((c) => c != null && c >= 0)) };
    app.setHighlight(mark);
    const fit = app.isMobile?.() ? phoneCover(app) : {};
    if (!row) {
      const c = cellOf(k);
      if (c != null) app.fitBounds(app.w.grid.cx(c) - 20, app.w.grid.cy(c) - 20, app.w.grid.cx(c) + 20, app.w.grid.cy(c) + 20, { ...fit, maxScale: Math.max(app.cam.scale, FLY_SCALE) });
      return;
    }
    const { lines, bundles } = M.townLines(doc, row);
    if (bundles.some((b) => b.dir)) {
      app.fitBounds(0, 0, frame[0], frame[1], fit);
      return;
    }
    const pts = [row.xy, ...lines.map((l) => l.to)];
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]), pad = 25;
    app.fitBounds(Math.min(...xs) - pad, Math.min(...ys) - pad, Math.max(...xs) + pad, Math.max(...ys) + pad,
      { ...fit, maxScale: Math.max(app.cam.scale, FLY_SCALE) });
  }
  /** The hex of a municipality without twinnings: the first land cell the map gives it. */
  function cellOf(k) {
    const c = world.county?.indexOf(k);
    return c >= 0 ? c : null;
  }

  /** While a town with twinnings is chosen, the minimap gives way (it sits over the Canaries' inset and the rays'
   *  lower-left corner) and so do the lens's spots, whose rings would cover the chips and add nothing once the lines
   *  are drawn. */
  function syncTown() {
    const on = app.state.lens === lens && town != null && !!towns?.has(town);
    globalThis.document?.body?.classList.toggle("hm-inset", on);
    lens.spots = !on;
    app.requestDraw?.();
  }
  app.on("lens", syncTown);

  // --- the lines -------------------------------------------------------------------------------------------------------
  const shown = () => app.state.lens === lens && !!doc && town != null && towns.has(town);

  app.registerStaticLayer({
    id: "hermanados-lines", z: LINES_Z,
    visible: shown,
    sig: () => String(town),
    draw(ctx, vp) {
      const row = towns.get(town), { lines } = M.townLines(doc, row), px = 1 / vp.s, [ox, oy] = row.xy;
      ctx.lineCap = ctx.lineJoin = "round";
      // a dark casing, then the colour (Spanish partners gold, those abroad sea green)
      for (const pass of ["casing", "line"]) {
        for (const l of lines) {
          ctx.beginPath();
          ctx.moveTo(ox, oy);
          ctx.lineTo(l.to[0], l.to[1]);
          ctx.strokeStyle = pass === "casing" ? INK.casing : l.abroad ? INK.abroad : INK.spain;
          ctx.lineWidth = (pass === "casing" ? 3.6 : 1.6) * px;
          ctx.stroke();
        }
      }
      for (const l of lines) dot(ctx, l.to[0], l.to[1], 3 * px, l.abroad ? INK.abroad : INK.spain, px);
      dot(ctx, ox, oy, 4.5 * px, INK.text, px);
    },
  });

  function dot(ctx, x, y, r, fill, px = 1) {
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.strokeStyle = INK.casing;
    ctx.lineWidth = 1.4 * px;
    ctx.stroke();
  }

  /** The screen rects of what floats over the map: COVERS and, on a phone, the bottom sheet. */
  function covers() {
    const els = COVERS.map((q) => globalThis.document?.querySelector?.(q));
    if (app.isMobile?.()) els.push(panel.dock);
    return els.map((e) => e?.getBoundingClientRect?.()).filter((r) => r && r.width > 0 && r.height > 0)
      .map((r) => ({ x0: r.left, y0: r.top, x1: r.right, y1: r.bottom }));
  }

  /** The rays, chips and labels of the chosen town on screen, laid out again only when what they depend on changes. */
  function layoutNow(ctx, cam) {
    const area = app.visibleArea?.() ?? { x0: 0, y0: 0, x1: cam.w, y1: cam.h };
    const cover = covers();
    const key = [town, cam.x, cam.y, cam.scale, cam.w, cam.h, area.x0, area.y0, area.x1, area.y1,
      ...cover.flatMap((r) => [r.x0, r.y0, r.x1, r.y1])].join(",");
    if (layout?.key === key) return layout;
    const row = towns.get(town), { lines, bundles } = M.townLines(doc, row);
    const from = cam.toScreen(row.xy[0], row.xy[1]);
    ctx.save();
    ctx.font = FONT;
    const measure = (text) => ctx.measureText(text).width;
    const name = counties[town].name, nameW = measure(name);
    const self = { x0: from[0] - 8, y0: from[1] - 10, x1: from[0] + 10 + nameW, y1: from[1] + 10 }; // its dot and name
    const { rect, rest } = M.freeArea(area, cover);
    const inside = from[0] > rect[0] && from[0] < rect[2] && from[1] > rect[1] && from[1] < rect[3];
    const rays = inside ? M.rays(from, bundles, rect, M.CHIP.margin) : [];
    const inner = [rect[0] + M.CHIP.margin, rect[1] + M.CHIP.margin, rect[2] - M.CHIP.margin, rect[3] - M.CHIP.margin];
    const chips = M.edgeChips(rays, inner, (r) => measure(M.chipText(doc, r)) + 2 * M.CHIP.pad, [...rest, self]);
    const texts = rays.map((r, k) => M.fitText(M.chipText(doc, r), chips[k].w - 2 * M.CHIP.pad, measure));
    ctx.restore();
    const names = lines.filter((l) => l.abroad).map((l) => ({ text: doc.places[l.place].name, at: cam.toScreen(l.to[0], l.to[1]) }));
    layout = { key, from, name, rays, chips, texts, names };
    return layout;
  }

  app.registerOverlay?.({
    id: "hermanados-rays", z: RAYS_Z, space: "screen",
    draw(ctx, cam) {
      if (!shown()) return;
      const L = layoutNow(ctx, cam), [ox, oy] = L.from, half = M.CHIP.arrow * 0.5;
      ctx.lineCap = ctx.lineJoin = "round";
      for (const pass of ["casing", "line"]) {
        for (const r of L.rays) {
          ctx.beginPath();
          ctx.moveTo(ox, oy);
          ctx.lineTo(r.end[0] - r.dir[0] * half, r.end[1] - r.dir[1] * half);
          ctx.setLineDash(pass === "casing" ? [] : [6, 4]);
          ctx.strokeStyle = pass === "casing" ? INK.casing : INK.abroad;
          ctx.lineWidth = pass === "casing" ? 3.6 : 1.6;
          ctx.stroke();
        }
      }
      ctx.setLineDash([]);
      // arrowheads at the edge
      for (const r of L.rays) {
        const [ex, ey] = r.end, [ux, uy] = r.dir, len = M.CHIP.arrow, w = len * 0.55;
        ctx.beginPath();
        ctx.moveTo(ex, ey);
        ctx.lineTo(ex - ux * len - uy * w, ey - uy * len + ux * w);
        ctx.lineTo(ex - ux * len + uy * w, ey - uy * len - ux * w);
        ctx.closePath();
        ctx.fillStyle = INK.abroad;
        ctx.strokeStyle = INK.casing;
        ctx.lineWidth = 1.2;
        ctx.fill();
        ctx.stroke();
      }
    },
  });

  app.registerOverlay?.({
    id: "hermanados-labels", z: LABELS_Z, space: "screen",
    draw(ctx, cam) {
      if (!shown()) return;
      const L = layoutNow(ctx, cam);
      ctx.font = FONT;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      const label = (text, x, y) => {
        ctx.lineWidth = 3;
        ctx.strokeStyle = INK.casing;
        ctx.strokeText(text, x, y);
        ctx.fillStyle = INK.text;
        ctx.fillText(text, x, y);
      };
      for (const n of L.names) label(n.text, n.at[0] + 6, n.at[1]);
      dot(ctx, L.from[0], L.from[1], 4.5, INK.text); // over the banners too, with its name
      label(L.name, L.from[0] + 8, L.from[1]);
      L.rays.forEach((r, k) => {
        const c = L.chips[k];
        ctx.fillStyle = INK.chip;
        ctx.strokeStyle = INK.abroad;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect ? ctx.roundRect(c.x, c.y, c.w, c.h, 4) : ctx.rect(c.x, c.y, c.w, c.h);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = INK.text;
        ctx.fillText(L.texts[k], c.x + M.CHIP.pad, c.y + c.h / 2 + 0.5);
      });
    },
  });

  // --- the panel -------------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("hermanados.title"),
    open(dock) {
      lens.click_hint = t("hermanados.clickHint");
      build(dock);
      load();
      render();
      syncTown();
    },
    close() {
      delete lens.click_hint;
      unmark();
      el = {};
      globalThis.document?.body?.classList.remove("hm-inset");
      lens.spots = true;
    },
  });

  function build(dock) {
    dock.innerHTML = `
      ${panelHead(t("hermanados.title"), t("hermanados.close"))}
      <form class="ap-search" role="search">
        <label for="hm-input">${esc(t("hermanados.search"))}</label>
        <div class="ap-row"><input id="hm-input" type="search" autocomplete="off" spellcheck="false"
          placeholder="${esc(t("hermanados.placeholder"))}"></div>
      </form>
      <ol class="dk-list hm-results" data-results></ol>
      <div class="hm-town" data-town></div>
      ${panelKey()}
      <div class="hm-national" data-national></div>
      <p class="wk-note muted" data-source></p>
      <p class="cl-rule muted">${esc(t("hermanados.rule"))}</p>`;
    const q = (s) => dock.querySelector(s);
    el = { form: q(".ap-search"), input: q("#hm-input"), results: q("[data-results]"), town: q("[data-town]"),
           national: q("[data-national]"), source: q("[data-source]") };
    el.form.onsubmit = (e) => {
      e.preventDefault();
      const first = search(counties, el.input.value, 1, bySize)[0];
      if (first != null) pick(first);
    };
    el.input.oninput = () => renderResults();
    el.results.onclick = (e) => {
      const b = e.target.closest?.("[data-county]");
      if (b) pick(+b.dataset.county);
    };
  }

  function render() {
    if (!el.town) return;
    el.form.hidden = !doc;
    if (!doc) {
      el.town.innerHTML = `<p class="muted" role="status">${esc(t(failed ? "hermanados.loadError" : "hermanados.loading"))}</p>`;
      el.national.innerHTML = el.source.textContent = "";
      return;
    }
    panel.updateKey(lens, lens.heading);
    renderResults();
    renderTown();
    renderNational();
    el.source.textContent = t("hermanados.footer", { date: dateOf(doc) });
  }

  function renderResults() {
    if (!el.results || !doc) return;
    const query = String(el.input.value ?? "").trim();
    const found = query ? search(counties, query, RESULTS, bySize) : [];
    el.results.innerHTML = found.map((k) => `<li><button type="button" class="dk-item" data-county="${k}"
        ${k === town ? "aria-current=\"true\"" : ""}><span class="dk-name">${esc(counties[k].name)}</span>
        <span class="dk-when muted">${esc(M.twinnings(bySize(k)))}</span></button></li>`).join("")
      + (query && !found.length ? `<li class="muted">${esc(t("hermanados.noMatch"))}</li>` : "");
  }

  function renderTown() {
    if (town == null) {
      el.town.innerHTML = `<p class="muted">${esc(t("hermanados.pick"))}</p>`;
      return;
    }
    const row = towns.get(town), name = counties[town].name;
    if (!row) {
      el.town.innerHTML = `<h3 class="wk-h3">${esc(name)}</h3><p>${esc(M.noneSentence(name))}</p>`;
      return;
    }
    const groups = M.partnersByCountry(doc, row, counties);
    el.town.innerHTML = `<h3 class="wk-h3">${esc(name)}</h3>
      ${M.townSentences(doc, row, counties).map((s) => `<p>${esc(s)}</p>`).join("")}
      ${groups.map((g) => `<h4 class="cn-h4">${esc(g.name)} <span class="muted">${esc(String(g.partners.length))}</span></h4>
        <ul class="hm-partners">${g.partners.map((p) => `<li>${esc(p.name)}${p.start ? ` <span class="muted">${esc(t("hermanados.since", { year: p.start }))}</span>` : ""}</li>`).join("")}</ul>`).join("")}`;
  }

  function renderNational() {
    const rows = M.exactRows(doc), cell = (c) => `<tr><td>${esc(c.name)}</td><td class="n">${esc(int(c.twinnings))}</td></tr>`;
    const shared = rows.filter((c) => c.shared);
    el.national.innerHTML = `<h3 class="wk-h3">${esc(t("hermanados.national"))}</h3>
      ${M.summary(doc).map((s) => `<p>${esc(s)}</p>`).join("")}
      <details class="hm-exact"><summary>${esc(t("hermanados.exact"))}</summary>
        <p>${esc(t("hermanados.exact.totals", { towns: int(doc.spain.towns), twinnings: int(doc.spain.twinnings), spanish: int(doc.spain.between_spanish) }))}</p>
        <table class="cn-table"><thead><tr><th>${esc(t("hermanados.exact.country"))}</th><th class="n">${esc(t("hermanados.exact.n"))}</th></tr></thead>
        <tbody>${rows.filter((c) => !c.shared).map(cell).join("")}</tbody>
        ${shared.length ? `<tbody><tr><th colspan="2" class="hm-shared">${esc(t("hermanados.exact.shared"))}</th></tr>${shared.map(cell).join("")}</tbody>` : ""}</table></details>`;
  }
}
