// National patent and utility model applications per 100,000 residents, by province and complete year, on a map whose
// data has patentes.json (Spain; pipeline/build/spain_patentes.py, DECISIONS A280, E580).
//
//   lens "patentes" at the end of the knowledge group (after broadband): each land hex takes its province's rate in the
//     chosen year and measure (both kinds, patents or utility models), on one linear scale per measure for every year
//     (patentes.json `domain`); its tooltip adds the province's patents, utility models and residents
//   mode "patentes" (app/lensPanel.js): the year picker with previous and next (two years: no play), the measure
//     switch, the colour key on phones, Spain's sentence for the year (one rounded figure, model.prose), the year under
//     way for Spain only against the same months of the year before (counts, no rate), the 52 provinces by figure or by
//     name (hover lights one, a click flies to it) and a fold with the exact figures, the rules and the sources. No
//     sentence names the provinces at either end (E580).
//   URL hash: #lens=patentes&patentes_anio=2024&patentes_tipo=patentes; the default year and both kinds are left out
// patentes.json loads the first time the lens opens (the Knowledge advisor's section shares the request through
// app.loadData). A year or measure switch replaces the lens's `values` and repaints with refreshLens() only, so A18 and
// A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int } from "../../format.js";
import * as M from "./model.js";

const FILE = "patentes";
const MODE = "patentes";
const LENS_ID = "patentes";
const YEAR_KEY = "patentes_anio";
const MEASURE_KEY = "patentes_tipo";
const AFTER = "broadband";
const GROUP = "knowledge";
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view
const NOTES = ["domicile", "route", "kinds", "divisor", "small", "partial"];
const LINKS = ["patentes", "modelos_utilidad", "report", "reuse"];

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const locale = country().locale;
  const provinceOf = (i) => (i >= 0 && w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null);
  const names = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  const fmtDay = (iso) => new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(iso + "T00:00:00Z"));
  const group = app.lensById.get(AFTER)?.group ?? GROUP;
  const after = app.lensById.get(AFTER)?.id ?? [...app.lensById.values()].filter((l) => l.group === group).at(-1)?.id;
  const lens = {
    id: LENS_ID, group, name: t("patentes.lens"), icon: "l-invention", emoji: "💡", format: "float", decimals: 1,
    round_ticks: true, scale: "linear", domain: null, higher_is: "neutral", unit: t("patentes.unit"),
    source: "oepm_invenciones", touch_details: true, description: t("patentes.desc"), ramp: M.RAMP,
    values: new Array(n).fill(null), null_label: t("patentes.loading"),
  };
  app.addLens(lens, { after });
  const ours = () => app.state.lens === lens;

  let doc = null, codes = [], cells = null, byCode = new Map();
  let year = null, measure = M.BOTH, wanted = null, wantedMeasure = null, sortBy = "value";
  let token = 0, el = {}, mark = null;

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    const code = provinceOf(i);
    if (!doc || year == null || !code || !doc.provinces[code]) return null;
    const f = M.figure(doc, year, code, measure);
    return [t("patentes.tip.patentes", { n: f.patentes, count: int(f.patentes) }),
            t("patentes.tip.modelos", { n: f.modelos_utilidad, count: int(f.modelos_utilidad) }),
            t("patentes.tip.residents", { count: int(f.residents) })];
  };

  function paint() {
    Object.assign(lens, {
      values: M.hexValues(doc, year, measure, cells, codes), domain: doc.domain[measure], null_label: t("patentes.none"),
      unit: t(`patentes.unit.${measure}`),
      heading: t("patentes.heading", { name: t(`patentes.measure.${measure}`), year }),
    });
    if (ours()) app.refreshLens();
  }

  function choose({ y = year, m = measure, hash = true } = {}) {
    if (!doc || y == null || !doc.years.includes(y) || !M.MEASURES.includes(m)) return;
    year = y;
    measure = m;
    paint();
    render();
    if (hash) app.hash.update();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("patentes.panel"), t("patentes.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("patentes.panel"),
    open(dock) {
      message(dock, "patentes.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      el = {};
      wanted = wantedMeasure = null;
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.years?.length || !data.provinces) return message(panel.dock, "patentes.loadError");
    if (!doc) {
      doc = data;
      codes = Object.keys(doc.provinces);
      cells = M.cellIndex(n, provinceOf, codes);
      byCode = new Map(codes.map((c) => [c, []]));
      cells.forEach((j, i) => j >= 0 && byCode.get(codes[j]).push(i));
    }
    year = doc.years.includes(wanted) ? wanted : doc.default_year;
    measure = wantedMeasure ?? M.BOTH;
    wanted = wantedMeasure = null;
    paint();
    build();
    render();
    app.hash.update();
  }

  // A link's year or measure opens the panel unless the link names another lens; a missing key is the default while
  // the link names this lens, and nothing otherwise (Back and Forward set every key, a missing one to null).
  const register = (key, { current, parse, pending, apply }) => app.hash.register(key, {
    get() {
      if (!panel.dock) return null;
      return doc ? current() : pending();
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l !== LENS_ID && (l != null || v == null)) return;
      if (!doc) {
        if (!apply.early(v)) return;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      const value = parse(v);
      if (value === undefined) return app.hash.update(); // a value the file does not have: the link shows the one on screen
      if (app.mode !== MODE) app.setMode(MODE);
      apply.now(value);
    },
  });
  register(YEAR_KEY, {
    current: () => M.hashOf(doc, year),
    pending: () => (wanted != null ? String(wanted) : null),
    parse: (v) => (v == null ? doc.default_year : M.parseYear(v, doc) ?? undefined),
    apply: {
      early: (v) => (v == null ? ((wanted = null), true) : /^\d{4}$/.test(v) ? ((wanted = +v), true) : false),
      now: (y) => y !== year && choose({ y, hash: false }),
    },
  });
  register(MEASURE_KEY, {
    current: () => M.measureHash(measure),
    pending: () => wantedMeasure,
    parse: (v) => (v == null ? M.BOTH : M.parseMeasure(v) ?? undefined),
    apply: {
      early: (v) => (v == null ? ((wantedMeasure = null), true) : M.parseMeasure(v) ? ((wantedMeasure = v), true) : false),
      now: (m) => m !== measure && choose({ m, hash: false }),
    },
  });

  // --- a province --------------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function highlight(code, fly = false) {
    const list = code ? byCode.get(code) : null;
    if (!list?.length) return unmark();
    if (fly) mark = flyToCells(app, list, FLY_SCALE);
    else app.setHighlight((mark = { cells: new Set(list) }));
  }

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const years = doc.years.map((y) => `<option value="${y}">${y}</option>`).join("");
    const measures = M.MEASURES.map((m) => `<button type="button" class="wk-btn" data-measure="${m}" aria-pressed="false">${esc(t(`patentes.measure.${m}`))}</button>`).join("");
    const sorts = ["value", "name"].map((s) => `<button type="button" class="wk-btn" data-sort="${s}" aria-pressed="false">${esc(t(`patentes.sort.${s}`))}</button>`).join("");
    const links = LINKS.map((k) => `<a href="${esc(doc.links[k])}" target="_blank" rel="noopener">${esc(t(`patentes.link.${k}`))}</a>`).join(" · ");
    dock.innerHTML = `
      ${panelHead("", t("patentes.close"))}
      <div class="wk-steps av-ctl">
        <button type="button" class="icon-btn" data-step="-1" aria-label="${esc(t("patentes.prev"))}" title="${esc(t("patentes.prev"))}">◀</button>
        <label class="wk-year"><span class="sr-only">${esc(t("patentes.pick"))}</span><select data-pick aria-label="${esc(t("patentes.pick"))}">${years}</select></label>
        <button type="button" class="icon-btn" data-step="1" aria-label="${esc(t("patentes.next"))}" title="${esc(t("patentes.next"))}">▶</button>
      </div>
      <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("patentes.measure"))}" data-measures>${measures}</div>
      ${panelKey()}
      <p data-prose></p>
      <h3 class="wk-h3" data-same-h></h3>
      <ol class="wk-list" data-same></ol>
      <p class="muted wk-note" data-same-note></p>
      <h3 class="wk-h3">${esc(t("patentes.provinces"))}</h3>
      <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("patentes.sort"))}" data-sorts>${sorts}</div>
      <ol class="wk-list" data-provinces></ol>
      <details class="mu-details">
        <summary>${esc(t("patentes.exact"))}</summary>
        <p class="muted wk-note">${esc(t("patentes.formula"))}</p>
        <ol class="wk-list" data-exact></ol>
        <h3 class="wk-h3">${esc(t("patentes.rules"))}</h3>
        <ul class="cv-list muted wk-note">${NOTES.filter((k) => doc.notes[k]).map((k) => `<li>${esc(doc.notes[k])}</li>`).join("")}</ul>
        <p class="muted wk-note">${esc(t("patentes.updated", { date: fmtDay(doc.updated) }))}</p>
        <p class="muted wk-note">${esc(doc.vintage)}</p>
        <p class="muted wk-note">${links}</p>
      </details>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), pick: q("[data-pick]"), prev: q('[data-step="-1"]'), next: q('[data-step="1"]'),
      measures: q("[data-measures]"), prose: q("[data-prose]"), sameHead: q("[data-same-h]"), same: q("[data-same]"),
      sameNote: q("[data-same-note]"), sorts: q("[data-sorts]"), provinces: q("[data-provinces]"), exact: q("[data-exact]") };
    el.pick.onchange = () => choose({ y: +el.pick.value });
    el.prev.onclick = () => choose({ y: M.step(doc, year, -1) });
    el.next.onclick = () => choose({ y: M.step(doc, year, 1) });
    el.measures.onclick = (e) => {
      const b = e.target.closest("[data-measure]");
      if (b) choose({ m: b.dataset.measure });
    };
    el.sorts.onclick = (e) => {
      const b = e.target.closest("[data-sort]");
      if (!b) return;
      sortBy = b.dataset.sort;
      render();
    };
    const codeAt = (e) => e.target.closest?.("[data-code]")?.dataset.code;
    el.provinces.onpointerover = (e) => codeAt(e) && highlight(codeAt(e));
    el.provinces.onfocusin = (e) => codeAt(e) && highlight(codeAt(e));
    el.provinces.onpointerleave = () => mark && unmark();
    el.provinces.onclick = (e) => codeAt(e) && highlight(codeAt(e), true);
  }

  const rate = (v, d = 1) => fixed(v, d);

  function render() {
    if (!doc || year == null || !el.pick) return;
    el.title.textContent = t("patentes.title", { name: t(`patentes.measure.${measure}`), year });
    el.pick.value = String(year);
    el.prev.disabled = M.step(doc, year, -1) == null;
    el.next.disabled = M.step(doc, year, 1) == null;
    panel.dock.querySelectorAll("[data-measure]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.measure === measure)));
    el.prose.textContent = M.prose(doc, year, measure, lang());

    // the year under way, Spain only, against the same months of the year before: counts, no rate
    const s = M.samePeriod(doc, measure);
    const months = s && M.partialMonths(s.year, s.to, locale);
    el.sameHead.textContent = s ? t("patentes.same", { year: s.year, ...months }) : "";
    const top = s ? Math.max(...s.rows.map((r) => r.value)) || 1 : 1;
    el.same.innerHTML = s ? s.rows.map((r) => `<li class="wk-row wk-fixed">
      <span class="wk-name">${esc(t(r.partial ? "patentes.sameNow" : "patentes.sameBefore", { year: r.year }))}</span>
      <span class="wk-val">${esc(int(r.value))}</span>
      <span class="wk-bar"><i style="width:${(100 * r.value / top).toFixed(1)}%;background:${M.SPAIN_BAR}"></i></span></li>`).join("") : "";
    el.sameNote.textContent = s ? t(s.rows.length > 1 ? "patentes.sameNote" : "patentes.sameNoteAlone", { year: s.year }) : "";
    for (const x of [el.sameHead, el.same, el.sameNote]) x.hidden = !s;

    // the provinces
    panel.dock.querySelectorAll("[data-sort]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.sort === sortBy)));
    const k = doc.years.indexOf(year);
    const list = M.order(doc, year, measure, sortBy, names, locale);
    const most = Math.max(...codes.map((c) => doc.provinces[c].rate[measure][k])) || 1;
    el.provinces.innerHTML = list.map((c) => {
      const v = doc.provinces[c].rate[measure][k];
      return `<li><button type="button" class="wk-row" data-code="${c}" title="${esc(t("patentes.province.show"))}">
        <span class="wk-name">${esc(names.get(c) ?? c)}</span><span class="wk-val">${esc(rate(v))}</span>
        <span class="wk-bar"><i style="width:${(100 * v / most).toFixed(1)}%;background:${M.BAR}"></i></span></button></li>`;
    }).join("");

    // the exact figures: Spain with the non-residents, then the provinces by name
    const exact = (code, title) => {
      const f = M.figure(doc, year, code, measure);
      return `<li class="wk-row wk-fixed"><span class="wk-name">${esc(title)}</span>
        <span class="wk-amt muted">${esc(t("patentes.exact.row", { patentes: int(f.patentes), modelos: int(f.modelos_utilidad),
          residents: int(f.residents), rate: rate(f.rate, 2) }))}</span></li>`;
    };
    const nr = doc.spain.non_resident;
    el.exact.innerHTML = [exact("ES", t("patentes.spain")),
      `<li class="wk-row wk-fixed"><span class="wk-name">${esc(t("patentes.nonResident"))}</span>
        <span class="wk-amt muted">${esc(t("patentes.exact.nonResident", { patentes: int(nr.patentes[k]), modelos: int(nr.modelos_utilidad[k]) }))}</span></li>`,
      ...M.order(doc, year, measure, "name", names, locale).map((c) => exact(c, names.get(c) ?? c))].join("");
    if (ours()) panel.updateKey(lens, lens.heading);
  }
}
