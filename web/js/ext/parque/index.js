// «Pon tu parque» / «Place your plant», on a map whose data has parque.json (Spain; DECISIONS A237, E536-E538).
//
//   lens "parque" in the lens picker (Energía / Energy), after "renewables_mw": each land hex coloured by the whole per
//     cent of its land that MITECO's environmental zoning puts in class Máxima («no recomendado») for the technology
//     the panel picks; the tooltip adds the other technology's figure and, while the panel is open, that a click
//     places the park.
//   mode "parque" (app/lensPanel.js): the left dock, a bottom sheet on phones. «Parque eólico» / «Planta solar»
//     repaints the lens; a click on a land hex places the park there and the card says, one rounded figure per
//     sentence (A128/A129), the resource and where it stands in Spain, how much land the Ministry discourages, the
//     class most of it is in, the game's verdict (model.js: who beats whom, the frontier) and what is already built;
//     the fold has the exact figures, the hexes that beat it with their figures (a button flies to each), the rule
//     and the Ministry's caveats. «Ver la frontera» rings the hexes nobody beats, dims the rest and lists them with
//     their figures; the placed park is ringed otherwise. A pin over the banners marks the placed park, and each hex
//     of the frontier, at any zoom.
//   the visitor's best site for each technology (fewest hexes beat it; as many, the least land in Máxima) stays in
//     localStorage, `<product>.parque`, a convenience: without storage the panel works the same and remembers
//     nothing. Only a hex the visitor clicks counts: a link, a fly button or a change of technology does not.
//   URL hash: #lens=parque&parque=eolica | solar-<cell>; the technology is written while the lens is on, the hex while
//     the panel is open. A link with a hex and no camera (`at`) flies to it when parque.json is in.
// parque.json and the lenses wind_speed, solar_ghi and renewables_mw load the first time the panel opens. A new
// technology builds a new values array and repaints with refreshLens() only, so A18 and A26 stay intact.
import { country } from "../../app/country.js";
import { retrying } from "../../app/data.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { dropMark, flyToCells, phoneCover } from "../../app/flyToCells.js";
import { loadSaved, save } from "../../gameStore.js";
import { landCells } from "../../hex.js";
import { t } from "../../i18n.js";
import { esc, int, fixed, withPct } from "../../format.js";
import { lensSourceParts, sourceText } from "../../ui/lenses.js";
import * as M from "./model.js";

const FILE = "parque";
const LENS_ID = "parque";
const AFTER = "renewables_mw";
const MODE = "parque";
const KEY = "parque";
const STORE = "parque";
const FLY_SCALE = 5; // css px per km at most when a hex flies into view
const LISTED = 5; // the hexes that beat the park, listed in the fold
const PIN = { fill: "#ffe08a", edge: "#1a1206", r: 7, small: 4 }; // the placed park's pin and the frontier's, css px
// One hue (OKLCH 38°), lightness rising with the share of discouraged land: the dataviz validator's ordinal check
// passes against the sea (#0d2a47), dark end at 2.29:1 (E536).
const RAMP = ["#7a574c", "#9d6452", "#c37258", "#e68364", "#fea083", "#ffc9b5"];

