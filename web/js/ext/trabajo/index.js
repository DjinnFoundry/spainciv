// Registered unemployment and Social Security affiliations month by month since January 2006, on a map whose data
// has trabajo.json (Spain; pipeline/build/spain_trabajo.py, DECISIONS E141-E143).
//
//   lenses "registered_unemployment" and "affiliates" come from lenses.json with the latest month; this extension
//     swaps their values, heading (the legend's title and the tooltip name the month), national and period for the
//     chosen month, and puts lenses.json's back on close. The colour scale is the same in every month (trabajo.json
//     `domain`).
//   mode "trabajo" (app/lensPanel.js: opens and closes with either lens, also from a link that names one): the left
//     dock with the month slider, steps of a month and of a year, a play that goes a year at a time on the same month
//     (so the seasons do not drive the change), Spain's rate and count for the month against the same month a year
//     earlier, Spain's line and a clicked hex's province's line, both per 100 residents aged 15–64 on one axis, and on
//     phones the lens's colour key (the sheet covers the legend). On a phone a tap on a hex only picks the province:
//     the city sheet would cover the dock.
//   URL hash: #lens=registered_unemployment&periodo=2013-02 (`mes` is the month of the year of ext/month.js); one of
//     the lenses without `periodo` is the latest month
// trabajo.json loads the first time the dock opens; trabajo_<YYYY>.json the first time a month of that year is shown
// (the dock says so and is aria-busy meanwhile; a play waits for it and fetches the next year ahead; a failed file is
// tried again the next time). The month rules live in series.js. The static map cache (A18, A26) is not touched: a
// month only swaps lens.values.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { esc, int, signedPct } from "../../format.js";
import { landCells } from "../../hex.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import * as S from "./series.js";

