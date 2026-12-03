// The sun lens, "Sol y reloj" / "Sun and clock", for a country whose page settings say `sunset: true` (pipeline/countries
// Page.sunset, written by pipeline/site.py). Spain's clocks run on Central European Time though nearly all of it lies
// west of Greenwich, so the sun sets very late in the west.
//
//   lens "atardecer" in the lens picker (Territorio / Land): each land hex coloured by the clock time of its sunset,
//     sunrise or solar noon, or by its hours of daylight, on the chosen day; the legend and the tooltip name that
//     quantity (`heading`), the tooltip gives the rest of the hex's day (`tip`, worked out for the hex under the
//     pointer), and the legend the spread across the country (its first and last hexes, and on Central European Time
//     alone when the Canaries are one of them)
//   mode "sun" (opens and closes with the lens): the left dock with the day (Spain's today by default; 21 June,
//     21 December, today) and the switch between the four times; on phones, where the dock covers the legend, the
//     dock repeats the colour key and the spread
//   quick pick «Cenar con luz» (DECISIONS A108, E315, E316): the sunset on 21 June of the chosen day's year; while
//     that day and mode are shown, the note adds Fisterra against Maó (Menorca): the end of civil twilight (duskOf)
//     and the year's latest sunset (latestSunset), worked out once per year
//   «¿Y si cambiamos la hora?» (DECISIONS E409-E411): a switch «Hora de Londres» and a choice of summer time twice a
//     year, all year or never give six clocks (clock.js); everything above is worked out again on the clock chosen,
//     which the legend's heading, the tooltip's "UTC+n" and the note name when it is not the official one; a tile
//     counts the land hexes where the sun rises after 9:00 on some January day, with «Ver enero» and the fold «Los
//     seis relojes» (every clock's exact figures), worked out once per year after the first paint
//   URL hash: #lens=atardecer&dia=2026-06-21&sol=puesta (also the link to «Cenar con luz»); &reloj=londres for an
//     imagined clock (the official one writes no key)
// Nothing is worked out until the panel first opens. The sun and the clocks live in solar.js; each hex is its centre's
// longitude and latitude (geo.js mapProjection).
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { approx } from "../../approx.js";
import { clock as hhmm, dayMonth, esc, int, longDate } from "../../format.js";
import { mapProjection } from "../../geo.js";
import { formatDuration } from "../../ui/lenses.js";
import * as S from "./solar.js";
import * as C from "./clock.js";

const LENS = "atardecer";
const MODE = "sun";
const DAY_KEY = "dia";
const MODE_KEY = "sol";
const CLOCK_KEY = "reloj";
const GROUP = "land";
const SOURCE = "noaa_solar";
const RAMP = ["#22285a", "#553a8a", "#a8467e", "#e5704f", "#ffcf6e"]; // night blue to evening gold, earliest to latest
const TIP_ORDER = ["sunrise", "noon", "sunset", "day"]; // the tooltip's day, in the order it happens
const PICKS = ["june", "december", "today", "dinner"];
// «Cenar con luz»: the far west of Galicia against the east of Menorca, one clock 13.5° of longitude apart.
const DINNER_PLACES = [[42.9076, -9.2635], [39.8885, 4.2658]]; // lat, lon; named in sun.dinner.note
const isDinner = (day, mode) => mode === "sunset" && day.m === 6 && day.d === 21;
// After the paint, when the browser is idle (some 130 ms on a phone-class CPU, measured at ×4 throttling).
const idle = (f) => (globalThis.requestIdleCallback ? requestIdleCallback(f, { timeout: 500 }) : setTimeout(f, 0));
const cancelIdle = (id) => (globalThis.cancelIdleCallback ? cancelIdleCallback(id) : clearTimeout(id));

