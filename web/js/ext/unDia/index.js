// «Un día en España» / "A day in Spain": what people do at each ten minutes of the day, by autonomous community, on a
// map whose data has un_dia.json (Spain; DECISIONS E556-E559, A256, A259).
//
//   lens "un_dia" (group life) from lenses.json, on the file's default view (eating at 14:30, every day); its tooltip
//     adds the community's share with its margin and its verdict against the rest of Spain, and the clock it reads
//   mode "un_dia" (app/lensPanel.js: opens and closes with the lens): the left dock with the view switch «La gente» /
//     «La comida y el sol»
//     · La gente: one sentence with one rounded figure (A129), the hour slider in ten-minute steps with a play
//       (ext/playback.js), the activity and day chips, a day chart of the community under the pointer (a click pins
//       it) against Spain, the communities clearly above or below the rest of Spain
//     · La comida y el sol: each hex's minutes from its mean solar noon (ext/sun/solar.js meanNoon, over the season's
//       days on the clock of each day) to its community's meal centre, in summer or winter; the domain is the same in
//       both seasons, so the shift shows
//     and in both the fold «Cifras exactas y fuentes» and the source line
//   URL hash: #lens=un_dia&rutina_hora=0000&rutina_hace=duerme&rutina_dias=viernes-domingo, or &rutina_ver=sol
//     &rutina_estacion=invierno; written only with the panel open, the defaults write no key
// un_dia.json loads when the lens first opens. A new view replaces the lens's values, heading, format, domain and
// Spain's figure and repaints with refreshLens() only (A18, A26); closing the panel puts the default view back. The mean
// noons are worked out once per season in an idle callback, per longitude rounded to 0.01° (2.4 s of time at most).
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int } from "../../format.js";
import { approxPct } from "../../approx.js";
import { mapProjection } from "../../geo.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import * as S from "../sun/solar.js";
import * as M from "./model.js";

const MODE = "un_dia";
const FILE = "un_dia";
const LENS_ID = "un_dia";
const KEYS = { slot: "rutina_hora", activity: "rutina_hace", day: "rutina_dias", view: "rutina_ver", season: "rutina_estacion" };
const SUN = "sol"; // rutina_ver of «La comida y el sol»
const SEASON_SLUG = { summer: "verano", winter: "invierno" };
const STEP_MS = 450; // a ten-minute step of the play, at ×1
// Diverging, neutral at the meal on solar noon: cool before it, warm after.
const SUN_RAMP = ["#2f5d7c", "#8db3c7", "#ece6d6", "#d9a46b", "#9b4f24"];
const CHART = { w: 300, h: 110, pad: 4 };
const COLORS = { duerme: "#7f8fe0", come: "#e6a93a", trabaja: "#4fb39a", tele: "#d06aa8" };
const CANARIAS = "05";
const CEUTA_MELILLA = "18";
const idle = (f) => (globalThis.requestIdleCallback ? requestIdleCallback(f, { timeout: 500 }) : setTimeout(f, 0));

