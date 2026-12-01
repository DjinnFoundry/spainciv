// COVID-19 by province, week by week, on a map whose data has covid.json (Spain): what RENAVE was notified, with no
// model and no estimate (DECISIONS E237-E239).
//
//   lenses covid_casos, covid_hosp, covid_def in the lens picker (Riesgos / Hazards), after the reservoirs: each land
//     hex takes its province's weekly cases, hospital admissions or deaths per 100,000 (Padrón of the week's year), on
//     one fixed log scale per measure; cases end the week of 21 March 2022 and are null after it (null_label, set
//     once covid.json is in, says why: before that every value is null because nothing is loaded)
//   mode "covid" (app/lensPanel.js: opens and closes with any of the three): the left dock with the week control
//     (../week.js), the three measures, on phones the lens's colour key, Spain that week (count, rate and, for cases,
//     the 14-day indicator), Spain's line with the two dated rule changes, the 52 provinces from highest to lowest
//     (hover highlights one, a click flies to it) and the notes on dates, residence, records without a province and
//     population
//   URL hash: #lens=covid_hosp&semana=2020-03-23; `semana` is ../week.js's, read here only when the link's lens is one
//     of these three; a day inside a week is that week; without it the panel opens on the opened lens's national peak
// covid.json loads the first time a lens opens. A new week repaints only the lens on screen (52 rates, one pass over
// the hexes, refreshLens); while the slider drags, ../week.js's painter throttles it.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, fixed, int } from "../../format.js";
import { bindWeekControls, parseWeek, isoDay, syncWeekControls, weekControls, weekHash, weekPainter } from "../week.js";
import { player as makePlayer, syncPlayControl } from "../playback.js";
import * as S from "./series.js";