function injectCss() {
  if (!globalThis.document?.head || document.getElementById("parque-css")) return;
  const l = document.createElement("link");
  l.id = "parque-css";
  l.rel = "stylesheet";
  l.href = new URL("../../../css/parque.css", import.meta.url).href;
  document.head.appendChild(l);
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  injectCss();
  const after = app.lensById.get(AFTER);
  const raw = app.w.raw, size = raw.owner.length, cells = landCells(raw.owner); // the rows of parque.json
  const lens = {
    id: LENS_ID, group: after?.group ?? "energy", name: t("parque.lens"), emoji: "🏗️", format: "int", scale: "linear",
    domain: [0, 100], bounded: true, higher_is: "bad", unit: t("parque.unit"), source: "miteco_zonificacion_renovables",
    format_value: (v) => withPct(int(v)), touch_details: true, heading: t("parque.heading.eolica"), description: t("parque.desc"),
    null_label: t("parque.loading"), ramp: RAMP, values: new Array(size).fill(null),
  };
  app.addLens(lens, { after: after?.id });

  let doc = null, index = null, res = null, mw = null, failed = false;
  let tech = "eolica", cell = null, wanted = null, showFrontier = false, mark = null, el = {};
  let games = {}; // tech → {all, byCell, front, pct}
  const linkCamera = app.hash.value("at") != null; // the page's link gave a camera: a linked hex does not fly

  const placeName = (c) => {
    const o = raw.owner[c], k = raw.county?.[c];
    const county = k != null && k >= 0 ? raw.counties?.[k]?.name : null;
    return [county, o >= 0 ? raw.states[o].name : null].filter(Boolean).join(", ");
  };
  const ok = (c) => index?.has(c) ?? (Number.isInteger(c) && c >= 0 && c < size && raw.owner[c] >= 0);

  function game(tk) {
    if (games[tk]) return games[tk];
    const pct = M.lensValues(doc, cells, tk, size);
    const all = M.players(pct, res[tk], tk);
    return (games[tk] = { pct, all, byCell: new Map(all.map((p) => [p.cell, p])), front: M.frontier(all) });
  }
  const beatenBy = (tk) => (c) => {
    const g = game(tk), p = g.byCell.get(c);
    return p ? M.beaters(g.all, p).length : Infinity;
  };

  // --- the lens --------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    if (!doc || !index.has(i)) return null;
    const other = tech === "eolica" ? "solar" : "eolica";
    return t(`parque.tip.${other}`, { pct: game(other).pct[i] });
  };
  function paint() {
    if (!doc) return;
    Object.assign(lens, { values: game(tech).pct, heading: t(`parque.heading.${tech}`), null_label: t("parque.null") });
    if (app.state.lens === lens) app.refreshLens();
  }

  // --- loading ---------------------------------------------------------------------------------------------------
  // A failed load is asked again by «Reintentar» or on the next open.
  const load = retrying(() => Promise.all([app.loadData(FILE).catch(() => null), app.lensValues(M.LENS_IDS).catch(() => null)])
    .then(([d, vals]) => {
      if (!d?.counts || !vals || vals.some((v) => !v)) {
        failed = true;
        Object.assign(lens, { null_label: t("parque.loadError") });
        if (app.state.lens === lens) app.refreshLens();
        render();
        return null;
      }
      failed = false;
      doc = d;
      index = M.cellIndex(d, cells);
      res = { eolica: vals[0], solar: vals[1] };
      mw = vals[2];
      const linked = wanted;
      wanted = null;
      if (linked) apply(linked); // rewrites the link: the hex is gone if parque.json does not have it
      paint();
      render();
      highlight();
      // The dock laid itself out when the panel opened (app.ui.dock), before the file came, so its own pan of the
      // map is already under way and the flight replaces it.
      if (linked && cell != null && !linkCamera) frame(cell);
      return d;
    }));
  app.on("lens", (l) => { if (l === lens) load(); });

  // --- choices ---------------------------------------------------------------------------------------------------
  function apply({ tech: tk, cell: c }, { hash = true } = {}) {
    const changed = tk !== tech;
    tech = tk;
    cell = c != null && index?.has(c) ? c : null;
    if (changed) paint();
    render();
    highlight();
    if (hash) app.hash.update();
  }

  // Only from a click on the map: the visitor's own choice (a link, a fly button or a change of technology is not).
  function remember(c) {
    const best = M.cleanBest(loadSaved(STORE), ok);
    if (beatenBy(tech)(c) === Infinity) return;
    if (M.better(beatenBy(tech), c, best[tech], (x) => game(tech).pct[x])) save({ ...best, [tech]: c }, STORE);
  }
  const bestOf = (tk) => M.cleanBest(loadSaved(STORE), ok)[tk];

  app.hash.register(KEY, {
    get() {
      if (!panel.dock && app.state.lens !== lens) return null;
      // before parque.json is in, the link keeps what it asked for
      return M.formatHash(wanted ?? { tech, cell: panel.dock ? cell : null });
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l != null && l !== LENS_ID) return;
      if (v == null) return;
      const next = M.parseHash(v) ?? { tech: "eolica", cell: null };
      if (app.mode !== MODE) app.setMode(MODE);
      if (!doc) {
        wanted = next;
        tech = next.tech;
        return;
      }
      apply(next, { hash: false });
      if (M.formatHash({ tech, cell }) !== v) app.hash.update();
    },
  });

  // --- the map ---------------------------------------------------------------------------------------------------
  function unmark() {
    mark = dropMark(app, mark);
  }
  function highlight() {
    if (!panel.dock || !doc) return unmark();
    unmark();
    if (showFrontier) mark = { cells: new Set(game(tech).front), dimOthers: true };
    else if (cell != null) mark = { cells: new Set([cell]) };
    if (mark) app.setHighlight(mark);
  }
  // Bring a hex into view: ringed alone, or inside the frontier while that is shown (its list stays open).
  function frame(c) {
    const fit = app.isMobile?.() ? phoneCover(app) : {};
    if (!showFrontier) {
      unmark();
      mark = flyToCells(app, [c], FLY_SCALE, fit);
      return;
    }
    const b = app.highlightBounds({ cells: new Set([c]) });
    if (b) app.fitBounds(b.x0, b.y0, b.x1, b.y1, { ...fit, maxScale: Math.max(app.cam.scale, FLY_SCALE) });
  }
  function fly(c) {
    apply({ tech, cell: c });
    frame(c);
  }
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc) return false;
    const c = ev.city ? ev.city.cell : ev.cell;
    if (c == null || c < 0 || !index.has(c)) return false;
    apply({ tech, cell: c });
    remember(c);
    render(); // the best-site line
    return true;
  });

  // A pin over the banners, in screen pixels, so the placed park (or the frontier) shows at the country's zoom too.
  let unpin = null;
  function drawPins(g) {
    if (!mark || app.state.highlight !== mark || !app.w.grid) return;
    const pin = (c, r) => {
      const [x, y] = app.cam.toScreen(app.w.grid.cx(c), app.w.grid.cy(c));
      g.beginPath();
      g.moveTo(x, y);
      g.lineTo(x - r * 0.75, y - r * 1.4);
      g.arc(x, y - r * 2, r, Math.PI * 0.8, Math.PI * 0.2);
      g.closePath();
      g.fill();
      g.stroke();
    };
    g.save();
    g.fillStyle = PIN.fill;
    g.strokeStyle = PIN.edge;
    g.lineWidth = 2;
    if (showFrontier) for (const c of game(tech).front) pin(c, PIN.small);
    if (cell != null) pin(cell, PIN.r);
    g.restore();
  }

  // --- the panel -------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("parque.lens"),
    open(dock) {
      lens.click_hint = t("parque.clickHint");
      unpin ??= app.registerOverlay?.({ id: "parque-pin", z: 110, space: "screen", draw: drawPins }) ?? null;
      build(dock);
      load();
      render();
      highlight();
    },
    close() {
      delete lens.click_hint;
      unpin?.();
      unpin = null;
      unmark();
      showFrontier = false;
      cell = null;
      el = {};
    },
  });

  function build(dock) {
    dock.innerHTML = `
      ${panelHead(t("parque.lens"), t("parque.close"))}
      <div class="pq-techs" role="group" aria-label="${esc(t("parque.techs"))}">${M.TECHS.map((tk) =>
        `<button type="button" class="wk-btn" data-tech="${tk}">${esc(t(`parque.tech.${tk}`))}</button>`).join("")}</div>
      ${panelKey()}
      <p class="wk-note muted">${esc(t("parque.intro"))}</p>
      <div class="pq-frontier"><button type="button" class="wk-btn" data-frontier></button><span class="muted" data-front-count></span></div>
      <ol class="pq-beaters pq-front" data-front-list hidden></ol>
      <p class="pq-best" data-best></p>
      <div class="pq-card" data-card aria-live="polite"></div>
      <p class="wk-note muted" data-source></p>`;
    const q = (s) => dock.querySelector(s);
    el = { card: q("[data-card]"), best: q("[data-best]"), frontier: q("[data-frontier]"), count: q("[data-front-count]"),
           front: q("[data-front-list]"), source: q("[data-source]") };
    dock.onclick = (e) => {
      const hit = (s) => e.target.closest?.(s);
      let b;
      if ((b = hit("[data-tech]"))) {
        if (b.dataset.tech !== tech) apply({ tech: b.dataset.tech, cell });
      } else if (hit("[data-frontier]")) {
        showFrontier = !showFrontier;
        render();
        highlight();
      } else if ((b = hit("[data-fly]"))) {
        fly(+b.dataset.fly);
      } else if (hit("[data-retry]")) {
        failed = false;
        load();
        render();
      }
    };
  }

  function render() {
    const dock = panel.dock;
    if (!dock || !el.card) return;
    dock.querySelectorAll("[data-tech]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tech === tech)));
    panel.updateKey(lens, lens.heading);
    if (!doc) {
      el.card.innerHTML = failed
        ? `<p class="muted">${esc(t("parque.loadError"))}</p>
           <button type="button" class="wk-btn" data-retry>${esc(t("parque.retry"))}</button>`
        : `<p class="muted">${esc(t("parque.loading"))}</p>`;
      el.frontier.hidden = true;
      el.front.hidden = true;
      return;
    }
    const g = game(tech);
    el.frontier.hidden = false;
    el.frontier.textContent = t(showFrontier ? "parque.frontier.hide" : "parque.frontier.show");
    el.frontier.setAttribute("aria-pressed", String(showFrontier));
    el.count.textContent = showFrontier ? ` ${t("parque.frontier.count", { n: g.front.length })}` : "";
    el.front.hidden = !showFrontier;
    el.front.innerHTML = showFrontier ? flyList(g.front.map((c) => g.byCell.get(c)).sort(M.byResource)) : "";
    const best = bestOf(tech);
    el.best.innerHTML = best == null ? "" : best === cell ? esc(t("parque.best.new"))
      : `${esc(t("parque.best", { place: placeName(best) }))} <button type="button" class="wk-btn" data-fly="${best}">${esc(t("parque.fly"))}</button>`;
    el.source.textContent = t("parque.sources", { list: sources() });
    el.card.innerHTML = cell == null ? `<p class="muted">${esc(t("parque.pick"))}</p>` : card(g);
  }

  // The sources of the panel's figures, as the legend names them: each source's name and vintage.
  const sources = () => sourceText(lensSourceParts(app.data?.lenses, app.data?.sources)(
    { source: doc.sources[0], also_sources: doc.sources.slice(1) }));

  // Fly buttons for some players, each named by its place and its figures (two hexes can share a place).
  const flyList = (players) => players.map((q) => `<li><button type="button" class="wk-btn" data-fly="${q.cell}">${
    esc(`${placeName(q.cell)} · ${M.figures(tech, q)}`)}</button></li>`).join("");

  function bar(counts) {
    const n = counts.reduce((a, b) => a + b, 0);
    return `<div class="pq-bar" role="img" aria-label="${esc(t("parque.sensBar"))}: ${esc(doc.classes.map((c, k) =>
      `${c.name} ${withPct(fixed((100 * counts[k]) / n, 1))}`).join(", "))}">${doc.classes.map((c, k) => counts[k]
      ? `<i style="width:${((100 * counts[k]) / n).toFixed(2)}%;background:${esc(c.color)}"></i>` : "").join("")}</div>
      <ul class="pq-legend">${doc.classes.map((c) => `<li><i style="background:${esc(c.color)}"></i>${esc(c.name)}</li>`).join("")}</ul>`;
  }

  function card(g) {
    const k = index.get(cell), counts = M.countsAt(doc, tech, k), p = g.byCell.get(cell);
    const lines = [];
    const r = res[tech][cell];
    if (r != null) lines.push(M.resourceLine(tech, M.shown(tech, r)), M.rankLine(tech, M.rank(g.all, M.shown(tech, r))));
    lines.push(M.sensitivityLine(tech, counts), M.dominantLine(counts));
    const beat = p ? M.beaters(g.all, p) : null;
    lines.push(beat ? M.verdictLine(tech, beat.length, { share: p.s, top: !M.rank(g.all, p.r).above })
      : t(`parque.verdict.out.${tech}`));
    lines.push(...M.builtLines(mw[cell], app.lensById.get(M.MW_LENS)?.partial_states?.includes(raw.owner[cell])));
    const prose = lines.map((s) => `<p>${esc(s)}</p>`);
    prose.splice(r != null ? 2 : 0, 0, bar(counts));
    return `<h3 class="wk-h3">${esc(placeName(cell))}</h3>${prose.join("")}${exact(g, counts, r, beat)}`;
  }

  function exact(g, counts, r, beat) {
    const { n, km2 } = M.sample(counts, doc.step_km);
    const spain = doc.spain[tech];
    const lines = [];
    if (r != null) {
      lines.push(t(`parque.exact.res.${tech}`, { v: tech === "eolica" ? fixed(r, 1) : int(r) }));
      const { below, above, total } = M.rank(g.all, M.shown(tech, r));
      lines.push(t("parque.exact.rank", { total: int(total), below: int(below), above: int(above) }));
    }
    const classes = doc.classes.map((c, k) => `<li>${esc(t("parque.exact.class", {
      name: c.name, pct: fixed((100 * counts[k]) / n, 1), spain: fixed(spain[k], 1) }))}</li>`).join("");
    const beaten = beat == null ? "" : beat.length
      ? `<p>${esc(t("parque.exact.beaten", { n: beat.length, count: int(beat.length) }))}</p><ol class="pq-beaters">${flyList(beat.slice(0, LISTED))}</ol>`
      : `<p>${esc(t("parque.exact.unbeaten"))}</p>`;
    const built = mw[cell] == null ? t("parque.exact.mwNone") : t("parque.exact.mw", { mw: fixed(mw[cell], 1) });
    return `<details class="pq-exact"><summary>${esc(t("parque.exact"))}</summary>
      ${lines.map((s) => `<p>${esc(s)}</p>`).join("")}
      <p>${esc(t("parque.exact.sample", { n: int(n), km2: int(km2) }))}</p><ul class="pq-classes">${classes}</ul>
      ${beaten}<p>${esc(built)}</p>
      <h4>${esc(t("parque.exact.rule"))}</h4><p>${esc(doc.rule)}</p>
      <h4>${esc(t("parque.exact.caveats"))}</h4><p>${esc(doc.note)}</p>
      <p><a href="${esc(doc.summary_url)}" target="_blank" rel="noopener">${esc(t("parque.exact.summary"))}</a></p></details>`;
  }
}
