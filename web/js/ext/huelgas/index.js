// Days not worked due to strikes per 1,000 employees, by province and year, on a map whose data has huelgas.json
// (Spain; pipeline/build/spain_huelgas.py, DECISIONS A154, A155, E421-E424).
//
//   lens "huelgas" in the prosperity group, after the affiliations (or at the end of the group): each land hex takes
//     its province's rate in the chosen year, on one log scale for every year (huelgas.json `domain`, from the complete
//     years); its tooltip adds the province's days not worked and its mean employees (the core gives the province, the
//     rate and the year)
//   mode "huelgas" (app/lensPanel.js): the year picker with previous, next and play (one year a step, PLAY_MS at ×1,
//     playback.js), the colour key on phones, Spain's sentence for the year (one rounded figure, model.prose), Spain's
//     bars by complete year with a picked province's bars beside them, the partial year apart on its own axis against
//     the same months of the year before (model.samePeriod, hatched), the 52 provinces by figure or by name (hover
//     lights one, a click flies to it and adds its bars, and on a phone scrolls the bars into view) and a fold with
//     the exact figures, the rules and the sources. No sentence names the provinces at either end (E421).
//   URL hash: #lens=huelgas&huelgas_anio=2023; the default year is left out ("anio" is the timeline's key)
// huelgas.json loads the first time the lens opens (the Economy advisor's section shares the request through
// app.loadData). A year switch replaces the lens's `values` and repaints with refreshLens() only, so A18 and A26 stay
// intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int } from "../../format.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import * as M from "./model.js";

const FILE = "huelgas";
const MODE = "huelgas";
const LENS_ID = "huelgas";
const KEY = "huelgas_anio";
const AFTER = "affiliates";
const PLAY_MS = 1400; // one year a step while play runs at ×1
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view
const { RAMP, BAR: SPAIN_BAR, hatch } = M; // the ramp, in model.js (DECISIONS E421)
const PROVINCE_BAR = "#e9dcc0";
const NOTES = ["general", "cotizacion", "excluded", "denominator", "editions", "provisional", "partial", "derived",
  "other_series"];