const FILE = "trabajo";
const MODE = "trabajo";
const LENSES = ["registered_unemployment", "affiliates"];
const HASH_KEY = "periodo";
const PLAY_MS = 900; // a year a step while it plays at ×1 (after the year's file is in; playback.js)
const PAINT_GAP_MS = 120; // while the slider drags, the map repaints at most this often
const CHART = { w: 328, h: 120, top: 8, bottom: 18, left: 34, right: 6 };
const MONTH_KEYS = ["values", "heading", "national", "period"]; // what a month changes on a lens
const FROM_ZERO = new Set(["registered_unemployment"]); // the chart's axis from 0; the affiliations sit far from it

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const lenses = LENSES.map((id) => app.lensById.get(id)).filter(Boolean);
  if (lenses.length !== LENSES.length) return;
  const n = app.w.grid.size, cells = landCells(app.w.raw.owner); // the year files' rows (A467)
  // lenses.json's month; the values of a lens that keeps them in a file of its own (app.lensValues) join when the dock
  // first opens.
  const latestOf = new Map(lenses.map((l) => [l, Object.fromEntries(MONTH_KEYS.map((k) => [k, l[k]]))]));
  const locale = country().locale;

  let doc = null, docLoad = null; // trabajo.json, its load
  const years = new Map(); // year file → promise of it (dropped when it fails, so the next try loads it again)
  const loaded = new Set(); // the year files in
  let month = null, wanted = null; // the month shown; a month the URL asked for before the data arrived
  let province = null; // the province of a clicked hex (INE code)
  let dock = null, token = 0, paintTimer = 0, paintRaf = 0, lastPaint = 0;
  let axis = null, drawnFor = null, keyFor = null; // the chart's axis, the lens and province it and the key were drawn for

  const latest = () => doc.months.length - 1;
  const active = () => lenses.find((l) => l === app.state.lens) ?? null;
  const fmtMonth = (i) => S.monthText(doc.months[i], locale);
  const ours = (id) => LENSES.includes(id);

  // --- the month files and the lens values ----------------------------------------------------------------------
  function loadYear(i) {
    const name = S.yearFile(doc.months[i]);
    if (!years.has(name)) {
      years.set(name, app.loadData(name).then((f) => (loaded.add(name), f), () => (years.delete(name), null)));
    }
    return years.get(name);
  }

  function restore() {
    for (const l of lenses) if (latestOf.get(l).values) Object.assign(l, latestOf.get(l));
  }

  function setBusy(year) {
    if (!dock) return;
    if (year) dock.setAttribute("aria-busy", "true");
    else dock.removeAttribute("aria-busy");
    const note = dock.querySelector("[data-note]");
    if (note) note.textContent = year ? t("trabajo.loadingYear", { year }) : "";
  }

  // The map, the legend and the tooltip change together, once the month's values are in. Resolves false when the
  // year's file failed, true otherwise (also when the month moved on meanwhile).
  async function paint() {
    lastPaint = performance.now();
    const my = month;
    if (my === latest()) {
      restore();
    } else {
      const name = S.yearFile(doc.months[my]), year = doc.months[my].slice(0, 4);
      if (!loaded.has(name)) setBusy(year);
      const file = await loadYear(my);
      if (my !== month || !dock) return true; // moved on meanwhile
      setBusy(null);
      if (!file) {
        dock.querySelector("[data-note]").textContent = t("trabajo.loadYearError", { year });
        return false;
      }
      const k = file.months.indexOf(doc.months[my]);
      for (const l of lenses) {
        l.values = S.hexValues(cells, S.decode(l.id, file[l.id][k]), n);
        l.heading = `${l.name} · ${fmtMonth(my)}`;
        l.national = doc.series[l.id].national[my];
        l.period = doc.months[my];
      }
    }
    setBusy(null);
    if (active()) app.refreshLens();
    return true;
  }

  // Dock text follows the slider at once; the map at most every PAINT_GAP_MS, once a frame.
  function schedulePaint(final = false) {
    clearTimeout(paintTimer);
    cancelAnimationFrame(paintRaf);
    if (final) return paint();
    const wait = Math.max(0, PAINT_GAP_MS - (performance.now() - lastPaint));
    paintTimer = setTimeout(() => (paintRaf = requestAnimationFrame(paint)), wait);
    return Promise.resolve(true);
  }

  function setMonth(i, { final = true, keepPlay = false } = {}) {
    if (!doc || i == null || i < 0 || i > latest()) return Promise.resolve(true);
    if (!keepPlay) stop();
    if (i !== month) {
      month = i;
      update();
      app.hash.update();
    }
    return schedulePaint(final);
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
      restore();
      month = wanted = province = drawnFor = keyFor = null;
      dock = null;
    },
  });

  async function open(my) {
    docLoad ??= Promise.all([app.loadData(FILE).catch(() => null), app.lensValues(lenses)]).then(([d, values]) => {
      if (values.some((v) => !v)) return null;
      lenses.forEach((l, i) => (latestOf.get(l).values ??= values[i]));
      return d;
    });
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
  // the value can be checked (S.isMonth), after it the month must be in the series (else the latest). One of the
  // lenses without a month (a link, or Back to an entry without one) is the latest month.
  app.hash.register(HASH_KEY, {
    get: () => (!panel.dock ? null : doc && month != null ? (month === latest() ? null : doc.months[month]) : wanted),
    set(v) {
      const l = app.hash.value("lens");
      const asked = S.isMonth(v) ? v : null;
      if (l != null ? !ours(l) : asked == null) return;
      if (!doc) wanted = asked;
      if (app.mode !== MODE) app.setMode(MODE);
      if (doc) setMonth(asked == null ? latest() : S.parsePeriod(asked, doc.months));
    },
  });

  // A click on a hex shows its province's line in the dock. The map's own selection goes on, but on a phone, where
  // the city sheet would cover the dock: there the tap only picks the province.
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || ev.state == null) return false;
    province = app.w.raw.states[ev.state]?.fips ?? null;
    renderProvince();
    if (!app.isMobile()) return false;
    dock?.querySelector("[data-prov]").scrollIntoView?.({ block: "nearest", behavior: "smooth" });
    return true;
  });

  // --- play: a year at a time on the same month ----------------------------------------------------------------------
  // The year's file is in before the wait starts (a failed one stops the play); the next year's is fetched ahead.
  let steps = [], k = 0;
  const player = makePlayer({
    ms: PLAY_MS,
    async step(i) {
      const ok = await setMonth(i, { keepPlay: true });
      if (ok && k < steps.length) loadYear(steps[k]);
      return ok;
    },
    sync: () => syncPlay(),
  });
  function start() {
    if (!doc) return;
    steps = S.playFrom(month, doc.months.length);
    k = 0;
    player.start({ next: () => steps[k++] ?? null, last: () => k >= steps.length });
  }
  const stop = player.stop;
  const syncPlay = () => syncPlayControl(dock, player.on, t("trabajo.play"));

  // --- the dock --------------------------------------------------------------------------------------------------
  const lensOn = () => active() ?? lenses[0];
  const series = () => doc.series[lensOn().id];
  const fmtRate = (v, lens) => v == null ? "–"
    : v.toLocaleString(locale, { minimumFractionDigits: lens.decimals ?? 0, maximumFractionDigits: lens.decimals ?? 0 });

  function build() {
    if (!dock) return;
    const first = doc.months[0].slice(0, 4), last = doc.months[latest()].slice(0, 4);
    const btn = (attr, step, key, glyph) =>
      `<button type="button" class="icon-btn" ${attr}="${step}" aria-label="${esc(t(key))}" title="${esc(t(key))}">${glyph}</button>`;
    dock.innerHTML = `
      <div class="wk-top">${panelHead(t("trabajo.title", { month: fmtMonth(month) }), t("trabajo.close"))}
      <div class="em-time">
        <input type="range" class="wk-slider" min="0" max="${latest()}" step="1" aria-label="${esc(t("trabajo.slider"))}">
        <div class="wk-steps">
          ${btn("data-year", -1, "trabajo.prevYear", "«")}${btn("data-step", -1, "trabajo.prev", "‹")}
          ${btn("data-step", 1, "trabajo.next", "›")}${btn("data-year", 1, "trabajo.nextYear", "»")}
          ${playControl({ cls: "wk-btn", title: t("trabajo.playTitle", { first, last }) })}
          <button type="button" class="wk-btn" data-latest>${esc(t("trabajo.latest"))}</button>
        </div>
      </div></div>
      ${panelKey()}
      <p class="wk-big"><span class="wk-where muted">${esc(t("trabajo.spain"))}</span> <b data-rate></b> <span data-count></span></p>
      <p class="muted" data-yoy></p>
      <p class="muted wk-note" data-published></p>
      <figure class="wk-chart">${chartSvg()}<figcaption class="muted" data-caption></figcaption></figure>
      <section class="em-res" data-prov hidden></section>
      <p class="muted wk-note" data-prov-hint>${esc(t("trabajo.prov.hint"))}</p>
      <p class="wk-note muted" data-note aria-live="polite"></p>
      <p class="wk-note muted" data-notes></p>`;
    const slider = dock.querySelector(".wk-slider");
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
    bindPlayControl(dock, { toggle: () => (player.on ? stop() : start()) });
    syncPlay();
    const svg = dock.querySelector(".wk-chart svg");
    svg.onclick = (e) => {
      const box = svg.getBoundingClientRect();
      const x = ((e.clientX - box.left) / box.width) * CHART.w;
      setMonth(S.stepMonth(Math.round(((x - CHART.left) / (CHART.w - CHART.left - CHART.right)) * latest()), 0, doc.months.length));
    };
  }

  // Spain's rate per 100 residents aged 15–64 and a province's, on one axis of round numbers: from 0 for the
  // unemployment, from the step below the least value for the affiliations (said under the chart).
  const cx = (i) => CHART.left + (i / Math.max(1, latest())) * (CHART.w - CHART.left - CHART.right);
  const cy = (v) => CHART.top + (1 - (v - axis.lo) / (axis.hi - axis.lo)) * (CHART.h - CHART.top - CHART.bottom);
  const path = (values) => values.map((v, i) => (v == null ? "" : `${i && values[i - 1] != null ? "L" : "M"}${cx(i).toFixed(1)},${cy(v).toFixed(1)}`)).join("");
  const spainRates = () => S.rates(series().nation, doc.residents.nation, doc.months);
  const provinceRates = () => province && series().provinces[province]
    ? S.rates(series().provinces[province], doc.residents.provinces[province], doc.months) : null;

  function chartSvg() {
    return `<svg viewBox="0 0 ${CHART.w} ${CHART.h}" role="img" aria-label="${esc(t("trabajo.chart"))}">
      <g data-grid></g><path class="em-line" data-line d=""/><path class="em-res-line" data-prov-line d=""/>
      <line class="wk-cursor" data-cursor y1="${CHART.top}" y2="${CHART.h - CHART.bottom}"/><circle class="em-dot" data-dot r="3.5"/></svg>`;
  }

  function drawChart() {
    const lens = lensOn(), spain = spainRates(), prov = provinceRates();
    const key = `${lens.id}|${prov ? province : ""}`;
    if (drawnFor === key) return;
    drawnFor = key;
    axis = S.niceAxis([...spain, ...(prov ?? [])], FROM_ZERO.has(lens.id));
    const q = (sel) => dock.querySelector(sel);
    const ticks = axis.ticks.map((v) => `<line class="wk-grid" x1="${CHART.left}" x2="${CHART.w - CHART.right}" y1="${cy(v)}" y2="${cy(v)}"/>
      <text class="wk-axis" x="${CHART.left - 4}" y="${cy(v) + 3}" text-anchor="end">${esc(v.toLocaleString(locale))}</text>`);
    const fives = [];
    doc.months.forEach((m, i) => { if (m.endsWith("-01") && +m.slice(0, 4) % 5 === 0) fives.push(`<text class="wk-axis" x="${cx(i)}" y="${CHART.h - 4}" text-anchor="middle">${m.slice(0, 4)}</text>`); });
    q("[data-grid]").innerHTML = ticks.join("") + fives.join("");
    q("[data-line]").setAttribute("d", path(spain));
    q("[data-prov-line]").setAttribute("d", prov ? path(prov) : "");
    q("[data-caption]").textContent = t(`trabajo.chart.${lens.id}`)
      + (axis.lo ? " " + t("trabajo.chart.base", { v: axis.lo.toLocaleString(locale) }) : "");
  }

  function update() {
    if (!dock || !doc || !dock.querySelector("[data-rate]")) return;
    const q = (sel) => dock.querySelector(sel);
    const lens = lensOn(), s = series();
    q(".lens-panel-head h2").textContent = t("trabajo.title", { month: fmtMonth(month) });
    const slider = q(".wk-slider");
    slider.value = String(month);
    slider.setAttribute("aria-valuetext", fmtMonth(month));
    if (keyFor !== lens) {
      keyFor = lens;
      panel.updateKey(lens, lens.unit);
    }
    q("[data-rate]").textContent = fmtRate(s.national[month], lens);
    q("[data-count]").textContent = t(`trabajo.count.${lens.id}`, { n: int(s.nation[month]) });
    const y = S.yearOnYear(s.nation, month);
    q("[data-yoy]").textContent = y ? t("trabajo.yoy", { month: fmtMonth(month - 12), n: int(y.before), diff: `${y.diff >= 0 ? "+" : "−"}${int(Math.abs(y.diff))}`, share: signedPct(y.share) })
      : t("trabajo.noYoy");
    const total = lens.id === "affiliates" ? doc.published?.affiliates?.[month] : null;
    q("[data-published]").textContent = total ? t("trabajo.published", { total: int(total), gap: int(total - s.nation[month]) }) : "";
    q("[data-published]").hidden = !total;
    q("[data-notes]").textContent = notes(lens);
    renderProvince();
  }

  // The month on the chart, on the axis drawChart() last set (a province can change it).
  function drawCursor() {
    const cur = dock.querySelector("[data-cursor]"), dot = dock.querySelector("[data-dot]"), r = spainRates()[month];
    cur.setAttribute("x1", cx(month));
    cur.setAttribute("x2", cx(month));
    dot.setAttribute("cx", cx(month));
    dot.setAttribute("cy", r == null ? -10 : cy(r));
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
    const el = dock.querySelector("[data-prov]");
    const lens = lensOn(), counts = province ? series().provinces[province] : null;
    drawChart();
    drawCursor();
    dock.querySelector("[data-prov-hint]").hidden = !!counts;
    if (!counts) {
      el.hidden = true;
      return;
    }
    const name = app.w.raw.states.find((st) => st.fips === province)?.name ?? province;
    const y = S.yearOnYear(counts, month), rate = provinceRates()[month];
    el.hidden = false;
    el.innerHTML = `<h3 class="wk-h3">${esc(name)}
        <button type="button" class="icon-btn em-res-close" data-unprov aria-label="${esc(t("trabajo.prov.close"))}">✕</button></h3>
      <p><b>${esc(fmtRate(rate, lens))}</b> ${esc(t(`trabajo.count.${lens.id}`, { n: int(counts[month]) }))}</p>
      <p class="muted">${esc(y ? t("trabajo.yoyShort", { diff: `${y.diff >= 0 ? "+" : "−"}${int(Math.abs(y.diff))}`, share: signedPct(y.share) }) : t("trabajo.noYoy"))}</p>
      <p class="muted em-legend"><i class="em-key em-key-res"></i>${esc(t("trabajo.prov.line"))}</p>`;
    el.querySelector("[data-unprov]").onclick = () => {
      province = null;
      renderProvince();
    };
  }
}