const FILE = "covid";
const MODE = "covid";
const LENS_ID = { cases: "covid_casos", hosp: "covid_hosp", deaths: "covid_def" };
const EMOJI = { cases: "🦠", hosp: "🏥", deaths: "🕯️" };
const PLAY_MS = 400; // a week a step while "week by week" plays
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view
// One purple (OKLCH hue 302), no alarm red. Lightness rises evenly from 0.34 to 0.80 and chroma from 0.015 to 0.155:
// the low end is a dark near-grey, so a zero week or one under the domain's floor (which take it) looks quiet on the
// dark map, and the most weight goes to the highest rates. No-data grey (#55534d) is lighter than it. DECISIONS E237.
const RAMP = ["#39363f", "#514663", "#6a558a", "#8565b2", "#9f76d7", "#b88cf6", "#cfa6ff"];
const CHART = { w: 328, h: 120, top: 14, bottom: 18, left: 34, right: 6 };
const PAGE = "https://web.archive.org/web/20250102182947/https://cnecovid.isciii.es/covid19/";
const METADATA = "https://web.archive.org/web/20220729220228id_/https://cnecovid.isciii.es/covid19/resources/"
  + "metadata_casos_hosp_uci_def_sexo_edad_provres.pdf";

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const provinceOf = (i) => (i >= 0 && w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null);
  const provinceName = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  // A day as the locale writes it, with its month and year unless the week's other end shares them ("del 10 al 16 de
  // enero de 2022", "del 30 de marzo al 5 de abril de 2020").
  const fmtDay = (iso, { month = true, year = true } = {}) => new Intl.DateTimeFormat(country().locale,
    { day: "numeric", ...(month ? { month: "long" } : {}), ...(year ? { year: "numeric" } : {}), timeZone: "UTC" })
    .format(new Date(iso + "T00:00:00Z"));
  const countText = (c) => t(`covid.count.${measure}`, { n: c, count: int(c) });
  const rateText = (r) => (r == null ? "–" : t("covid.rate", { rate: fixed(r, 1) }));

  const after = app.lensById.get("embalses")?.id ?? app.lensById.get("wildfires")?.id;
  const group = app.lensById.get(after)?.group ?? "hazards";
  const lenses = new Map(S.MEASURES.map((m) => [m, {
    id: LENS_ID[m], group, name: t(`covid.lens.${m}`), emoji: EMOJI[m], format: "float", decimals: 1, round_ticks: true,
    scale: "log", domain: null, higher_is: "neutral", unit: t("covid.unit"), source: "isciii_covid",
    description: t(`covid.desc.${m}`), scale_text: t("covid.scale"), ramp: RAMP, values: new Array(n).fill(null),
    heading: t("covid.loading"),
  }]));
  let prev = after;
  for (const lens of lenses.values()) {
    app.addLens(lens, { after: prev });
    prev = lens.id;
  }
  const measureOf = (l) => S.MEASURES.find((m) => lenses.get(m) === l) ?? null;
  const ids = [...lenses.values()].map((l) => l.id);

  let doc = null, codes = [], cells = null, byCode = new Map(); // covid.json; province codes; hex → province; cells
  let measure = "hosp", week = null, wanted = null, token = 0, mark = null;
  let dock = null, charted = null; // the measure whose line the chart has drawn

  const latest = () => doc.weeks.length - 1;
  // The last week the measure has: cases stop at cases_until, so their "last week" and "week by week" stop there.
  const lastOf = (m) => (m === "cases" ? doc.cases_until : latest());
  const weekText = (k) => {
    const from = doc.weeks[k], to = S.weekEnd(doc, k);
    const year = from.slice(0, 4) !== to.slice(0, 4), month = year || from.slice(5, 7) !== to.slice(5, 7);
    return t("covid.week", { from: fmtDay(from, { month, year }), to: fmtDay(to) });
  };

  // --- the lenses -------------------------------------------------------------------------------------------------
  const heading = () => t("covid.heading", { what: t(`covid.view.${measure}`), week: weekText(week) });
  function draw() {
    const lens = lenses.get(measure);
    S.hexValues(doc, measure, week, cells, codes, lens.values);
    lens.heading = heading();
    if (app.state.lens === lens) app.refreshLens();
  }
  const painter = weekPainter(draw);

  function tip(i) {
    const code = provinceOf(i);
    if (!code || !doc) return null;
    const f = S.figure(doc, measure, week, code);
    if (f.count == null) return null;
    const lines = [countText(f.count)]; // the core tooltip already gives the province, the rate and the week (heading)
    if (measure === "cases") {
      const ia = S.incidence14(doc, week, code);
      if (ia != null) lines.push(t("covid.ia14", { rate: fixed(ia, 1) }));
    }
    return lines;
  }
  for (const lens of lenses.values()) lens.tip = tip;

  // --- the panel --------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, [...lenses.values()], {
    mode: MODE, width: 360, label: t("covid.mode"), pick: () => lenses.get(measure),
    open(d) {
      dock = d;
      dock.innerHTML = `<p class="muted">${esc(t("covid.loading"))}</p>`;
      load(++token);
    },
    close() {
      token++;
      player.stop();
      painter.cancel();
      if (mark && app.state.highlight === mark) app.setHighlight(null);
      mark = null;
      wanted = null;
      week = null; // a later opening without a week in its link starts on its lens's peak
      dock = null;
    },
  });

  async function load(my) {
    const data = await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    if (!data?.weeks?.length) {
      dock.innerHTML = `<p class="muted">${esc(t("covid.loadError"))}</p>`;
      return;
    }
    if (!doc) {
      doc = data;
      codes = Object.keys(doc.provinces);
      cells = S.cellIndex(n, provinceOf, codes);
      byCode = new Map(codes.map((c) => [c, []]));
      cells.forEach((j, i) => j >= 0 && byCode.get(codes[j]).push(i));
      doc.peaks = Object.fromEntries(S.MEASURES.map((m) => [m, S.peak(doc, m)]));
      doc.lines = Object.fromEntries(S.MEASURES.map((m) => [m, S.nationalLine(doc, m)]));
      doc.tops = Object.fromEntries(S.MEASURES.map((m) => [m, Math.max(...doc.lines[m].filter((v) => v != null))]));
      for (const [m, lens] of lenses) lens.domain = doc.domains[m];
      lenses.get("cases").null_label = t("covid.none.cases");
    }
    measure = measureOf(app.state.lens) ?? measure;
    const asked = wanted != null ? parseWeek(wanted, doc.weeks, 7) : null;
    wanted = null;
    week = asked ?? week ?? doc.peaks[measure];
    build();
    update();
    painter.now();
    app.hash.update();
  }

  // Another of the three lenses (a tab, the picker, Back): same week, the new measure.
  app.on("lens", (l) => {
    const m = measureOf(l);
    if (!m || m === measure) return;
    measure = m;
    if (doc && dock?.querySelector("[data-provinces]")) {
      update();
      painter.now();
    }
  });

  function setWeek(k, { final = true, keepPlay = false } = {}) {
    if (!doc || k == null || k < 0 || k > latest()) return;
    if (!keepPlay) player.stop();
    if (k !== week) {
      week = k;
      update();
      app.hash.update();
    }
    painter.schedule(final);
  }

  weekHash(app).page({
    get: () => (!panel.dock ? null : doc && week != null ? doc.weeks[week] : wanted),
    set(v) {
      if (v == null || !isoDay(v) || !ids.includes(app.hash.value("lens"))) return; // the reservoirs' week otherwise
      if (!doc) {
        wanted = v;
        return;
      }
      const k = parseWeek(v, doc.weeks, 7);
      if (k != null) setWeek(k);
    },
  });

  // --- week by week -----------------------------------------------------------------------------------------------
  // From the week shown to the measure's last, PLAY_MS a step at ×1 (playback.js; from the first when it is there or
  // past it); any input outside the control stops it.
  const player = makePlayer({ ms: PLAY_MS, step: (k) => setWeek(k, { keepPlay: true }), sync: (on) => syncPlay(on) });
  const syncPlay = (on = player.on) => syncPlayControl(dock, on, t("covid.play"));
  function toggle() {
    if (player.on) return player.stop();
    const end = lastOf(measure);
    let k = week >= end ? -1 : week;
    player.start({ next: () => (k < end ? ++k : null), last: (j) => j === end });
  }

  // --- a province -------------------------------------------------------------------------------------------------
  function highlight(code, fly = false) {
    const list = code ? byCode.get(code) : null;
    if (!list?.length) {
      mark = null;
      app.setHighlight(null);
      return;
    }
    if (fly) mark = flyToCells(app, list, FLY_SCALE);
    else app.setHighlight((mark = { cells: new Set(list) }));
  }

  // --- the dock ---------------------------------------------------------------------------------------------------
  function build() {
    if (!dock) return;
    const labels = { slider: t("covid.slider"), prev: t("covid.prev"), next: t("covid.next"), year: t("covid.year"),
      playTitle: playTitle() };
    const tabs = S.MEASURES.map((m) => `<button type="button" class="cl-tab" role="tab" data-m="${m}">${esc(t(`covid.view.${m}`))}</button>`).join("");
    // The peak is the open measure's (its label follows the tab, update()); "last" is the measure's last week.
    const jumps = [["peak", t(`covid.peak.${measure}`)], ["first", t("covid.first")], ["last", t("covid.last")]]
      .map(([j, label]) => `<button type="button" class="wk-btn" data-jump="${j}"${j === "first" ? ` title="${esc(t("covid.note.early"))}"` : ""}>${esc(label)}</button>`).join("");
    dock.innerHTML = `
      <div class="wk-top">${panelHead(t("covid.title", { week: weekText(week) }), t("covid.close"))}
      <p class="wk-sub muted">${esc(t("covid.source"))}</p>
      <p class="cv-caveat">${esc(t("covid.caveat"))}</p>
      <div class="cl-tabs cv-tabs" role="tablist" aria-label="${esc(t("covid.views"))}">${tabs}</div>
      ${weekControls(labels, doc.weeks)}
      <div class="wk-jumps">${jumps}</div></div>
      ${panelKey()}
      <p class="wk-big"><span class="wk-where muted">${esc(t("covid.spain"))}</span> <b data-rate></b> <span data-count></span></p>
      <p class="cv-ia muted" data-ia></p>
      <figure class="wk-chart">${chartSvg()}<figcaption class="muted" data-caption></figcaption></figure>
      <p class="wk-note muted" data-unknown></p>
      <h3 class="wk-h3">${esc(t("covid.provinces"))}</h3>
      <ol class="wk-list" data-provinces></ol>
      <h3 class="wk-h3">${esc(t("covid.notes"))}</h3>
      <div class="wk-note muted cv-notes" data-notes></div>`;
    bindWeekControls(dock, { dates: doc.weeks, week: () => week, setWeek, toggle });
    syncPlay();
    dock.querySelectorAll("[data-jump]").forEach((b) => (b.onclick = () => {
      const j = b.dataset.jump;
      setWeek(j === "first" ? 0 : j === "last" ? lastOf(measure) : doc.peaks[measure]);
    }));
    const tabsEl = dock.querySelector(".cl-tabs");
    tabsEl.onclick = (e) => {
      const b = e.target.closest("[data-m]");
      if (b) app.setLens(lenses.get(b.dataset.m));
    };
    tabsEl.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const next = S.MEASURES[(S.MEASURES.indexOf(measure) + step + 3) % 3];
      app.setLens(lenses.get(next));
      dock.querySelector(`.cl-tab[data-m="${next}"]`)?.focus();
    };
    const svg = dock.querySelector(".wk-chart svg");
    svg.onclick = (e) => {
      const box = svg.getBoundingClientRect();
      const x = ((e.clientX - box.left) / box.width) * CHART.w;
      setWeek(Math.max(0, Math.min(latest(), Math.round(((x - CHART.left) / (CHART.w - CHART.left - CHART.right)) * latest()))));
    };
    const list = dock.querySelector("[data-provinces]");
    const codeAt = (e) => e.target.closest?.("[data-code]")?.dataset.code;
    list.onpointerover = (e) => codeAt(e) && highlight(codeAt(e));
    list.onfocusin = (e) => codeAt(e) && highlight(codeAt(e));
    list.onpointerleave = () => highlight(null);
    list.onclick = (e) => codeAt(e) && highlight(codeAt(e), true);
    const rules = doc.rules.map((r) => `<li>${esc(fmtDay(r.date))}: ${esc(r.text)}</li>`).join("");
    dock.querySelector("[data-notes]").innerHTML = `<ul class="cv-list">
        <li data-date-note></li><li>${esc(t("covid.note.residence"))}</li><li>${esc(t("covid.note.weeks"))}</li>
        <li>${esc(t("covid.note.early"))}</li>${rules}<li>${esc(t("covid.note.pop"))}</li><li>${esc(t("covid.note.consolidated"))}</li></ul>
      <p><a href="${esc(METADATA)}" target="_blank" rel="noopener">${esc(t("covid.link.metadata"))}</a> ·
        <a href="${esc(PAGE)}" target="_blank" rel="noopener">${esc(t("covid.link.page"))}</a></p>`;
    charted = null;
  }
  const playTitle = () => t("covid.playTitle", { last: fmtDay(doc.weeks[lastOf(measure)]) });

  const q = (sel) => dock.querySelector(sel);
  const cx = (k) => CHART.left + (k / Math.max(1, latest())) * (CHART.w - CHART.left - CHART.right);
  const cy = (v, m) => CHART.top + (1 - v / doc.tops[m]) * (CHART.h - CHART.top - CHART.bottom);
  const ruleWeek = (iso) => parseWeek(iso, doc.weeks, 7);

  function chartSvg() {
    const years = [];
    doc.weeks.forEach((d, k) => {
      if (k === 0 || d.slice(0, 4) !== doc.weeks[k - 1].slice(0, 4)) years.push([k, d.slice(0, 4)]);
    });
    const ticks = years.map(([k, y]) => `<text class="wk-axis" x="${cx(k)}" y="${CHART.h - 4}" text-anchor="middle">${y}</text>`).join("");
    const rules = doc.rules.map((r, j) => {
      const x = cx(ruleWeek(r.date));
      return `<line class="cv-rule" x1="${x}" x2="${x}" y1="${CHART.top - 4}" y2="${CHART.h - CHART.bottom}"/>
        <text class="wk-axis" x="${x + 2}" y="${CHART.top - 5}">${j + 1}</text>`;
    }).join("");
    return `<svg viewBox="0 0 ${CHART.w} ${CHART.h}" role="img">${ticks}${rules}
      <g data-grid></g><path class="cv-line" data-line d=""/><line class="wk-cursor" data-cursor y1="${CHART.top}" y2="${CHART.h - CHART.bottom}"/>
      <circle class="cv-dot" data-dot r="3.5"/></svg>`;
  }

  // The measure's line, grid and caption: once per measure (build() clears `charted`); a new week moves only the cursor.
  function drawChart() {
    const line = doc.lines[measure], hi = doc.tops[measure];
    q("[data-grid]").innerHTML = [0.5, 1].map((p) => `<line class="wk-grid" x1="${CHART.left}" x2="${CHART.w - CHART.right}" y1="${cy(p * hi, measure)}" y2="${cy(p * hi, measure)}"/>
      <text class="wk-axis" x="${CHART.left - 4}" y="${cy(p * hi, measure) + 3}" text-anchor="end">${esc(fixed(p * hi, hi < 20 ? 1 : 0))}</text>`).join("");
    q("[data-line]").setAttribute("d", line.map((v, k) => (v == null ? "" : `${k && line[k - 1] != null ? "L" : "M"}${cx(k).toFixed(1)},${cy(v, measure).toFixed(1)}`)).join(""));
    q(".wk-chart svg").setAttribute("aria-label", t(`covid.chart.${measure}`));
    q("[data-caption]").textContent = [t(`covid.chart.${measure}`),
      ...doc.rules.map((r, j) => t("covid.rule", { k: j + 1, date: fmtDay(r.date), label: r.label }))].join(" ");
    q('[data-jump="peak"]').textContent = t(`covid.peak.${measure}`);
    q("[data-play]").title = playTitle();
    q("[data-date-note]").textContent = t(`covid.note.date.${measure}`);
    charted = measure;
  }

  function update() {
    if (!dock || !doc || !dock.querySelector("[data-provinces]")) return;
    const lens = lenses.get(measure);
    q(".lens-panel-head h2").textContent = t("covid.title", { week: weekText(week) });
    syncWeekControls(dock, week, doc.weeks, weekText(week));
    dock.querySelectorAll(".cl-tab").forEach((b) => {
      const on = b.dataset.m === measure;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    lens.heading = heading();
    panel.updateKey(lens, lens.heading);
    const nat = S.figure(doc, measure, week);
    q("[data-rate]").textContent = nat.count == null ? "–" : rateText(nat.rate);
    q("[data-count]").textContent = nat.count == null ? t("covid.notReported") : countText(nat.count);
    const ia = measure === "cases" ? S.incidence14(doc, week) : null;
    q("[data-ia]").textContent = ia == null ? "" : t("covid.ia14.long", { rate: fixed(ia, 1) });
    if (charted !== measure) drawChart();
    const v = doc.lines[measure][week], x = cx(week);
    const cur = q("[data-cursor]");
    cur.setAttribute("x1", x);
    cur.setAttribute("x2", x);
    const dot = q("[data-dot]");
    dot.setAttribute("cx", x);
    dot.setAttribute("cy", v == null ? -10 : cy(v, measure));
    const u = doc.unknown[measure][week];
    q("[data-unknown]").textContent = u ? t("covid.unknown", { n: u, count: int(u) }) : "";
    renderProvinces();
  }

  function renderProvinces() {
    const host = dock.querySelector("[data-provinces]");
    if (!S.reported(doc, measure, week)) { // one line, not 52 empty rows
      host.innerHTML = `<li class="muted">${esc(lenses.get(measure).null_label)}</li>`;
      return;
    }
    const order = S.ranking(doc, measure, week);
    const figs = new Map(order.map((c) => [c, S.figure(doc, measure, week, c)]));
    const max = Math.max(0, ...[...figs.values()].map((f) => f.rate ?? 0));
    host.innerHTML = order.map((c) => {
      const f = figs.get(c);
      const width = f.rate == null || !max ? 0 : Math.round((f.rate / max) * 100);
      return `<li><button type="button" class="wk-row" data-code="${c}" title="${esc(t("covid.province.show"))}">
        <span class="wk-name">${esc(provinceName.get(c) ?? c)}</span><span class="wk-val">${f.rate == null ? "–" : esc(fixed(f.rate, 1))}</span>
        <span class="wk-bar cv-bar"><i style="width:${width}%"></i></span>
        <span class="wk-amt muted">${f.count == null ? esc(t("covid.notReported")) : esc(countText(f.count))}</span></button></li>`;
    }).join("");
  }
}
