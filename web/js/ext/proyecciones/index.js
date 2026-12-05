// INE's population projections by province, on a map whose data has proyecciones.json (Spain; DECISIONS E196, A60).
//
//   lenses "proyeccion_poblacion" (each hex takes its province's change in population from the first year to the
//     chosen one, signed, on the advisors' diverging growth ramp) and "proyeccion_mayores" (its province's share aged
//     65+, on the ramp of the mean-age lens), after foreign_born in the picker; the picker shows their plain names, the
//     legend and the tooltip their headings with the year; each domain is fixed over every province and year, so a
//     colour is the same number in every year
//   mode "proyecciones" (app/lensPanel.js: opens and closes with either lens): the left dock with INE's caveat, the
//     year (slider, ‹ ›; PageUp / PageDown step five years), the view switch, on phones the lens's colour key, Spain in
//     that year, the province picked on the map (a tap on a phone shows it here instead of the province panel), the
//     provinces highest and lowest on the view's measure (hover rings them, a click flies to them), Spain's eight INE
//     scenarios to the edition's last year and the migration INE assumes in the central one
//   URL hash: #lens=proyeccion_poblacion&proyeccion_horizonte=2035; no year (or one that is not a year) = the last
//     provincial year, a year outside the provincial years is clamped to them; an old link's &horizonte=2035 still
//     works (LEGACY_KEY)
// proyecciones.json loads the first time the panel opens. A year change repaints with refreshLens() only (A18 and A26
// stay intact), at most every PAINT_GAP_MS while the slider drags. There is no play button (E196).
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { dropMark, flyToCells } from "../../app/flyToCells.js";
import { t } from "../../i18n.js";
import { esc, fixed, int, longDate, pct, signedPct } from "../../format.js";
import { GROWTH_RAMP } from "../advisors/core/lenses.js";
import * as M from "./model.js";

const POP = "proyeccion_poblacion";
const OLD = "proyeccion_mayores";
const MODE = "proyecciones";
const HASH_KEY = "proyeccion_horizonte";
const FILE = "proyecciones";
const PAGE = 5; // years a PageUp / PageDown on the slider
const TOP = 5; // provinces in each list
const PAINT_GAP_MS = 120; // while the slider drags, the map repaints at most this often
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view
const ANY_YEAR = [0, 9999]; // before the data, a URL year is only checked to be a year
// Links made before DECISIONS A475 carry the year under "horizonte", which clima/ also wrote (with a range of years):
// a year there is ours.
const LEGACY_KEY = { key: "horizonte", accepts: (v) => M.parseHorizon(v, ANY_YEAR) != null };
const SHOWN = ["central", "migration_high", "migration_low", "migration_zero"]; // the scenario table's rows
const CHART = { w: 328, h: 140, top: 8, bottom: 18, left: 30, right: 8 };