const LINKS = ["stats", "method", "differences", "pxweb"];

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const locale = country().locale;
  const provinceOf = (i) => (i >= 0 && w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null);
  const names = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  const fmtDay = (iso) => new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(iso + "T00:00:00Z"));
  const group = app.lensById.get(AFTER)?.group ?? "prosperity";
  const after = app.lensById.get(AFTER)?.id ?? [...app.lensById.values()].filter((l) => l.group === group).at(-1)?.id;
  const lens = {
    id: LENS_ID, group, name: t("huelgas.lens"), icon: "l-strike", emoji: "🪧", format: "float", decimals: 1, round_ticks: true,
    scale: "log", domain: null, higher_is: "neutral", unit: t("huelgas.unit"), source: "mites_huelgas",
    touch_details: true, description: t("huelgas.desc"), ramp: RAMP, values: new Array(n).fill(null),
    null_label: t("huelgas.loading"),
  };
  app.addLens(lens, { after });
  const ours = () => app.state.lens === lens;

  let doc = null, codes = [], cells = null, byCode = new Map();
  let year = null, wanted = null, sortBy = "value", picked = null;
  let token = 0, el = {}, mark = null;
  const derivedIn = (code, y) => doc.derived?.some((d) => d.province === code && d.year === y);

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    const code = provinceOf(i);
    if (!doc || year == null || !code || !doc.provinces[code]) return null;
    const f = M.figure(doc, year, code);
    const days = t("huelgas.tip.days", { n: f.days, count: int(f.days) });
    return [derivedIn(code, year) ? `${days} (${t("huelgas.derivedTag")})` : days,
            t("huelgas.tip.employees", { n: f.employees, count: int(f.employees) })];
  };

  function paint() {
    Object.assign(lens, {
      values: M.hexValues(doc, year, cells, codes), domain: doc.domain, null_label: t("huelgas.none"),
      heading: t("huelgas.heading", { name: lens.name, year: M.yearLabel(doc, year, locale) }),
    });
    if (ours()) app.refreshLens();
  }

  function choose(next, { keepPlay = false, hash = true } = {}) {
    if (!doc || next == null || !doc.years.includes(next)) return;
    if (!keepPlay) stop();
    year = next;
    paint();
    render();
    if (hash) app.hash.update();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("huelgas.panel"), t("huelgas.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("huelgas.panel"),
    open(dock) {
      message(dock, "huelgas.loading");
      load(++token);
    },
    close() {
      token++;
      stop();
      unmark();
      el = {};
      wanted = null;
      picked = null;
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.years?.length || !data.provinces) return message(panel.dock, "huelgas.loadError");
    if (!doc) {
      doc = data;
      codes = Object.keys(doc.provinces);
      cells = M.cellIndex(n, provinceOf, codes);
      byCode = new Map(codes.map((c) => [c, []]));
      cells.forEach((j, i) => j >= 0 && byCode.get(codes[j]).push(i));
    }
    year = doc.years.includes(wanted) ? wanted : doc.default_year;
    wanted = null;
    paint();
    build();
    render();
    app.hash.update();
  }

  // A link's year opens the panel unless the link names another lens; a missing key is the default year while the link
  // names this lens, and nothing otherwise (Back and Forward set every key, a missing one to null).
  app.hash.register(KEY, {
    get() {
      if (!panel.dock) return null;
      if (!doc || year == null) return wanted != null ? String(wanted) : null;
      return M.hashOf(doc, year);
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l !== LENS_ID && (l != null || v == null)) return;
      if (!doc) {
        if (v == null) wanted = null;
        else if (/^\d{4}$/.test(v)) wanted = +v;
        else return;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      const value = v == null ? doc.default_year : M.parseYear(v, doc);
      if (value == null) return app.hash.update(); // a year the file does not have: the link shows the one on screen
      if (app.mode !== MODE) app.setMode(MODE);
      if (value !== year) choose(value, { hash: false });
    },
  });

  // --- play: one year a step from the one after this to the last (the whole series when one or none is left) ------
  // Stopping it puts the year shown in the URL.
  const player = makePlayer({
    ms: PLAY_MS,
    step: (y) => choose(y, { keepPlay: true, hash: false }),
    sync(on) {
      if (!on && doc) app.hash.update();
      render();
    },
  });
  function start() {
    if (!doc || player.on) return;
    const steps = M.playOrder(doc.years, year);
    player.start({ next: () => steps.shift() ?? null, last: () => !steps.length });
  }
  const stop = player.stop;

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
  function pick(code) {
    picked = code;
    highlight(code, true);
    render();
    // on a phone the bars are above the list, out of view: bring them up so the tap shows what it added
    if (code && app.isMobile?.()) el.barsHead?.scrollIntoView?.({ block: "start" });
  }

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const years = doc.years.map((y) => `<option value="${y}">${esc(M.yearLabel(doc, y, locale))}</option>`).join("");
    const sorts = ["value", "name"].map((s) => `<button type="button" class="wk-btn" data-sort="${s}" aria-pressed="false">${esc(t(`huelgas.sort.${s}`))}</button>`).join("");
    const links = LINKS.map((k) => `<a href="${esc(doc.links[k])}" target="_blank" rel="noopener">${esc(t(`huelgas.link.${k}`))}</a>`).join(" · ");
    dock.innerHTML = `
      ${panelHead("", t("huelgas.close"))}
      <div class="wk-steps av-ctl">
        <button type="button" class="icon-btn" data-step="-1" aria-label="${esc(t("huelgas.prev"))}" title="${esc(t("huelgas.prev"))}">◀</button>
        <label class="wk-year"><span class="sr-only">${esc(t("huelgas.pick"))}</span><select data-pick aria-label="${esc(t("huelgas.pick"))}">${years}</select></label>
        <button type="button" class="icon-btn" data-step="1" aria-label="${esc(t("huelgas.next"))}" title="${esc(t("huelgas.next"))}">▶</button>
        ${playControl({ cls: "wk-btn", title: t("huelgas.playTitle") })}
      </div>
      ${panelKey()}
      <p data-prose></p>
      <h3 class="wk-h3" data-bars-h></h3>
      <ol class="wk-list" data-bars></ol>
      <p class="muted wk-note">${esc(t("huelgas.barsNote"))}</p>
      <h3 class="wk-h3" data-same-h></h3>
      <ol class="wk-list" data-same></ol>
      <p class="muted wk-note" data-same-note></p>
      <div class="wk-jumps" data-unpick></div>
      <h3 class="wk-h3">${esc(t("huelgas.provinces"))}</h3>
      <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("huelgas.sort"))}" data-sorts>${sorts}</div>
      <ol class="wk-list" data-provinces></ol>
      <details class="mu-details">
        <summary>${esc(t("huelgas.exact"))}</summary>
        <p class="muted wk-note">${esc(t("huelgas.formula"))}</p>
        <ol class="wk-list" data-exact></ol>
        <h3 class="wk-h3">${esc(t("huelgas.rules"))}</h3>
        <ul class="cv-list muted wk-note">${NOTES.filter((k) => doc.notes[k]).map((k) => `<li>${esc(doc.notes[k])}</li>`).join("")}</ul>
        <p class="muted wk-note">${esc(t("huelgas.editions", { list: doc.years.map((y) => t("huelgas.edition", {
          year: y, file: doc.editions[y].file, updated: fmtDay(doc.editions[y].updated) })).join("; ") }))}</p>
        <p class="muted wk-note">${esc(doc.vintage)}</p>
        <p class="muted wk-note">${links}</p>
      </details>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), pick: q("[data-pick]"), prev: q('[data-step="-1"]'), next: q('[data-step="1"]'),
      prose: q("[data-prose]"), barsHead: q("[data-bars-h]"), bars: q("[data-bars]"), unpick: q("[data-unpick]"),
      sameHead: q("[data-same-h]"), same: q("[data-same]"), sameNote: q("[data-same-note]"),
      sorts: q("[data-sorts]"), provinces: q("[data-provinces]"), exact: q("[data-exact]") };
    el.pick.onchange = () => choose(+el.pick.value);
    el.prev.onclick = () => choose(M.step(doc, year, -1));
    el.next.onclick = () => choose(M.step(doc, year, 1));
    bindPlayControl(dock, { toggle: () => (player.on ? stop() : start()) });
    el.sorts.onclick = (e) => {
      const b = e.target.closest("[data-sort]");
      if (!b) return;
      sortBy = b.dataset.sort;
      render();
    };
    el.unpick.onclick = (e) => e.target.closest("[data-unpick-btn]") && pick(null);
    const codeAt = (e) => e.target.closest?.("[data-code]")?.dataset.code;
    el.provinces.onpointerover = (e) => codeAt(e) && highlight(codeAt(e));
    el.provinces.onfocusin = (e) => codeAt(e) && highlight(codeAt(e));
    el.provinces.onpointerleave = () => (mark && !picked ? unmark() : picked && highlight(picked));
    el.provinces.onclick = (e) => codeAt(e) && pick(codeAt(e));
  }

  const rate = (v, d = 1) => fixed(v, d);

  function render() {
    if (!doc || year == null || !el.pick) return;
    const label = M.yearLabel(doc, year, locale);
    el.title.textContent = t("huelgas.title", { year: label });
    el.pick.value = String(year);
    el.prev.disabled = M.step(doc, year, -1) == null;
    el.next.disabled = M.step(doc, year, 1) == null;
    syncPlayControl(panel.dock, player.on, t("huelgas.play"));
    el.prose.textContent = M.prose(doc, year, lang(), locale);

    // Spain's bars by complete year, and the picked province's below each one, on one axis
    const name = picked ? names.get(picked) ?? picked : null;
    el.barsHead.textContent = name ? t("huelgas.barsWith", { name }) : t("huelgas.bars");
    const bar = (v, top, color, partial) => `<span class="wk-bar"><i style="width:${(100 * v / top).toFixed(1)}%;background:${partial ? hatch(color) : color}"></i></span>`;
    const b = M.bars(doc, picked);
    el.bars.innerHTML = b.rows.map((r) => `<li class="wk-row wk-fixed"${r.year === year ? ' aria-current="true"' : ""}>
      <span class="wk-name">${esc(M.shortLabel(doc, r.year))}</span><span class="wk-val">${esc(rate(r.spain))}${r.province == null ? "" : ` · ${esc(rate(r.province))}`}</span>
      ${bar(r.spain, b.top, SPAIN_BAR)}${r.province == null ? "" : bar(r.province, b.top, PROVINCE_BAR)}</li>`).join("");
    // the partial year apart, on its own axis, against the same months of the year before
    const s = M.samePeriod(doc, picked, locale);
    el.sameHead.textContent = s ? t(s.months.one ? "huelgas.sameOne" : "huelgas.same", s.months) : "";
    el.same.innerHTML = s ? s.rows.map((r) => `<li class="wk-row wk-fixed"${r.partial && r.year === year ? ' aria-current="true"' : ""}>
      <span class="wk-name">${esc(t("huelgas.sameRow", { name: r.key === "ES" ? t("huelgas.spain") : names.get(r.key) ?? r.key, year: r.year }))}</span>
      <span class="wk-val">${esc(rate(r.value))}</span>${bar(r.value, s.top, r.key === "ES" ? SPAIN_BAR : PROVINCE_BAR, r.partial)}</li>`).join("") : "";
    const prev = s && doc.partial[s.year].previous;
    el.sameNote.textContent = s ? t(prev ? "huelgas.sameNote" : "huelgas.sameNoteAlone", { year: s.year, prev: prev?.year }) : "";
    for (const x of [el.sameHead, el.same, el.sameNote]) x.hidden = !s;
    el.unpick.innerHTML = name ? `<button type="button" class="wk-btn" data-unpick-btn>${esc(t("huelgas.barsClear", { name }))}</button>` : "";

    // the provinces
    panel.dock.querySelectorAll("[data-sort]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.sort === sortBy)));
    const k = doc.years.indexOf(year);
    const list = M.order(doc, year, sortBy, names, locale);
    const top = Math.max(...codes.map((c) => doc.provinces[c].rate[k])) || 1;
    el.provinces.innerHTML = list.map((c) => {
      const v = doc.provinces[c].rate[k];
      return `<li><button type="button" class="wk-row" data-code="${c}" aria-pressed="${c === picked}" title="${esc(t("huelgas.province.show"))}">
        <span class="wk-name">${esc(names.get(c) ?? c)}</span><span class="wk-val">${esc(rate(v))}</span>
        <span class="wk-bar"><i style="width:${(100 * v / top).toFixed(1)}%;background:${SPAIN_BAR}"></i></span></button></li>`;
    }).join("");

    // the exact figures: Spain, then the provinces by name
    const exact = (code, title) => {
      const f = M.figure(doc, year, code);
      const tag = code !== "ES" && derivedIn(code, year) ? ` (${t("huelgas.derivedTag")})` : "";
      return `<li class="wk-row wk-fixed"><span class="wk-name">${esc(title + tag)}</span>
        <span class="wk-amt muted">${esc(t("huelgas.exact.row", { days: int(f.days), employees: int(f.employees), rate: rate(f.rate, 2) }))}</span></li>`;
    };
    el.exact.innerHTML = [exact("ES", t("huelgas.spain")),
      ...M.order(doc, year, "name", names, locale).map((c) => exact(c, names.get(c) ?? c))].join("");
    if (ours()) panel.updateKey(lens, lens.heading);
  }
}