export function install(app) {
  if (!country().sunset) return;
  const { w } = app;
  const proj = mapProjection(app.data.world.country?.projection);
  if (!proj) return;
  const n = w.grid.size;
  const placeOf = (i) => w.raw.counties[w.raw.county[i]]?.name || w.raw.states[w.raw.owner[i]]?.name || "";

  const lens = {
    id: LENS, group: GROUP, name: t("sun.lens.name"), icon: "l-sunset", emoji: "🌇", format: "clock", scale: "linear",
    domain: [0, 1], higher_is: "neutral", unit: "", source: SOURCE, also_sources: ["hora_oficial"], description: t("sun.lens.desc"), note: t("sun.lens.note"),
    scale_text: t("sun.scale"), ramp: RAMP, values: new Array(n).fill(null),
  };
  app.addLens(lens, { after: app.data.lenses.lenses.filter((l) => l.group === GROUP).at(-1)?.id });

  let points = null; // the land hexes' centres, on first paint
  let layer = null; // the chosen day and mode, once painted
  let day = null; // null until chosen: the panel opens on Spain's today
  let mode = "sunset";
  let clock = S.OFFICIAL; // one of clock.js CLOCKS
  const dinners = new Map(); // "year|clock" → the «Cenar con luz» sentence
  let year = null; // the year's sun of every hex (clock.js clockCache) and its fold, once worked out
  let pending = 0; // the idle callback that works it out

  // --- the lens --------------------------------------------------------------------------------------------------
  function landPoints() {
    const out = [];
    for (let i = 0; i < n; i++) {
      if (w.raw.owner[i] < 0) continue;
      const [lon, lat] = proj.inverse(w.grid.cx(i), w.grid.cy(i));
      out.push({ cell: i, lon, lat });
    }
    return out;
  }

  // The hex's day apart from the quantity the lens shows, and its clock: "Salida 06:53 · Mediodía solar 14:35 · CEST".
  const shown = (m, v) => (m === "day" ? formatDuration(v) : hhmm(v));
  function tip(i) {
    const s = layer?.days[i];
    if (!s) return "";
    const parts = TIP_ORDER.filter((m) => m !== mode).map((m) => t(`sun.tip.${m}`, { time: shown(m, s[m]) }));
    return [...parts, s.abbr].join(" · ");
  }

  // "Muxía (22:20 CEST)"; a duration has no zone.
  const at = (x) => `${placeOf(x.cell)} (${shown(mode, x.value)}${mode === "day" ? "" : ` ${x.abbr}`})`;
  const spread = (low, high) => ({ a: at(high), b: at(low), diff: formatDuration(high.value - low.value) });

  function paint() {
    points ??= landPoints();
    layer = S.sunLayer(points, n, day, mode, clock);
    const { low, high, zones } = layer;
    // When the extremes are on two clocks (the Canaries an hour behind), the spread includes that hour: give the one
    // without the Canaries too.
    const official = S.isOfficial(clock), ce = zones.CE, mixed = mode !== "day" && low.abbr !== high.abbr;
    const clockName = t(C.clockKey(clock));
    const note = [official ? "" : t("sun.clock.imagined", { clock: clockName }),
      `${t(`sun.mode.${mode}`)}, ${longDate(day.y, day.m, day.d)}.`, t("sun.spread", spread(low, high)),
      mixed ? t(official ? "sun.spread.ce" : "sun.spread.mainland", spread(ce.low, ce.high)) : "",
      isDinner(day, mode) ? dinnerNote(day.y) : "", t("sun.lens.note")].filter(Boolean).join(" ");
    const heading = official ? t(`sun.mode.${mode}`) : t("sun.clock.heading", { mode: t(`sun.mode.${mode}`), clock: clockName });
    Object.assign(lens, {
      values: layer.values, tip, heading, format: mode === "day" ? "duration" : "clock",
      domain: [low.value, Math.max(high.value, low.value + 1)], note,
    });
    if (app.state.lens === lens) app.refreshLens();
    update();
  }

  const panel = lensPanel(app, lens, {
    mode: MODE, width: 320, open: build,
    close: () => {
      document.body.classList.remove("sn-open");
      cancelIdle(pending);
      pending = 0;
    },
  });

  // A new day, mode or clock: painted at once while the panel is open, else when it opens.
  function set(next) {
    const d = next.day ?? day, m = next.mode ?? mode, c = next.clock ?? clock;
    if (d && day && S.sameDay(d, day) && m === mode && c === clock) return;
    day = d;
    mode = m;
    clock = c;
    if (panel.dock) paint();
    app.hash.update();
  }

  // The keys are written while the panel is open; any of them in a link opens it.
  const fromLink = (value) => {
    if (value == null) return; // without the key: today, or the day / mode already chosen
    set(value);
    if (app.mode !== MODE) app.setMode(MODE);
  };
  app.hash.register(DAY_KEY, {
    get: () => (app.mode === MODE && day ? S.isoDay(day) : null),
    set: (v) => {
      const d = S.parseDay(v);
      fromLink(d && { day: d });
    },
  });
  app.hash.register(MODE_KEY, {
    get: () => (app.mode === MODE ? S.MODE_SLUG[mode] : null),
    set: (v) => {
      const m = S.parseMode(v);
      fromLink(m && { mode: m });
    },
  });
  // The official clock writes no key, so a link without it (Back to before a switch) is the official clock; a value
  // that names no clock is ignored.
  app.hash.register(CLOCK_KEY, {
    get: () => (app.mode === MODE ? C.clockSlug(clock) || null : null),
    set: (v) => {
      if (v == null) return set({ clock: S.OFFICIAL });
      const c = C.parseClock(v);
      fromLink(c && { clock: c });
    },
  });

  // --- the dock --------------------------------------------------------------------------------------------------
  // Built once when the panel opens; a new day or time only updates it, so the date field keeps its focus.
  function build(dock) {
    day ??= S.spainToday();
    document.body.classList.add("sn-open");
    const modes = S.MODES.map((m) => `<button type="button" class="sn-mode" role="radio" data-mode="${m}">${esc(t(`sun.mode.${m}`))}</button>`).join("");
    const quick = PICKS.map((k) => `<button type="button" class="chip" data-pick="${k}">${esc(t(`sun.${k}`))}</button>`).join("");
    dock.innerHTML = `
      ${panelHead(lens.name, t("sun.close"))}
      <div class="sn-modes" role="radiogroup" aria-label="${esc(t("sun.modes"))}">${modes}</div>
      <label class="sn-day">${esc(t("sun.day"))} <input type="date" min="${S.FIRST_YEAR}-01-01" max="${S.LAST_YEAR}-12-31" required></label>
      <div class="chips" role="group" aria-label="${esc(t("sun.picks"))}">${quick}</div>
      ${clockBlock()}
      ${panelKey()}
      <p class="sn-note"></p>
      <p class="muted">${esc(t("sun.why"))}</p>`;
    const strip = dock.querySelector(".sn-modes");
    strip.onclick = (e) => {
      const b = e.target.closest("[data-mode]");
      if (b) set({ mode: b.dataset.mode });
    };
    strip.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      set({ mode: S.MODES[(S.MODES.indexOf(mode) + step + S.MODES.length) % S.MODES.length] });
      strip.querySelector(".on")?.focus();
    };
    // An emptied or impossible date puts the chosen day back in the field.
    dock.querySelector(".sn-day input").onchange = (e) => {
      const d = S.parseDay(e.target.value);
      if (d) set({ day: d });
      else update();
    };
    dock.querySelector(".chips").onclick = (e) => {
      const b = e.target.closest("[data-pick]");
      if (b) set(pick(b.dataset.pick));
    };
    const london = dock.querySelector(".sn-switch");
    london.onclick = () => set({ clock: C.clockAt(!clock.london, clock.season) });
    const seasons = dock.querySelector(".sn-seasons");
    seasons.onclick = (e) => {
      const b = e.target.closest("[data-season]");
      if (b) set({ clock: C.clockAt(clock.london, b.dataset.season) });
    };
    seasons.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const all = S.SEASONS, next = all[(all.indexOf(clock.season) + step + all.length) % all.length];
      set({ clock: C.clockAt(clock.london, next) });
      seasons.querySelector(".on")?.focus();
    };
    dock.querySelector(".sn-january").onclick = () => {
      const row = clockRow(clock);
      if (row) set({ day: { y: day.y, m: 1, d: row.latest.day }, mode: "sunrise" });
    };
    paint();
  }

  // «¿Y si cambiamos la hora?»: the two switches, the January tile and the fold, filled by update().
  function clockBlock() {
    const seasons = S.SEASONS.map((k) => `<button type="button" class="sn-mode sn-season" role="radio" data-season="${k}">${esc(t(`sun.clock.${k}`))}</button>`).join("");
    const head = ["clock", "count", "rise", "set"].map((k) => `<th scope="col">${esc(t(`sun.clock.table.${k}`))}</th>`).join("");
    return `<section class="sn-clock" aria-label="${esc(t("sun.clock.title"))}">
      <h3>${esc(t("sun.clock.title"))}</h3>
      <button type="button" class="sn-switch" role="switch" aria-checked="false"><i aria-hidden="true"></i>${esc(t("sun.clock.london"))}</button>
      <p class="sn-hint muted">${esc(t("sun.clock.london.hint"))}</p>
      <div class="sn-modes sn-seasons" role="radiogroup" aria-label="${esc(t("sun.clock.season"))}">${seasons}</div>
      <div class="sn-count" aria-live="polite"><b class="sn-count-n">…</b><span class="sn-count-label"></span></div>
      <p class="sn-count-vs"></p>
      <button type="button" class="chip sn-january" aria-pressed="false">${esc(t("sun.clock.january"))}</button>
      <details class="sn-table"><summary>${esc(t("sun.clock.table"))}</summary>
        <table><thead><tr>${head}</tr></thead><tbody></tbody></table>
        <p class="muted">${esc(t("sun.clock.table.note"))}</p></details>
    </section>`;
  }

  // The year's sun of every hex, for the tile and the fold: worked out when idle, the tile showing «…» till then.
  function ensureYear() {
    if (year?.cache.year === day.y || pending) return;
    pending = idle(() => {
      pending = 0;
      if (!panel.dock) return;
      const cache = C.clockCache(points, day.y);
      year = { cache, table: C.clockTable(cache) };
      update();
    });
  }

  // A clock's row of the fold for the chosen day's year (clock.js clockTable), or null until it is worked out.
  const clockRow = (c) => (year?.cache.year === day.y ? year.table.find((r) => r.clock === c) : null);

  function updateClock(dock) {
    const sw = dock.querySelector(".sn-switch");
    sw.setAttribute("aria-checked", String(clock.london));
    sw.classList.toggle("on", clock.london);
    dock.querySelectorAll(".sn-season").forEach((b) => {
      const on = b.dataset.season === clock.season;
      b.classList.toggle("on", on);
      b.setAttribute("aria-checked", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    dock.querySelector(".sn-count-label").textContent = t("sun.clock.count", { year: day.y });
    const row = clockRow(clock), today = clockRow(S.OFFICIAL);
    if (!row) ensureYear();
    dock.querySelector(".sn-count-n").textContent = row ? int(row.count) : "…";
    dock.querySelector(".sn-count-vs").textContent = !row || S.isOfficial(clock) ? ""
      : today.count === row.count ? t("sun.clock.count.vs.same")
        : today.count === 0 ? t("sun.clock.count.vs.none") : t("sun.clock.count.vs.n", { n: approx(today.count, lang()) });
    const jan = dock.querySelector(".sn-january"), onJan = !!row && mode === "sunrise" && day.m === 1 && day.d === row.latest.day;
    jan.disabled = !row;
    jan.classList.toggle("on", onJan);
    jan.setAttribute("aria-pressed", String(onJan));
    if (!row) return;
    const short = new Intl.DateTimeFormat(country().locale, { day: "numeric", month: "short", timeZone: "UTC" });
    const at = (x, jan) => t(jan ? "sun.clock.table.on" : "sun.clock.table.at",
      { time: hhmm(x.minutes), place: placeOf(x.cell), day: jan && short.format(new Date(Date.UTC(2000, 0, jan))) });
    dock.querySelector(".sn-table tbody").innerHTML = year.table.map((r) => `<tr${r.clock === clock ? ' class="on" aria-current="true"' : ""}>
      <th scope="row">${esc(t(`sun.clock.short.${r.slug || "oficial"}`))}</th><td>${esc(int(r.count))}</td>
      <td>${esc(at(r.latest, r.latest.day))}</td><td>${esc(at(r.sunset))}</td></tr>`).join("");
  }

  // The quick picks, as {day, mode?}: the solstices of the chosen day's year, Spain's today (read when asked, so a tab
  // left open past midnight moves on), and «Cenar con luz», the sunset on 21 June.
  function pick(k) {
    if (k === "today") return { day: S.spainToday() };
    const solstice = { y: day.y, m: k === "december" ? 12 : 6, d: 21 };
    return k === "dinner" ? { day: solstice, mode: "sunset" } : { day: solstice };
  }

  // «Cenar con luz»: Fisterra against Maó on 21 June of `year` (the spread above already gives the sunsets): until when
  // there is light, and the year's latest sunset, which is not on the solstice.
  // On the clock chosen.
  function dinnerNote(y) {
    const key = `${y}|${C.clockSlug(clock)}`;
    if (!dinners.has(key)) {
      const day21 = { y, m: 6, d: 21 };
      const [west, east] = DINNER_PLACES.map(([lat, lon]) => ({ dusk: S.duskOf(day21, lat, lon, clock),
        latest: S.latestSunset(y, lat, lon, clock) }));
      dinners.set(key, t("sun.dinner.note", {
        abbr: S.clockOf("CE", day21, clock).abbr, aDusk: hhmm(west.dusk), bDusk: hhmm(east.dusk), diff: formatDuration(west.dusk - east.dusk),
        aLatest: hhmm(west.latest.minutes), aLatestDay: dayMonth(west.latest.day.m, west.latest.day.d),
        bLatest: hhmm(east.latest.minutes), bLatestDay: dayMonth(east.latest.day.m, east.latest.day.d),
      }));
    }
    return dinners.get(key);
  }

  function update() {
    const dock = panel.dock;
    if (!dock || !layer) return;
    dock.querySelectorAll(".sn-mode").forEach((b) => {
      const on = b.dataset.mode === mode;
      b.classList.toggle("on", on);
      b.setAttribute("aria-checked", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    dock.querySelectorAll("[data-pick]").forEach((b) => {
      const p = pick(b.dataset.pick), on = S.sameDay(p.day, day) && (!p.mode || p.mode === mode);
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
    const input = dock.querySelector(".sn-day input");
    if (input.value !== S.isoDay(day)) input.value = S.isoDay(day);
    updateClock(dock);
    panel.updateKey(lens, lens.heading); // the key's caption, as the legend's title
    dock.querySelector(".sn-note").textContent = lens.note;
  }
}