export function install(app) {
  const after = app.lensById.get("foreign_born"), age = app.lensById.get("age");
  if (!country().data?.includes(FILE) || !after || !age) return;
  const owner = app.w.raw.owner;
  const names = app.w.raw.states.map((s) => s.name);
  const labels = Array.from(owner, (o) => (o >= 0 ? [o] : null));
  const cellsOf = names.map(() => []);
  owner.forEach((o, c) => o >= 0 && cellsOf[o]?.push(c));
  const empty = () => new Array(owner.length).fill(null);
  const common = { group: after.group, format: "pct", decimals: 1, scale: "linear", higher_is: "neutral",
    source: "ine_proyecciones", values: empty() };
  const popLens = { ...common, id: POP, name: t("proy.pop.name"), icon: "l-pop-projection", emoji: "📈", unit: t("proy.pop.unit"),
    format: "signed_pct", domain: [-0.1, 0.1], ramp: GROWTH_RAMP, description: t("proy.pop.desc") };
  const oldLens = { ...common, id: OLD, name: t("proy.old.name"), icon: age.icon, emoji: "🧓", unit: t("proy.old.unit"),
    domain: [0, 1], ramp: age.ramp, description: t("proy.old.desc") };
  app.addLens(popLens, { after: after.id });
  app.addLens(oldLens, { after: POP });
  const ours = (l) => l === popLens || l === oldLens;
  const measure = (l) => (l === oldLens ? "old65" : "change");

  let doc = null, years = null;
  let yi = null; // the year index on screen (null until the data is in)
  let painted = null; // the year index the lenses hold
  let committed = null; // the year in the URL, set by a manual change (null = the last provincial year)
  let el = {}, mark = null, token = 0;
  let place = null; // the province picked on the map, shown in the dock (null = none)
  let paintTimer = 0, paintRaf = 0, lastPaint = 0;

  const last = () => years.length - 1;
  const indexOf = (y) => years.indexOf(M.parseHorizon(y, years));

  // --- the lenses ------------------------------------------------------------------------------------------------
  function paint(refresh = true) {
    clearTimeout(paintTimer);
    cancelAnimationFrame(paintRaf);
    lastPaint = performance.now();
    painted = yi;
    const year = years[yi];
    for (const lens of [popLens, oldLens]) {
      const m = measure(lens);
      Object.assign(lens, {
        values: M.hexValues(owner, doc.provinces, yi, m), labels,
        names: names.map((name, k) => M.tipLine(doc, k, yi, m, name)),
        heading: t(lens === popLens ? "proy.pop.heading" : "proy.old.heading", { from: years[0], year }),
      });
    }
    if (refresh && ours(app.state.lens)) app.refreshLens();
  }

  // The dock follows the slider at once; the map at most every PAINT_GAP_MS, once a frame.
  function schedulePaint(final) {
    clearTimeout(paintTimer);
    cancelAnimationFrame(paintRaf);
    if (painted === yi) return;
    if (final) return paint();
    const wait = Math.max(0, PAINT_GAP_MS - (performance.now() - lastPaint));
    paintTimer = setTimeout(() => (paintRaf = requestAnimationFrame(() => paint())), wait);
  }

  const fromHash = () => { const l = app.lensById.get(app.hash.value("lens")); return ours(l) ? l : null; };

  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("proy.title.plain"), t("proy.close"))}<p class="muted">${esc(t(key))}</p>`;
  };

  const panel = lensPanel(app, [popLens, oldLens], {
    mode: MODE, label: t("proy.title.plain"),
    open(dock) {
      message(dock, "proy.loading");
      load(++token);
    },
    close() {
      token++;
      clearTimeout(paintTimer);
      cancelAnimationFrame(paintRaf);
      unmark();
      el = {};
      place = null;
      committed = null; // opened again from the picker, the projection starts at the last provincial year
      if (doc && yi !== last()) {
        yi = last();
        paint(false); // the headings get the year the lenses will open at; the lens is leaving, no repaint
      }
    },
  });
  app.on("lens", (l) => { if (ours(l)) render(); });

  // A click on a province (not a city) shows its line in the dock; on a phone the tap is ours, as the province panel
  // would cover the dock and has no projection.
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc || ev.state == null || ev.city || ev.layer) return false;
    place = ev.state;
    renderPlace();
    if (ev.pointerType === "mouse") return false;
    el.place?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
    return true;
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    if (!data?.provinces?.length || data.provinces.length !== names.length) return message(panel.dock, "proy.loadError");
    if (!doc) {
      doc = data;
      years = doc.years;
      popLens.domain = M.fixedDomain(doc, "change");
      oldLens.domain = M.fixedDomain(doc, "old65");
      const [loss, gain] = M.range(doc, "change");
      if (-loss < gain) popLens.description = `${t("proy.pop.desc")} ${t("proy.pop.descPale", { loss: pct(-loss, 1), gain: pct(gain, 1) })}`;
    }
    yi = committed == null ? last() : indexOf(committed);
    committed = committed == null ? null : years[yi];
    build();
    paint();
    render();
  }

  /** Show year y; `commit` (a manual change) also puts it in the URL, which adds a history entry; `final` paints the
   *  map now (else within PAINT_GAP_MS). */
  function setYear(y, { commit = false, final = true } = {}) {
    if (!doc) return;
    const i = indexOf(y);
    if (i < 0) return;
    if (commit) {
      committed = years[i];
      app.hash.update();
    }
    if (i !== yi) {
      yi = i;
      unmark();
      render();
    }
    schedulePaint(final);
  }

  // Registered after the panel, so a link's lens (applied in lensPanel's microtask) is on before the year. set() runs
  // on load and on Back / Forward: a hash with one of the lenses and no year means the last provincial year; with
  // neither, the lens key decides (no lens = no projections).
  app.hash.register(HASH_KEY, {
    get: () => (app.mode === MODE && committed != null ? String(committed) : null),
    set(v) {
      const y = M.parseHorizon(v, years ?? ANY_YEAR);
      if (y == null && !fromHash()) return;
      committed = y;
      if (doc) setYear(committed ?? years[years.length - 1]);
      if (app.mode !== MODE) app.setMode(MODE);
    },
    legacy: LEGACY_KEY,
  });

  // --- a province on the map -------------------------------------------------------------------------------------
  function unmark() {
    mark = dropMark(app, mark);
  }
  function ring(k) {
    mark = { cells: new Set(cellsOf[k]) };
    app.setHighlight(mark);
  }

  // --- the dock: built once per opening, then updated in place (a slider being dragged keeps its focus) -----------
  function build() {
    const dock = panel.dock;
    const [y, m, d] = doc.published.split("-").map(Number);
    const btn = (cls, label, text) => `<button type="button" class="tl-btn ${cls}" aria-label="${esc(label)}" title="${esc(label)}">${text}</button>`;
    const list = (cls) => `<h3 class="tl-h3 ${cls}-h"></h3><ol class="dk-list ${cls}"></ol>`;
    dock.innerHTML = `
      ${panelHead("", t("proy.close"))}
      <p class="pj-caveat">${esc(t("proy.caveat", { from: doc.edition[0], to: doc.edition[1], date: longDate(y, m, d) }))}</p>
      <p class="tl-year"><b class="pj-y"></b></p>
      <div class="pj-time">
        ${btn("tl-prev", t("proy.prev"), "‹")}
        <input type="range" class="tl-slider" min="${years[0]}" max="${years[last()]}" step="1" aria-label="${esc(t("proy.year"))}">
        ${btn("tl-next", t("proy.next"), "›")}
      </div>
      <div class="tl-seg tl-view" role="group" aria-label="${esc(t("proy.view"))}">
        <button type="button" class="tl-btn" data-lens="${POP}">${esc(t("proy.view.pop"))}</button><button type="button" class="tl-btn" data-lens="${OLD}">${esc(t("proy.view.old"))}</button></div>
      ${panelKey()}
      <h3 class="tl-h3">${esc(t("proy.spain"))}</h3>
      <p class="pj-spain"></p>
      <p class="muted pj-start" hidden>${esc(t("proy.start", { from: years[0] }))}</p>
      <p class="pj-place"></p>
      ${list("pj-grow")}
      ${list("pj-shrink")}
      <h3 class="tl-h3">${esc(t("proy.migration"))}</h3>
      <figure class="wk-chart pj-chart">${chartSvg()}<figcaption class="muted">${esc(t("proy.chart", { from: years[0], to: years[last()], end: doc.edition[1] }))}</figcaption></figure>
      <p class="pj-legend muted">${legend()}</p>
      <table class="pj-scen"></table>
      <p class="tl-note muted">${esc(t("proy.scenariosNote"))}</p>
      <p class="tl-note pj-flows"></p>
      <p class="tl-note muted">${esc(doc.base_note)}</p>
      <p class="tl-note muted">${esc(t("proy.rounding"))}</p>
      <p class="tl-note muted">${esc(t("proy.provinces"))}</p>
      <p class="tl-note muted">${esc(t("proy.source", { vintage: doc.vintage }))}</p>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), y: q(".pj-y"), slider: q(".tl-slider"), prev: q(".tl-prev"), next: q(".tl-next"),
      spain: q(".pj-spain"), start: q(".pj-start"), growH: q(".pj-grow-h"), grow: q(".pj-grow"), shrinkH: q(".pj-shrink-h"),
      shrink: q(".pj-shrink"), place: q(".pj-place"), cursor: q(".pj-cursor"), scen: q(".pj-scen"), flows: q(".pj-flows") };
    el.slider.oninput = () => setYear(+el.slider.value, { final: false });
    el.slider.onchange = () => setYear(+el.slider.value, { commit: true });
    el.slider.onkeydown = (e) => {
      const step = { PageUp: PAGE, PageDown: -PAGE }[e.key];
      if (!step) return;
      e.preventDefault();
      setYear(years[yi] + step, { commit: true });
    };
    el.prev.onclick = () => setYear(years[yi] - 1, { commit: true });
    el.next.onclick = () => setYear(years[yi] + 1, { commit: true });
    dock.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
    for (const ol of [el.grow, el.shrink]) {
      const at = (e) => e.target.closest?.("button[data-k]");
      ol.onpointerover = ol.onfocusin = (e) => { const b = at(e); if (b) ring(+b.dataset.k); };
      ol.onpointerleave = () => unmark();
      ol.onclick = (e) => { const b = at(e); if (b) mark = flyToCells(app, cellsOf[+b.dataset.k], FLY_SCALE); };
    }
  }

  // The view switch and the phone key follow the lens (render() calls this after each year).
  function updateView() {
    const l = app.state.lens;
    panel.dock?.querySelectorAll("[data-lens]").forEach((b) => b.setAttribute("aria-pressed", String(l?.id === b.dataset.lens)));
    if (el.slider && ours(l) && yi != null) {
      panel.updateKey(l, l === popLens ? t("proy.key.pop", { from: years[0], to: years[yi] }) : t("proy.key.old", { year: years[yi] }));
    }
  }

  const item = (old) => (k) => {
    const p = doc.provinces[k];
    const row = old ? t(yi ? "proy.rowOld" : "proy.rowOld0", { a: pct(p.old65[0], 1), b: pct(p.old65[yi], 1), from: years[0] })
      : t("proy.row", { change: signedPct(M.change(p, yi), 1), a: int(p.total[0]), b: int(p.total[yi]) });
    return `<li><button type="button" class="dk-item" data-k="${k}" title="${esc(t("proy.show"))}">
      <b class="dk-name">${esc(names[k])}</b>
      <span class="dk-when">${esc(row)}</span></button></li>`;
  };

  // The picked province on the active lens's measure, or how to pick one.
  function renderPlace() {
    if (!el.place) return;
    el.place.classList.toggle("muted", place == null);
    el.place.innerHTML = place == null ? esc(t(app.isMobile?.() ? "proy.place.how.touch" : "proy.place.how"))
      : `<b>${esc(names[place])}</b>: ${esc(M.tipBody(doc, place, yi, measure(app.state.lens)))}`;
  }

  function render() {
    if (!panel.dock || !doc || !el.slider) return;
    const year = years[yi], n = doc.nation, first = yi === 0;
    el.title.textContent = t("proy.title", { year });
    el.y.textContent = String(year);
    el.slider.value = String(year);
    el.slider.setAttribute("aria-valuetext", t("proy.valuetext", { year, change: signedPct(M.change(n, yi), 1) }));
    el.prev.disabled = yi <= 0;
    el.next.disabled = yi >= last();
    // In the first year there is no change to give: the base figures alone.
    const vars = { year, from: years[0], total: int(n.total[yi]), change: signedPct(M.change(n, yi), 1),
      spain: int(n.spain_born[yi]), ds: M.signedInt(n.spain_born[yi] - n.spain_born[0]), abroad: int(n.abroad[yi]),
      da: M.signedInt(n.abroad[yi] - n.abroad[0]), share: pct(n.old65[yi], 1), base: pct(n.old65[0], 1) };
    el.spain.innerHTML = ["proy.spainTotal", "proy.spainBorn", "proy.spainOld"]
      .map((key) => `<span>${esc(t(first ? `${key}0` : key, vars))}</span>`).join("<br>");
    // The lists rank the view's measure: the change since the first year (none in it), or the share aged 65+.
    const old = app.state.lens === oldLens, noLists = first && !old;
    el.start.hidden = !noLists;
    for (const x of [el.growH, el.grow, el.shrinkH, el.shrink]) x.hidden = noLists;
    if (!noLists) {
      const r = M.ranking(doc, yi, TOP, names, old ? "old65" : "change");
      el.growH.textContent = t(old ? "proy.oldHigh" : "proy.grow", { year });
      el.shrinkH.textContent = old ? t("proy.oldLow", { year }) : r.shrinking >= TOP ? t("proy.shrink", { year })
        : t("proy.growLeast", { year, n: r.shrinking, count: int(r.shrinking) });
      el.grow.innerHTML = r.grow.map(item(old)).join("");
      el.shrink.innerHTML = r.shrink.map(item(old)).join("");
    }
    renderPlace();
    const x = cx(year).toFixed(1);
    el.cursor.setAttribute("x1", x);
    el.cursor.setAttribute("x2", x);
    scenarioTable(year);
    el.flows.textContent = t("proy.flows", { year, inm: int(doc.national.immigration[yi]), emi: int(doc.national.emigration[yi]) });
    updateView();
  }

  // --- Spain's scenarios -----------------------------------------------------------------------------------------
  const nat = () => doc.national;
  const scenario = (id) => nat().scenarios.find((s) => s.id === id);
  const span = () => {
    const all = nat().scenarios.flatMap((s) => s.total);
    return [Math.floor(Math.min(...all) / 1e6), Math.ceil(Math.max(...all) / 1e6)];
  };
  const cx = (year) => CHART.left + ((year - nat().years[0]) / (nat().years.at(-1) - nat().years[0])) * (CHART.w - CHART.left - CHART.right);
  const cy = (v) => { const [lo, hi] = span(); return CHART.top + (1 - (v / 1e6 - lo) / (hi - lo)) * (CHART.h - CHART.top - CHART.bottom); };

  function chartSvg() {
    const [lo, hi] = span(), mid = Math.round((lo + hi) / 2);
    const grid = [lo, mid, hi].map((v) => `<line class="wk-grid" x1="${CHART.left}" x2="${CHART.w - CHART.right}" y1="${cy(v * 1e6)}" y2="${cy(v * 1e6)}"/>
      <text class="wk-axis" x="${CHART.left - 4}" y="${cy(v * 1e6) + 3}" text-anchor="end">${esc(t("proy.millions", { n: fixed(v, 0) }))}</text>`).join("");
    const ny = nat().years, ticks = [[ny[0], "start"], [years[last()], "middle"], [ny.at(-1), "end"]].map(([y, anchor]) =>
      `<text class="wk-axis" x="${cx(y)}" y="${CHART.h - 4}" text-anchor="${anchor}">${y}</text>`).join("");
    const shade = `<rect class="pj-shade" x="${cx(years[0])}" y="${CHART.top}" width="${cx(years[last()]) - cx(years[0])}" height="${CHART.h - CHART.top - CHART.bottom}"/>`;
    // The central scenario last, on top of the others.
    const lines = [...nat().scenarios].sort((a, b) => (a.id === "central") - (b.id === "central")).map((s) =>
      `<path class="pj-line pj-${s.id.split("_")[0]} pj-${s.id}" d="${s.total.map((v, i) => `${i ? "L" : "M"}${cx(ny[i]).toFixed(1)},${cy(v).toFixed(1)}`).join("")}"><title>${esc(t(`proy.scen.${s.id}`))}</title></path>`).join("");
    return `<svg viewBox="0 0 ${CHART.w} ${CHART.h}" role="img" aria-label="${esc(t("proy.chartLabel", { from: ny[0], to: ny.at(-1) }))}">
      ${shade}${grid}${ticks}${lines}<line class="wk-cursor pj-cursor" y1="${CHART.top}" y2="${CHART.h - CHART.bottom}"/></svg>`;
  }

  const legend = () => [["central", "proy.legend.central"], ["migration", "proy.legend.migration"],
    ["migration_zero", "proy.legend.zero"], ["fertility", "proy.legend.fertility"]]
    .map(([cls, key]) => `<span><i class="pj-key pj-${cls}"></i>${esc(t(key))}</span>`).join(" ");

  function scenarioTable(year) {
    const end = nat().years.at(-1), at = nat().years.indexOf(year);
    el.scen.innerHTML = `<thead><tr><th></th><th>${year}</th><th>${end}</th></tr></thead><tbody>${SHOWN.map((id) => {
      const s = scenario(id).total;
      return `<tr class="${id === "central" ? "pj-central-row" : ""}"><th scope="row">${esc(t(`proy.scen.${id}`))}</th><td>${int(s[at])}</td><td>${int(s.at(-1))}</td></tr>`;
    }).join("")}</tbody>`;
  }
}
