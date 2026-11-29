// Registered unemployment and Social Security affiliations month by month since January 2006, on a map whose data
// has trabajo.json (Spain; pipeline/build/spain_trabajo.py, DECISIONS E136-E138).
//
//   lenses "registered_unemployment" and "affiliates" come from lenses.json with the latest month; this extension
//     swaps their values for the chosen month. The colour scale is the same in every month (trabajo.json `domain`).
//   mode "trabajo" (app/lensPanel.js: opens and closes with either lens): the left dock with the month slider, steps
//     of a month and of a year, a play that goes a year at a time on the same month (so the seasons do not drive the
//     change), Spain's count for the month against the same month a year earlier, Spain's line, a clicked hex's
//     province's line, and on phones the lens's colour key (the sheet covers the legend)
//   URL hash: #lens=registered_unemployment&periodo=2013-02 (`mes` is the month of the year of ext/month.js)
// trabajo.json loads the first time the dock opens; trabajo_<YYYY>.json the first time a month of that year is shown.
// The month rules live in series.js. The static map cache (A18, A26) is not touched: a month only swaps lens.values.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { esc, int, signedPct } from "../../format.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import * as S from "./series.js";

const FILE = "trabajo";
const MODE = "trabajo";
const LENSES = ["registered_unemployment", "affiliates"];
const HASH_KEY = "periodo";
const PLAY_MS = 900; // a year a step while it plays
const PAINT_GAP_MS = 120; // while the slider drags, the map repaints at most this often
const CHART = { w: 328, h: 120, top: 8, bottom: 18, left: 40, right: 6 };

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const lenses = LENSES.map((id) => app.lensById.get(id)).filter(Boolean);
  if (lenses.length !== LENSES.length) return;
  const n = app.w.grid.size;
  const latestValues = new Map(lenses.map((l) => [l, l.values])); // lenses.json's: the latest month
  const locale = country().locale;

  let doc = null, docLoad = null; // trabajo.json, its load
  const years = new Map(); // year → promise of its file (null when it failed)
  let month = null, wanted = null; // the month shown; a month the URL asked for before the data arrived
  let province = null; // the province of a clicked hex (INE code)
  let dock = null, token = 0, play = null, paintTimer = 0, paintRaf = 0, lastPaint = 0;

  const latest = () => doc.months.length - 1;
  const active = () => lenses.find((l) => l === app.state.lens) ?? null;
  const fmtMonth = (i) => S.monthText(doc.months[i], locale);

  // --- the month files and the lens values ----------------------------------------------------------------------
  function loadYear(i) {
    const name = S.yearFile(doc.months[i]);
    if (!years.has(name)) years.set(name, app.loadData(name).catch(() => null));
    return years.get(name);
  }

  async function paint() {
    lastPaint = performance.now();
    const my = month;
    if (my === latest()) {
      for (const l of lenses) l.values = latestValues.get(l);
    } else {
      const file = await loadYear(my);
      if (my !== month || !dock) return; // moved on meanwhile
      if (!file) {
        dock.querySelector("[data-note]").textContent = t("trabajo.loadYearError", { year: doc.months[my].slice(0, 4) });
        return;
      }
      const k = file.months.indexOf(doc.months[my]);
      for (const l of lenses) l.values = S.hexValues(doc.cells, S.decode(l.id, file[l.id][k]), n);
    }
    if (active()) app.refreshLens();
  }

  // Dock text follows the slider at once; the map at most every PAINT_GAP_MS, once a frame.
  function schedulePaint(final = false) {
    clearTimeout(paintTimer);
    cancelAnimationFrame(paintRaf);
    if (final) return paint();
    const wait = Math.max(0, PAINT_GAP_MS - (performance.now() - lastPaint));
    paintTimer = setTimeout(() => (paintRaf = requestAnimationFrame(paint)), wait);
  }

  function setMonth(i, { final = true, keepPlay = false } = {}) {
    if (!doc || i == null || i < 0 || i > latest()) return;
    if (!keepPlay) stop();
    if (i !== month) {
      month = i;
      update();
      app.hash.update();
    }
    schedulePaint(final);
  }

  // --- the panel ----------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, lenses, {
    mode: MODE, width: 360, label: t("trabajo.label"),
    open(d) {
      dock = d;
      dock.innerHTML = `<p class="muted">${esc(t("trabajo.loading"))}</p>`;
      open(++token);
    },
    close() {
      token++;
      stop();
      clearTimeout(paintTimer);
      cancelAnimationFrame(paintRaf);
      for (const l of lenses) l.values = latestValues.get(l);
      month = wanted = province = null;
      dock = null;
    },
  });

  async function open(my) {
    docLoad ??= app.loadData(FILE).catch(() => null);
    const data = await docLoad;
    if (my !== token) return; // closed meanwhile
    if (!data?.months?.length) {
      docLoad = null; // try again next time
      dock.innerHTML = `<p class="muted">${esc(t("trabajo.loadError"))}</p>`;
      return;
    }
    doc = data;
    month = wanted != null ? S.parsePeriod(wanted, doc.months) : month ?? latest();
    wanted = null;
    build();
    update();
    schedulePaint(true);
    app.hash.update();
  }

  // Switching between the two lenses keeps the month (paint() gives both the month's values): the dock follows.
  app.on("lens", (l) => {
    if (doc && dock && lenses.includes(l)) update();
  });

  // A month in a link opens the panel, unless the link names another lens; before the data arrives only the form of
  // the value can be checked (S.isMonth), after it the month must be in the series (else the latest).
  app.hash.register(HASH_KEY, {
    get: () => (!panel.dock ? null : doc && month != null ? (month === latest() ? null : doc.months[month]) : wanted),
    set(v) {
      if (v == null || !S.isMonth(v)) return;
      const l = app.hash.value("lens");
      if (l != null && !LENSES.includes(l)) return;
      if (!doc) {
        wanted = v;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      if (app.mode !== MODE) app.setMode(MODE);
      setMonth(S.parsePeriod(v, doc.months));
    },
  });

  // A click on a hex (the map's own selection goes on) shows its province's line in the dock.
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || ev.state == null) return false;
    province = app.w.raw.states[ev.state]?.fips ?? null;
    renderProvince();
    return false;
  });

  // --- play: a year at a time on the same month ----------------------------------------------------------------------
  const stopOnInput = (e) => {
    if (e.target?.closest?.("[data-play]")) return;
    stop();
  };
  function start() {
    if (!doc) return;
    const steps = S.playFrom(month, doc.months.length);
    let k = 0;
    const step = () => {
      if (!play) return;
      setMonth(steps[k++], { keepPlay: true });
      if (k >= steps.length) return stop();
      play.timer = setTimeout(step, PLAY_MS);
    };
    play = { timer: 0 };
    for (const ev of ["pointerdown", "keydown", "wheel"]) addEventListener(ev, stopOnInput, { capture: true });
    step();
    syncPlay();
  }
  function stop() {
    if (!play) return;
    clearTimeout(play.timer);
    play = null;
    for (const ev of ["pointerdown", "keydown", "wheel"]) removeEventListener(ev, stopOnInput, { capture: true });
    syncPlay();
  }
  function syncPlay() {
    const b = dock?.querySelector("[data-play]");
    if (!b) return;
    b.setAttribute("aria-pressed", String(!!play));
    b.textContent = play ? `■ ${t("trabajo.stop")}` : `▶ ${t("trabajo.play")}`;
  }

  // --- the dock --------------------------------------------------------------------------------------------------
  const lensOn = () => active() ?? lenses[0];
  const series = () => doc.series[lensOn().id];

  function build() {
    if (!dock) return;
    const first = doc.months[0].slice(0, 4), last = doc.months[latest()].slice(0, 4);
    const btn = (attr, step, key, glyph) =>
      `<button type="button" class="icon-btn" ${attr}="${step}" aria-label="${esc(t(key))}" title="${esc(t(key))}">${glyph}</button>`;
    dock.innerHTML = `
      <div class="em-top">${panelHead(t("trabajo.title", { month: fmtMonth(month) }), t("trabajo.close"))}
      <div class="em-time">
        <input type="range" class="em-slider" min="0" max="${latest()}" step="1" aria-label="${esc(t("trabajo.slider"))}">
        <div class="em-steps">
          ${btn("data-year", -1, "trabajo.prevYear", "«")}${btn("data-step", -1, "trabajo.prev", "‹")}
          ${btn("data-step", 1, "trabajo.next", "›")}${btn("data-year", 1, "trabajo.nextYear", "»")}
          <button type="button" class="em-btn" data-play aria-pressed="false" title="${esc(t("trabajo.playTitle", { first, last }))}"></button>
          <button type="button" class="em-btn" data-latest>${esc(t("trabajo.latest"))}</button>
        </div>
      </div></div>
      ${panelKey()}
      <p class="em-big"><span class="em-where muted">${esc(t("trabajo.spain"))}</span> <b data-rate></b> <span data-count></span></p>
      <p class="muted" data-yoy></p>
      <figure class="em-chart">${chartSvg()}<figcaption class="muted" data-caption></figcaption></figure>
      <section class="em-res" data-prov hidden></section>
      <p class="em-note muted" data-note></p>
      <p class="em-note muted" data-notes></p>`;
    const slider = dock.querySelector(".em-slider");
    slider.oninput = () => setMonth(+slider.value, { final: false });
    slider.onchange = () => setMonth(+slider.value);
    slider.onkeydown = (e) => {
      const i = { ArrowRight: month + 1, ArrowUp: month + 1, ArrowLeft: month - 1, ArrowDown: month - 1,
        PageUp: S.stepYear(month, 1, doc.months.length), PageDown: S.stepYear(month, -1, doc.months.length),
        Home: 0, End: latest() }[e.key];
      if (i == null) return;
      e.preventDefault();
      setMonth(S.stepMonth(i, 0, doc.months.length));
    };
    dock.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => setMonth(S.stepMonth(month, +b.dataset.step, doc.months.length))));
    dock.querySelectorAll("[data-year]").forEach((b) => (b.onclick = () => setMonth(S.stepYear(month, +b.dataset.year, doc.months.length))));
    dock.querySelector("[data-latest]").onclick = () => setMonth(latest());
    dock.querySelector("[data-play]").onclick = () => (play ? stop() : start());
    syncPlay();
    const svg = dock.querySelector(".em-chart svg");
    svg.onclick = (e) => {
      const box = svg.getBoundingClientRect();
      const x = ((e.clientX - box.left) / box.width) * CHART.w;
      setMonth(S.stepMonth(Math.round(((x - CHART.left) / (CHART.w - CHART.left - CHART.right)) * latest()), 0, doc.months.length));
    };
  }

  // Spain's counts (and a province's, scaled to Spain's axis on its own: each line is drawn on its own maximum).
  const cx = (i) => CHART.left + (i / Math.max(1, latest())) * (CHART.w - CHART.left - CHART.right);
  const cy = (v, max) => CHART.top + (1 - v / max) * (CHART.h - CHART.top - CHART.bottom);
  const path = (values, max) => values.map((v, i) => (v == null ? "" : `${i && values[i - 1] != null ? "L" : "M"}${cx(i).toFixed(1)},${cy(v, max).toFixed(1)}`)).join("");
  const top = (values) => Math.max(1, ...values.filter((v) => v != null)) * 1.05;

  function chartSvg() {
    return `<svg viewBox="0 0 ${CHART.w} ${CHART.h}" role="img" aria-label="${esc(t("trabajo.chart"))}">
      <g data-grid></g><path class="em-line" data-line d=""/><path class="em-res-line" data-prov-line d=""/>
      <line class="em-cursor" data-cursor y1="${CHART.top}" y2="${CHART.h - CHART.bottom}"/><circle class="em-dot" data-dot r="3.5"/></svg>`;
  }

  function drawChart() {
    const s = series(), max = top(s.nation);
    const q = (sel) => dock.querySelector(sel);
    const ticks = [0.5, 1].map((p) => `<line class="em-grid" x1="${CHART.left}" x2="${CHART.w - CHART.right}" y1="${cy(p * max / 1.05, max)}" y2="${cy(p * max / 1.05, max)}"/>
      <text class="em-axis" x="${CHART.left - 4}" y="${cy(p * max / 1.05, max) + 3}" text-anchor="end">${esc(compactCount(p * max / 1.05))}</text>`);
    const decades = [];
    doc.months.forEach((m, i) => { if (m.endsWith("-01") && +m.slice(0, 4) % 5 === 0) decades.push(`<text class="em-axis" x="${cx(i)}" y="${CHART.h - 4}" text-anchor="middle">${m.slice(0, 4)}</text>`); });
    q("[data-grid]").innerHTML = ticks.join("") + decades.join("");
    q("[data-line]").setAttribute("d", path(s.nation, max));
  }
  const compactCount = (v) => (v >= 1e6 ? `${(v / 1e6).toLocaleString(locale, { maximumFractionDigits: 1 })} M` : int(Math.round(v / 1e3)) + " k");

  let drawnFor = null; // the lens the chart was drawn for
  function update() {
    if (!dock || !doc || !dock.querySelector("[data-rate]")) return;
    const q = (sel) => dock.querySelector(sel);
    const lens = lensOn(), s = series();
    q(".lens-panel-head h2").textContent = t("trabajo.title", { month: fmtMonth(month) });
    const slider = q(".em-slider");
    slider.value = String(month);
    slider.setAttribute("aria-valuetext", fmtMonth(month));
    if (drawnFor !== lens) {
      drawChart();
      drawnFor = lens;
      panel.updateKey(lens, lens.unit);
      q("[data-caption]").textContent = t(`trabajo.chart.${lens.id}`);
    }
    const rate = s.national[month];
    q("[data-rate]").textContent = rate == null ? "–" : rate.toLocaleString(locale, { minimumFractionDigits: lens.decimals ?? 0, maximumFractionDigits: lens.decimals ?? 0 });
    q("[data-count]").textContent = t(`trabajo.count.${lens.id}`, { n: int(s.nation[month]) });
    const y = S.yearOnYear(s.nation, month);
    q("[data-yoy]").textContent = y ? t("trabajo.yoy", { month: fmtMonth(month - 12), n: int(y.before), diff: `${y.diff >= 0 ? "+" : "−"}${int(Math.abs(y.diff))}`, share: signedPct(y.share) })
      : t("trabajo.noYoy");
    const max = top(s.nation);
    const cur = q("[data-cursor]");
    cur.setAttribute("x1", cx(month));
    cur.setAttribute("x2", cx(month));
    const dot = q("[data-dot]");
    dot.setAttribute("cx", cx(month));
    dot.setAttribute("cy", s.nation[month] == null ? -10 : cy(s.nation[month], max));
    q("[data-note]").textContent = "";
    q("[data-notes]").textContent = notes(lens);
    renderProvince();
  }

  function notes(lens) {
    const m = doc.months[month], out = [];
    if (m >= doc.denominator_break.slice(0, 7)) out.push(t("trabajo.note.census"));
    else out.push(t("trabajo.note.padron"));
    if (lens.id === "registered_unemployment" && doc.suppressed_from && m >= doc.suppressed_from) out.push(t("trabajo.note.suppressed"));
    if (lens.id === "affiliates" && doc.lower_bound_from && m >= doc.lower_bound_from) out.push(t("trabajo.note.lowerBound"));
    return out.join(" ");
  }

  function renderProvince() {
    if (!dock || !doc) return;
    const el = dock.querySelector("[data-prov]"), line = dock.querySelector("[data-prov-line]");
    const counts = province ? series().provinces[province] : null;
    if (!counts) {
      el.hidden = true;
      line.setAttribute("d", "");
      return;
    }
    const name = app.w.raw.states.find((st) => st.fips === province)?.name ?? province;
    const y = S.yearOnYear(counts, month);
    el.hidden = false;
    line.setAttribute("d", path(counts, top(counts)));
    el.innerHTML = `<h3 class="em-h3">${esc(name)}
        <button type="button" class="icon-btn em-res-close" data-unprov aria-label="${esc(t("trabajo.prov.close"))}">✕</button></h3>
      <p>${esc(t(`trabajo.prov.${lensOn().id}`, { n: int(counts[month]) }))}</p>
      <p class="muted">${esc(y ? t("trabajo.yoyShort", { diff: `${y.diff >= 0 ? "+" : "−"}${int(Math.abs(y.diff))}`, share: signedPct(y.share) }) : t("trabajo.noYoy"))}</p>
      <p class="muted em-legend"><i class="em-key em-key-res"></i>${esc(t("trabajo.prov.line"))}</p>`;
    el.querySelector("[data-unprov]").onclick = () => {
      province = null;
      renderProvince();
    };
  }
}