export function install(app) {
  const lens = app.lensById.get(LENS_ID);
  if (!country().data?.includes(FILE) || !lens) return;
  const proj = mapProjection(app.data.world.country?.projection);
  // The default view as lenses.json has it: what closing the panel puts back.
  const base = Object.fromEntries(["values", "heading", "format", "decimals", "unit", "domain", "ramp", "national",
    "national_basis", "signed", "note"].map((k) => [k, lens[k]]));
  const { owner, states } = app.w.raw;
  let doc = null, units = null, token = 0, el = {}, wanted = {};
  let view = null; // {slot, activity, day}
  let ver = "people", season = "summer";
  let chartUnit = null, pinned = null; // the unit of the chart: the hovered one, or the clicked one
  const noons = { summer: null, winter: null }, gaps = { summer: null, winter: null };
  let sunDomain = null, pendingNoon = false;

  const unitAt = (i) => (units && i >= 0 ? units[i] : null);
  const name = (u) => doc.units[u].name;
  const time = (k = view.slot) => M.slotTime(doc, k);
  const doing = (a = view.activity) => doc.activities.find((x) => x.id === a).doing;

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => (doc && view ? tip(i) : null);
  function tip(i) {
    const u = unitAt(i);
    if (!u) return null;
    const out = [];
    if (ver === SUN) {
      const g = gaps[season]?.[i];
      if (g == null) return null;
      const lunch = doc.lunch[u][season], noon = noons[season].of(i);
      out.push(t("unDia.sun.tip", { noon: clockText(noon), place: name(u), centre: clockText(lunch.centre),
        margin: fixed(lunch.margin, 0), gap: minutes(g), when: t(g >= 0 ? "unDia.sun.after" : "unDia.sun.before") }));
    } else {
      const c = M.cell(doc, u, view), v = M.verdictOf(doc, u, view);
      out.push(t("unDia.tip", { place: name(u), time: time(), doing: doing(), share: fixed(100 * c.share, 0),
        margin: fixed(c.margin, 0), verdict: t(`unDia.verdict.${v === M.ABOVE ? "above" : v === M.BELOW ? "below" : "same"}`),
        spain: fixed(100 * M.cell(doc, M.NATION, view).share, 0) }));
    }
    if (u === CANARIAS) out.push(t("unDia.tip.canarias"));
    if (u === CEUTA_MELILLA) out.push(t("unDia.tip.ceutaMelilla"));
    return out;
  }

  const clockText = (m) => {
    const r = Math.round(m);
    return `${String(Math.floor(r / 60)).padStart(2, "0")}:${String(r % 60).padStart(2, "0")}`;
  };
  const minutes = (g) => t("unDia.minutes", { n: Math.abs(Math.round(g)) });

  function peopleLens() {
    const act = doc.activities.find((a) => a.id === view.activity);
    const spain = M.cell(doc, M.NATION, view).share;
    return { values: M.viewValues(doc, view, units), format: "pct", decimals: 0, unit: base.unit, signed: undefined,
      domain: act.domain, ramp: base.ramp, national: Math.round(spain * 1000) / 1000, national_basis: "source",
      heading: t("unDia.heading", { doing: cap(act.doing), time: time(), days: t(`unDia.days.${view.day}`) }), note: base.note };
  }
  function sunLens() {
    return { values: gaps[season], format: "int", decimals: 0, unit: t("unDia.sun.unit"), signed: true,
      domain: sunDomain, ramp: SUN_RAMP, national: undefined, national_basis: undefined,
      heading: t("unDia.sun.heading", { season: t(`unDia.season.${season}`) }), note: t("unDia.sun.note") };
  }
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  function paint() {
    const isDefault = ver !== SUN && M.isDefault(doc, view);
    lens.click_hint = ver === SUN ? undefined : t("unDia.clickHint");
    if (ver === SUN && !gaps[season]) {
      ensureNoons();
      return;
    }
    Object.assign(lens, isDefault ? base : ver === SUN ? sunLens() : peopleLens());
    if (app.state.lens === lens) app.refreshLens();
  }

  // --- the sun's mean noon, per season, when idle -------------------------------------------------------------------
  function ensureNoons() {
    if (pendingNoon || !proj) return;
    pendingNoon = true;
    idle(() => {
      pendingNoon = false;
      const lon = new Float64Array(owner.length);
      for (let i = 0; i < owner.length; i++) if (owner[i] >= 0) lon[i] = proj.inverse(app.w.grid.cx(i), app.w.grid.cy(i))[0];
      for (const s of M.SEASONS) {
        if (noons[s]) continue;
        const { first, last } = M.seasonDays(doc, s), days = S.daysFrom(first, last), cache = new Map();
        const of = (i) => {
          const k = M.lonKey(lon[i]);
          if (!cache.has(k)) cache.set(k, S.meanNoon(days, k));
          return cache.get(k);
        };
        noons[s] = { of };
        gaps[s] = M.lunchGaps(doc, s, units, of);
      }
      sunDomain = M.lunchDomain(M.SEASONS.map((s) => gaps[s]));
      if (!panel.dock) return;
      paint();
      render();
    });
  }

  // --- views -------------------------------------------------------------------------------------------------------
  function set(next, { hash = true } = {}) {
    if (!doc) return;
    view = { ...view, ...(next.view || {}) };
    if (next.ver) ver = next.ver;
    if (next.season) season = next.season;
    paint();
    render();
    if (hash) app.hash.update();
  }

  // --- the play: ten minutes a step ---------------------------------------------------------------------------------
  const player = makePlayer({
    ms: STEP_MS,
    step: (k) => set({ view: { slot: k } }, { hash: false }),
    sync: (on) => syncPlayControl(panel.dock, on, t("unDia.play")),
    settle: () => app.hash.update(),
  });
  function togglePlay() {
    if (player.stop()) return app.hash.update();
    let k = view.slot >= doc.slots - 1 ? -1 : view.slot;
    player.start({ next: () => (++k < doc.slots ? k : null), last: (i) => i === doc.slots - 1 });
  }

  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("unDia.title"),
    open(dock) {
      dock.innerHTML = `${panelHead(t("unDia.title"), t("unDia.close"))}<p class="muted">${esc(t("unDia.loading"))}</p>`;
      load(++token);
    },
    close() {
      token++;
      player.stop();
      el = {};
      wanted = {};
      pinned = chartUnit = null;
      if (doc) {
        view = M.defaultView(doc);
        ver = "people";
        season = "summer";
        paint();
      }
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.units) {
      panel.dock.innerHTML = `${panelHead(t("unDia.title"), t("unDia.close"))}<p class="muted">${esc(t("unDia.loadError"))}</p>`;
      return;
    }
    doc = data;
    units ??= M.cellUnits(doc, owner, states);
    view ??= M.defaultView(doc);
    const w = wanted;
    wanted = {};
    build();
    set(fromLink(w), { hash: true });
  }

  // What a link asks for, as set()'s argument.
  function fromLink(w) {
    const out = { view: {} };
    if (w.slot != null) out.view.slot = M.parseSlot(w.slot, doc) ?? doc.default.slot;
    if (w.activity != null) out.view.activity = M.oneOf(w.activity, doc.activities.map((a) => a.id), doc.default.activity);
    if (w.day != null) out.view.day = M.oneOf(w.day, doc.day_types, doc.default.day_type);
    if (w.view !== undefined) out.ver = w.view === SUN ? SUN : "people";
    if (w.season !== undefined) out.season = w.season === SEASON_SLUG.winter ? "winter" : "summer";
    return out;
  }

  // The keys: written while the panel is open, the defaults as no key; any of them in a link opens the panel unless
  // the link names another lens.
  const keyValue = {
    slot: () => (view.slot === doc.default.slot ? null : M.slotSlug(doc, view.slot)),
    activity: () => (view.activity === doc.default.activity ? null : view.activity),
    day: () => (view.day === doc.default.day_type ? null : view.day),
    view: () => (ver === SUN ? SUN : null),
    season: () => (ver === SUN && season === "winter" ? SEASON_SLUG.winter : null),
  };
  for (const [k, key] of Object.entries(KEYS)) {
    app.hash.register(key, {
      get: () => (!panel.dock ? null : doc && view ? keyValue[k]() : wanted[k] ?? null),
      set(v) {
        const l = app.hash.value("lens");
        if (l != null && l !== LENS_ID) return;
        if (!doc) {
          if (v == null) return;
          wanted[k] = v;
          if (app.mode !== MODE) app.setMode(MODE);
          return;
        }
        if (v == null && !panel.dock) return;
        if (app.mode !== MODE) app.setMode(MODE);
        set(fromLink({ [k]: v ?? (k === "view" || k === "season" ? null : defaultOf(k)) }), { hash: false });
      },
    });
  }
  const defaultOf = (k) => ({ slot: M.slotSlug(doc, doc.default.slot), activity: doc.default.activity,
    day: doc.default.day_type })[k];

  // Hovering a hex shows its community's day in the chart; a click pins it (another click on it unpins).
  app.on("hover", (h) => {
    if (app.mode !== MODE || !doc || pinned) return;
    const u = unitAt(h?.cell ?? -1);
    if (u === chartUnit) return;
    chartUnit = u;
    renderChart();
  });
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc || ver === SUN) return false;
    const u = unitAt(ev.cell ?? -1);
    if (!u) return false;
    pinned = pinned === u ? null : u;
    chartUnit = pinned ?? u;
    renderChart();
    return true;
  });

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock) return;
    const chips = (items, attr, label) => `<div class="chips ud-chips" role="group" aria-label="${esc(label)}">${items.map(([id, text]) =>
      `<button type="button" class="chip" data-${attr}="${esc(id)}" aria-pressed="false">${esc(text)}</button>`).join("")}</div>`;
    const vers = ["people", SUN].map((v) => `<button type="button" class="sn-mode" role="radio" data-ver="${v}">${esc(t(`unDia.ver.${v}`))}</button>`).join("");
    dock.innerHTML = `
      ${panelHead(t("unDia.title"), t("unDia.close"))}
      <div class="sn-modes" role="radiogroup" aria-label="${esc(t("unDia.ver"))}">${vers}</div>
      <p class="ud-say" data-say></p>
      <section data-people>
        <div class="ud-time"><label for="ud-slot" class="ud-clock"><b data-time></b></label>
          <input id="ud-slot" class="wk-slider" type="range" min="0" max="${doc.slots - 1}" step="1" aria-label="${esc(t("unDia.slot"))}"></div>
        <div class="wk-steps">${playControl({ cls: "wk-btn", title: t("unDia.playTitle") })}</div>
        ${chips(doc.activities.map((a) => [a.id, a.label]), "act", t("unDia.activity"))}
        ${chips(doc.day_types.map((d) => [d, cap(t(`unDia.days.${d}`))]), "day", t("unDia.dayType"))}
        <figure class="ud-chart"><figcaption class="muted" data-chart-cap></figcaption><div data-chart></div></figure>
        <p class="ud-verdicts" data-verdicts></p>
      </section>
      <section data-sun hidden>
        ${chips(M.SEASONS.map((s) => [s, t(`unDia.season.${s}.long`)]), "season", t("unDia.season"))}
        <p class="muted wk-note">${esc(t("unDia.sun.why"))}</p>
      </section>
      ${panelKey()}
      <details class="dp-fold"><summary>${esc(t("unDia.exact"))}</summary>
        <table class="cl-table" data-table></table>
        <div class="muted wk-note" data-method></div></details>
      <p class="wk-note muted" data-source></p>`;
    const q = (s) => dock.querySelector(s);
    el = { say: q("[data-say]"), people: q("[data-people]"), sun: q("[data-sun]"), time: q("[data-time]"),
      slider: q("#ud-slot"), chart: q("[data-chart]"), chartCap: q("[data-chart-cap]"), verdicts: q("[data-verdicts]"),
      table: q("[data-table]"), method: q("[data-method]"), source: q("[data-source]"), vers: q(".sn-modes") };
    el.slider.oninput = () => {
      player.stop();
      set({ view: { slot: +el.slider.value } }, { hash: false });
    };
    el.slider.onchange = () => app.hash.update();
    bindPlayControl(dock, { toggle: togglePlay });
    syncPlayControl(dock, false, t("unDia.play"));
    dock.onclick = (e) => {
      const b = e.target.closest("[data-act],[data-day],[data-season],[data-ver]");
      if (!b) return;
      const d = b.dataset;
      if (d.act) set({ view: { activity: d.act } });
      else if (d.day) set({ view: { day: d.day } });
      else if (d.season) set({ season: d.season });
      else if (d.ver) set({ ver: d.ver });
    };
    el.vers.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      set({ ver: ver === SUN ? "people" : SUN });
      el.vers.querySelector(".on")?.focus();
    };
    el.source.textContent = t("unDia.source", { wave: doc.wave, n: int(doc.units[M.NATION].diaries) });
  }

  const press = (sel, on) => panel.dock.querySelectorAll(sel).forEach((b) => {
    const yes = on(b.dataset);
    b.classList.toggle("on", yes);
    b.setAttribute(b.getAttribute("role") === "radio" ? "aria-checked" : "aria-pressed", String(yes));
    if (b.getAttribute("role") === "radio") b.tabIndex = yes ? 0 : -1;
  });

  function render() {
    if (!doc || !el.say) return;
    const sun = ver === SUN, lg = lang();
    el.people.hidden = sun;
    el.sun.hidden = !sun;
    press("[data-ver]", (d) => d.ver === ver);
    press("[data-act]", (d) => d.act === view.activity);
    press("[data-day]", (d) => d.day === view.day);
    press("[data-season]", (d) => d.season === season);
    if (sun) renderSun(lg);
    else renderPeople(lg);
    renderTable();
    if (app.state.lens === lens) panel.updateKey(lens, lens.heading);
  }

  function renderPeople(lg) {
    el.time.textContent = time();
    if (+el.slider.value !== view.slot) el.slider.value = String(view.slot);
    el.slider.setAttribute("aria-valuetext", time());
    const spain = M.cell(doc, M.NATION, view).share, fig = M.shareWords(spain, lg, approxPct);
    el.say.textContent = t(`unDia.say.${view.day === "todos" ? "any" : "days"}`, { time: time(), doing: doing(),
      fig: fig.text, days: cap(t(`unDia.days.${view.day}`)) });
    const { above, below } = M.verdicts(doc, view);
    const list = (codes) => codes.map(name).join(", ");
    el.verdicts.textContent = !above.length && !below.length ? t("unDia.verdicts.none")
      : [above.length ? t("unDia.verdicts.above", { list: list(above) }) : "",
        below.length ? t("unDia.verdicts.below", { list: list(below) }) : ""].filter(Boolean).join(" ");
    renderChart();
  }

  function renderSun(lg) {
    if (!gaps[season]) {
      el.say.textContent = t("unDia.sun.working");
      return;
    }
    const { near, far } = M.lunchExtremes(gaps[season]), clockFact = M.lunchClock(doc);
    const placeOf = (i) => app.w.raw.counties[app.w.raw.county[i]]?.name || app.w.raw.states[owner[i]]?.name || "";
    el.say.textContent = [
      t(`unDia.sun.near.${season}`, { place: name(unitAt(near.cell)), when: M.minutesWords(near.gap, lg),
        side: t(near.gap >= 0 ? "unDia.sun.after" : "unDia.sun.before") }),
      t("unDia.sun.far", { place: placeOf(far.cell), when: M.minutesWords(far.gap, lg),
        side: t(far.gap >= 0 ? "unDia.sun.after" : "unDia.sun.before") }),
      clockFact.same ? t("unDia.sun.clock.same", { time: clockFact.time })
        : t("unDia.sun.clock.moves", { summer: clockFact.summer, winter: clockFact.winter }),
    ].join(" ");
  }

  // The day chart: the four activities of the chosen community (solid) over Spain's (dashed), and the slot.
  function renderChart() {
    if (!el.chart || !doc || ver === SUN) return;
    const { w, h, pad } = CHART, n = doc.slots;
    // x: the day from 06:00 to 06:00, each slot drawn at its middle
    const x = (k) => pad + (k / n) * (w - 2 * pad), y = (v) => h - pad - (v / 1000) * (h - 2 * pad);
    const path = (series) => series.map((v, k) => `${k ? "L" : "M"}${x(k + 0.5).toFixed(1)} ${y(v).toFixed(1)}`).join("");
    const lines = (u, dashed) => doc.activities.map((a) => `<path d="${path(doc.units[u].share[view.day][a.id])}" fill="none"
      stroke="${COLORS[a.id]}" stroke-width="${dashed ? 1 : 1.8}"${dashed ? ' stroke-dasharray="3 2" opacity=".75"' : ""}/>`).join("");
    const u = chartUnit && chartUnit !== M.NATION ? chartUnit : null;
    const ticks = [0, 36, 72, 108, n].map((k) => `<text x="${x(k).toFixed(1)}" y="${h + 10}" text-anchor="middle">${esc(time(k % n).slice(0, 2))}</text>`).join("");
    el.chart.innerHTML = `<svg viewBox="0 0 ${w} ${h + 14}" role="img" aria-label="${esc(t("unDia.chart.aria", { place: u ? name(u) : name(M.NATION) }))}">
      <line x1="${x(view.slot + 0.5).toFixed(1)}" x2="${x(view.slot + 0.5).toFixed(1)}" y1="${pad}" y2="${h - pad}" class="ud-cursor"/>
      ${lines(M.NATION, !!u)}${u ? lines(u, false) : ""}<g class="ud-ticks">${ticks}</g></svg>
      <p class="ud-legend">${doc.activities.map((a) => `<span><i style="background:${COLORS[a.id]}"></i>${esc(a.label)}</span>`).join("")}</p>`;
    el.chartCap.textContent = u ? t(pinned ? "unDia.chart.pinned" : "unDia.chart.unit", { place: name(u) }) : t("unDia.chart.spain");
  }

  function renderTable() {
    const codes = [M.NATION, ...Object.keys(doc.units).filter((c) => c !== M.NATION)];
    if (ver === SUN) {
      const hm = (m) => M.clockTenths(m, lang());
      el.table.innerHTML = `<caption>${esc(t("unDia.table.sun", { season: t(`unDia.season.${season}.long`) }))}</caption>
        <thead><tr><th scope="col"></th><th scope="col">${esc(t("unDia.table.centre"))}</th><th scope="col">${esc(t("unDia.table.diaries"))}</th></tr></thead>
        <tbody>${codes.map((c) => {
          const l = doc.lunch[c][season];
          return `<tr><th scope="row">${esc(name(c))}</th><td>${esc(hm(l.centre))} ± ${esc(fixed(l.margin, 1))}</td><td>${esc(int(l.diaries))}</td></tr>`;
        }).join("")}</tbody>`;
    } else {
      el.table.innerHTML = `<caption>${esc(t("unDia.table.people", { doing: doing(), time: time(), days: t(`unDia.days.${view.day}`) }))}</caption>
        <thead><tr><th scope="col"></th><th scope="col">%</th><th scope="col">${esc(t("unDia.table.diaries"))}</th><th scope="col">${esc(t("unDia.table.households"))}</th></tr></thead>
        <tbody>${codes.map((c) => {
          const x = M.cell(doc, c, view), u = doc.units[c];
          return `<tr><th scope="row">${esc(name(c))}</th><td>${esc(fixed(100 * x.share, 1))} ± ${esc(fixed(x.margin, 1))}</td><td>${esc(int(u.diaries))}</td><td>${esc(int(u.households))}</td></tr>`;
        }).join("")}</tbody>`;
    }
    const codesOf = (id) => doc.activities.find((a) => a.id === id).codes.join(", ");
    const next = doc.announced && doc.announced.wave > doc.wave;
    el.method.innerHTML = ["method", "deff", "chance", "codes", "main", "season", next ? "wave.next" : "wave"].map((k) => `<p>${esc(t(`unDia.fold.${k}`, {
      deff: fixed(doc.design_effect.deff, 2), cells: doc.design_effect.cells, wave: doc.wave,
      duerme: codesOf("duerme"), come: codesOf("come"), trabaja: codesOf("trabaja"), tele: codesOf("tele"),
      announced: doc.announced ? doc.announced.wave : "" }))}</p>`).join("");
  }
}
