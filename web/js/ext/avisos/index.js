// AEMET's orange and red warnings, counted by zone and year, on a map whose data has avisos.json (Spain; DECISIONS
// E240-E244, A80-A81).
//
//   lens "avisos" in the hazards group, after the air lenses (or the reservoirs, or the wildfires): each hex takes the
//     days of the year on which AEMET had an orange or red warning in force for the Meteoalerta zone holding its
//     centre; its tooltip names the zone and its days by phenomenon
//   mode "avisos" (app/lensPanel.js): the year picker with previous, next and play (one year a step, PLAY_MS at ×1,
//     playback.js), the level chips (orange or red, red only), the phenomenon chips (those with days), the colour key
//     on phones, the year's summary, Spain's zone-days by year, the dates with most zones in orange or red and the
//     zones with most days (a click flies to them), the zones with no hex, the archive's gaps, the rules and the
//     source line
//   URL hash: #lens=avisos&avisos_anio=2024&fenomeno=lluvias&nivel=rojo; defaults are left out ("anio" is the
//     timeline's key)
// avisos.json loads the first time the lens opens. A switch replaces the lens's `values` and repaints with
// refreshLens() only, so A18 and A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import * as M from "./model.js";

const FILE = "avisos";
const MODE = "avisos";
const LENS_ID = "avisos";
const KEYS = { year: "avisos_anio", group: "fenomeno", level: "nivel" };
const PLAY_MS = 1400; // one year a step while play runs at ×1
// Rising lightness and chroma: a dull dark for few days to a saturated warning orange for many, which no terrain
// colour matches (CIELAB L* 12, 25, 38, 56, 76).
const RAMP = ["#1e1c26", "#4b2b3c", "#8c3a3a", "#d2602c", "#ffab45"];
const TOP_ZONES = 10;

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const anchor = app.lensById.get("aire_o3") ?? app.lensById.get("embalses") ?? app.lensById.get("wildfires");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "hazards", name: t("avisos.lens"), emoji: "⚠️",
    format: "int", unit: t("avisos.unit.days"), unit_one: t("avisos.unit.day"), unit_in_value: true,
    scale: "linear", domain: [0, 1], higher_is: "bad", source: "aemet_avisos", touch_details: true,
    description: t("avisos.desc"), ramp: RAMP, values: new Array(n).fill(null), null_label: t("avisos.loading"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let doc = null, zoneOf = null;
  let state = null; // {year, group, level} on screen
  let wanted = {}; // what a link named before the data arrived
  let token = 0, el = {}, mark = null;

  const fmt = (iso, opts) => new Intl.DateTimeFormat(country().locale, { ...opts, timeZone: "UTC" }).format(new Date(iso + "T00:00:00Z"));
  const day = (iso) => fmt(iso, { day: "numeric", month: "long", year: "numeric" });
  const groupName = (g) => (g === M.ALL ? t("avisos.all") : doc.phenomena.find((p) => p.id === g).name);
  const yearLabel = (y) => {
    const p = doc.partial[y];
    return p ? t("avisos.partialYear", { year: y, from: day(p[0]), to: day(p[1]) }) : String(y);
  };
  const days = (v) => t(v === 1 ? "avisos.day" : "avisos.days", { n: int(v) });
  const lower = (s) => s.toLocaleLowerCase(country().locale);

  // --- the lens ----------------------------------------------------------------------------------------------------
  function tip(i) {
    if (!doc || !state) return null;
    const k = zoneOf[i];
    if (k < 0) return state.group === doc.coastal_group ? t("avisos.tip.noCoast") : null;
    const f = M.zoneFigures(doc, k, state.year, state.group);
    const head = t("avisos.tip.zone", { name: f.name, code: f.code });
    const what = state.group === M.ALL ? "" : `${groupName(state.group)}, `;
    const figures = t("avisos.tip.days", { year: state.year, what, o: days(f.o), r: int(f.r) });
    const by = f.by.map((x) => `${lower(x.name)} ${int(x.o)}`).join(", ");
    return [head, figures, by].filter(Boolean).join(" · ");
  }
  lens.tip = tip;

  function paint() {
    const lv = state.level === "rojo" ? "r" : "o";
    Object.assign(lens, {
      values: M.values(doc, state, n), domain: doc.domain[state.group][lv], note: doc.note,
      null_label: t(state.group === doc.coastal_group ? "avisos.noCoastShort" : "avisos.none"),
      heading: t("avisos.heading", { name: lens.name, year: state.year, what: lower(groupName(state.group)),
                                     level: lower(t(`avisos.level.${state.level}`)) }),
    });
    zoneOf = M.zoneIndex(doc, state.group, n);
    if (ours()) app.refreshLens();
  }

  function choose(next, { keepPlay = false, hash = true } = {}) {
    if (!doc) return;
    if (!keepPlay) stop();
    const s = { ...state, ...next };
    if (!doc.years.includes(s.year)) return;
    state = s;
    unmark();
    paint();
    render();
    if (hash) app.hash.update();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("avisos.panel"), t("avisos.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("avisos.panel"),
    open(dock) {
      message(dock, "avisos.loading");
      load(++token);
    },
    close() {
      token++;
      stop();
      unmark();
      el = {};
      wanted = {};
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.years?.length) return message(panel.dock, "avisos.loadError");
    doc = data;
    const shown = M.shownGroups(doc);
    const group = wanted.group && shown.includes(wanted.group) ? wanted.group : M.ALL;
    const year = doc.years.includes(wanted.year) ? wanted.year : doc.default_year;
    state = { year, group, level: wanted.level ?? "naranja" };
    wanted = {};
    paint();
    build();
    render();
    app.hash.update();
  }

  // Each key of a link opens the panel unless the link names another lens; a missing key is its default while the link
  // names this lens, and nothing otherwise (Back and Forward set every key, a missing one to null).
  const linkFor = (key, parse) => ({
    get() {
      if (!panel.dock) return null;
      if (!doc || !state) return wanted[key] != null ? String(wanted[key]) : null;
      return M.hashOf(doc, state)[key];
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l !== LENS_ID && (l != null || v == null)) return;
      if (!doc) {
        if (v == null) delete wanted[key];
        else if (parse(v) != null) wanted[key] = parse(v);
        else return;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      const defaults = { year: doc.default_year, group: M.ALL, level: "naranja" };
      const value = v == null ? defaults[key] : parse(v);
      if (value == null) return app.hash.update(); // a value the file does not have: the link shows what is on screen
      if (app.mode !== MODE) app.setMode(MODE);
      if (state && state[key] !== value) choose({ [key]: value }, { hash: false });
    },
  });
  app.hash.register(KEYS.year, linkFor("year", (v) => (doc ? M.parseYear(v, doc) : /^\d{4}$/.test(v) ? +v : null)));
  app.hash.register(KEYS.group, linkFor("group", (v) => (doc ? M.parseGroup(v, doc) : /^[a-z]+$/.test(v) ? v : null)));
  app.hash.register(KEYS.level, linkFor("level", M.parseLevel));

  // --- play: one year a step from the one after this to the last (from the first at the end) --------------------
  // Stopping it puts the year shown in the URL.
  const player = makePlayer({
    ms: PLAY_MS,
    step: (year) => choose({ year }, { keepPlay: true, hash: false }),
    sync(on) {
      if (!on && doc) app.hash.update();
      render();
    },
  });
  function start() {
    if (!doc || player.on) return;
    const order = M.playOrder(doc.years, state.year);
    player.start({ next: () => order.shift() ?? null, last: () => !order.length });
  }
  const stop = player.stop;

  // --- flying to zones -------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function fly(zoneIdx) {
    const cells = zoneIdx.flatMap((k) => doc.zones[k].cells);
    if (!cells.length) return;
    unmark();
    mark = { cells: new Set(cells) };
    app.setHighlight(mark);
    const b = app.highlightBounds(mark);
    if (b) app.fitBounds(b.x0, b.y0, b.x1, b.y1);
  }

  function build() {
    const dock = panel.dock;
    if (!dock || !doc || !state) return;
    const years = doc.years.map((y) => `<option value="${y}">${esc(doc.partial[y] ? t("avisos.partialShort", { year: y }) : String(y))}</option>`).join("");
    const levels = M.LEVELS.map((lv) => `<button type="button" class="wk-btn" data-level="${lv}" aria-pressed="false">${esc(t(`avisos.level.${lv}`))}</button>`).join("");
    const groups = M.shownGroups(doc).map((g) => `<button type="button" class="wk-btn" data-g="${esc(g)}" aria-pressed="false"${g === M.ALL
      ? ` title="${esc(t("avisos.allTitle"))}"` : ""}>${esc(groupName(g))}</button>`).join("");
    dock.innerHTML = `
      ${panelHead("", t("avisos.close"))}
      <div class="wk-steps av-ctl">
        <button type="button" class="icon-btn" data-step="-1" aria-label="${esc(t("avisos.prev"))}" title="${esc(t("avisos.prev"))}">◀</button>
        <label class="wk-year"><span class="sr-only">${esc(t("avisos.pick"))}</span><select data-pick aria-label="${esc(t("avisos.pick"))}">${years}</select></label>
        <button type="button" class="icon-btn" data-step="1" aria-label="${esc(t("avisos.next"))}" title="${esc(t("avisos.next"))}">▶</button>
        ${playControl({ cls: "wk-btn", title: t("avisos.playTitle") })}
      </div>
      <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("avisos.levels"))}" data-levels>${levels}</div>
      <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("avisos.groups"))}" data-groups>${groups}</div>
      <p class="muted wk-note">${esc(doc.note)}</p>
      <p class="wk-note" data-calor hidden></p>
      ${panelKey()}
      <p data-sum></p>
      <h3 class="wk-h3">${esc(t("avisos.bars"))}</h3>
      <ol class="wk-list" data-bars></ol>
      <h3 class="wk-h3" data-days-h></h3>
      <ol class="wk-list" data-days></ol>
      <h3 class="wk-h3">${esc(t("avisos.topZones"))}</h3>
      <ol class="wk-list" data-zones></ol>
      <div data-unplaced></div>
      <div data-gaps></div>
      <h3 class="wk-h3">${esc(t("avisos.rules"))}</h3>
      <p class="muted wk-note" data-rules></p>
      <p class="muted wk-note"><a href="${esc(doc.rules.plan_url)}" target="_blank" rel="noopener">${esc(doc.rules.plan_link)}</a></p>
      <p class="muted wk-note" data-source></p>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), pick: q("[data-pick]"), prev: q('[data-step="-1"]'), next: q('[data-step="1"]'),
      levels: q("[data-levels]"), groups: q("[data-groups]"), sum: q("[data-sum]"), bars: q("[data-bars]"),
      days: q("[data-days]"), daysHead: q("[data-days-h]"), zones: q("[data-zones]"), unplaced: q("[data-unplaced]"), gaps: q("[data-gaps]"),
      rules: q("[data-rules]"), source: q("[data-source]"), calor: q("[data-calor]") };
    el.pick.onchange = () => choose({ year: +el.pick.value });
    el.prev.onclick = () => choose({ year: state.year - 1 });
    el.next.onclick = () => choose({ year: state.year + 1 });
    bindPlayControl(dock, { toggle: () => (player.on ? stop() : start()) });
    el.levels.onclick = (e) => {
      const b = e.target.closest("[data-level]");
      if (b) choose({ level: b.dataset.level });
    };
    el.groups.onclick = (e) => {
      const b = e.target.closest("[data-g]");
      if (b) choose({ group: b.dataset.g });
    };
    el.days.onclick = (e) => {
      const b = e.target.closest("[data-day]");
      const d = b && M.topDays(doc, state).find((x) => x.date === b.dataset.day);
      if (d) fly(d.zones);
    };
    el.zones.onclick = (e) => {
      const b = e.target.closest("[data-zone]");
      if (b) fly([+b.dataset.zone]);
    };
  }

  function render() {
    if (!doc || !state || !el.pick) return;
    const { year } = state, lv = state.level;
    el.title.textContent = t("avisos.title", { year });
    el.pick.value = String(year);
    el.prev.disabled = year <= doc.years[0];
    el.next.disabled = year >= doc.years[doc.years.length - 1];
    syncPlayControl(panel.dock, player.on, t("avisos.play"));
    panel.dock.querySelectorAll("[data-level]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.level === lv)));
    panel.dock.querySelectorAll("[data-g]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.g === state.group)));
    const s = M.summary(doc, state);
    el.sum.textContent = t(`avisos.summary.${lv}`, { zones: int(s.zones), of: int(s.of), zoneDays: int(s.zoneDays), red: int(s.red),
      spainAny: int(s.spainAny), spainRed: int(s.spainRed), year: yearLabel(year) });
    const bars = M.bars(doc, state), top = Math.max(1, ...bars.map((b) => b.v));
    el.bars.innerHTML = bars.map((b) => `<li class="wk-row wk-fixed${b.year === year ? `" aria-current="true` : ""}"><span class="wk-name">${esc(b.partial ? t("avisos.partialShort", { year: b.year }) : String(b.year))}</span>
      <span class="wk-val">${esc(int(b.v))}</span><span class="wk-bar"><i style="width:${(100 * b.v / top).toFixed(1)}%;background:${RAMP[3]}"></i></span></li>`).join("");
    const td = M.topDays(doc, state);
    el.daysHead.textContent = t(`avisos.topDays.${lv}`, { what: lower(groupName(state.group)) });
    el.days.innerHTML = td.length ? td.map((d) => `<li><button type="button" class="wk-row" data-day="${esc(d.date)}" title="${esc(t("avisos.flyTo"))}">
      <span class="wk-name">${esc(day(d.date))}</span><span class="wk-val">${esc(t(d.zones.length === 1 ? "avisos.zone1" : "avisos.zonesN", { n: int(d.zones.length) }))}</span>
      ${lv === "rojo" ? "" : `<span class="wk-amt muted">${esc(t("avisos.zonesRed", { n: int(d.zones_r) }))}</span>`}</button></li>`).join("")
      : `<li class="muted">${esc(t("avisos.noDays"))}</li>`;
    const tz = M.topZones(doc, state, TOP_ZONES);
    el.zones.innerHTML = tz.length ? tz.map((x) => `<li><button type="button" class="wk-row" data-zone="${x.k}" title="${esc(t("avisos.flyTo"))}">
      <span class="wk-name">${esc(doc.zones[x.k].name)}</span><span class="wk-val">${esc(days(x.v))}</span>
      <span class="wk-amt muted">${esc(t("avisos.zoneLine", { code: doc.zones[x.k].code, o: int(x.o), r: int(x.r) }))}</span></button></li>`).join("")
      : `<li class="muted">${esc(t("avisos.noDays"))}</li>`;
    const un = M.unplaced(doc, state);
    el.unplaced.innerHTML = un.length ? `<h3 class="wk-h3">${esc(t("avisos.unplaced"))}</h3><ul class="wk-list">${un.map((x) =>
      `<li class="muted">${esc(t("avisos.zoneUnplaced", { name: doc.zones[x.k].name, code: doc.zones[x.k].code, o: days(x.o), r: int(x.r) }))}</li>`).join("")}</ul>` : "";
    el.gaps.innerHTML = doc.gaps.length ? `<h3 class="wk-h3">${esc(t("avisos.gaps"))}</h3><ul class="wk-list">${doc.gaps.map((g) =>
      `<li class="muted">${esc(t("avisos.gap", { from: g.from.slice(0, 16).replace("T", " "), to: g.to.slice(0, 16).replace("T", " "), hours: int(g.hours) }))}</li>`).join("")}</ul>` : "";
    el.rules.textContent = ["count", "thresholds", "plan", "archive"].map((k) => doc.rules[k]).join(" ");
    el.source.textContent = doc.rules.source;
    // The deaths MoMo attributes to heat that summer (ext/calor, DECISIONS A396): a day past the data opens its last.
    const calor = state.group === "calor" && country().data?.includes("calor");
    el.calor.hidden = !calor;
    el.calor.innerHTML = calor ? `<a href="#lens=calor&amp;calor_dia=${year}-09-30">${esc(t("avisos.calorLink"))}</a>` : "";
    if (ours()) panel.updateKey(lens, lens.heading);
  }
}
