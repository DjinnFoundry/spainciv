// The climate of the month, "Clima del mes" / "Climate this month", on a map whose data has clima.json (Spain).
//
//   lenses clima_temp, clima_lluvia, clima_heladas, clima_noches, clima_sol in the lens picker (Territorio / Land):
//     each land hex coloured by the month's mean temperature, rain, frost days or tropical nights (AEMET's ROCIO grid,
//     averaged over 1991-2020 by spainciv) or, on the hexes of the WMO stations that measure it, sunshine; one scale
//     for the twelve months, and the tooltip says where each value comes from (season.js)
//   static layer "clima-sun" (sunshine lens only): a disc DISC_PX across on each station's hex at any zoom, in the
//     lens's colours, with the station's own tooltip (it wins over the sites under it)
//   mode "clima" (opens and closes with any of the five): the left dock with the month strip (bars: AEMET's normal for
//     peninsular Spain), the five variables, the colour key on phones (where the sheet covers the legend), the
//     Walter-Lieth diagram of the province under the pointer (a click or a tap pins it; walter.js) with its twelve
//     months, and the link to the fiestas of the same month
//   future mode, on a map whose data also has clima_futuro.json: a horizon row (observed 1991-2020 or one of three
//     30-year horizons) and, with a horizon, a scenario row. The four projected lenses then show each hex's change
//     against 1971-2000 (the ensemble of 11 CMIP6 models, Escenarios-PNACC 2024; future.js) on one scale per variable;
//     the month strip shows Spain's change, the province table the annual change for every horizon and scenario (it
//     takes the place of the diagram), and static layer "clima-hatch" hatches the hexes where fewer than 80 % of the
//     models agree on the sign. Sunshine has no projection: its tab is off, and picking it goes back to the observed.
//     The data loads on the first pick of a horizon, one scenario-horizon file at a time.
//   URL hash: #lens=clima_temp&mes=1; #lens=clima_lluvia alone opens this month (the month is ext/month.js);
//     &clima_horizonte=2041-2070&escenario=ssp245 the future mode (no escenario: SSP2-4.5; an old link's
//     &horizonte=2041-2070 still opens it, future.js LEGACY_HORIZON)
// clima.json is loaded the first time the panel opens; until then the lenses have no domain and the legend shows only
// their name. A new month, variable, horizon or scenario repaints the lens once; nothing moves.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { css, parseHex, rampColor } from "../../color.js";
import { esc, fixed, int } from "../../format.js";
import { mapProjection } from "../../geo.js";
import { landCells } from "../../hex.js";
import { glyph } from "../../ui/icon.js";
import { formatLensValue } from "../../ui/lenses.js";
import { lensScale, stateCodeAt } from "../../world.js";
import { currentMonth, monthLinks, monthName as nameOf, monthState, monthStrip } from "../month.js";
import * as F from "./future.js";
import * as S from "./season.js";
import { walterSvg } from "./walter.js";

const MODE = "clima";
const GROUP = "land";
const ICON = { temp: "l-temperature", prec: "l-rain", frost: "l-frost", tropical: "l-tropical", sun: "l-sunshine" };
const EMOJI = { temp: "🌡️", prec: "🌧️", frost: "❄️", tropical: "🌙", sun: "☀️" };
const SOURCE = { temp: "aemet_rocio", prec: "aemet_rocio", frost: "aemet_rocio", tropical: "aemet_rocio", sun: "omm_normales_es" };
const RULES = {
  temp: ["grid", "province"], prec: ["grid", "rain", "province"], frost: ["grid", "frost"], tropical: ["grid", "tropical"],
  sun: ["sun", "station"],
};
const FUTURE_RULES = { temp: [], prec: ["dry"], frost: ["frost"], tropical: ["tropical"] }; // after model, change, reference
const TABLE = ["tmed", "tmax", "tmin", "prec"];
const SUN_Z = 88; // above the sites (65-67) and the resources (80), under the state names (90)
const HATCH_Z = 87; // the agreement hatch: over the lens colours and the sites, under the sunshine discs
// A sunshine station's disc, in css px across: several hexes at the country view, a dot inside its own (coloured) hex
// close up, where a bigger disc would hide the names of the sites around it.
const DISC_PX = 14;

export function install(app) {
  if (!country().data?.includes("clima")) return;
  const { w } = app;
  const n = w.grid.size;
  const proj = mapProjection(app.data.world.country?.projection);
  const locale = () => country().locale;
  const monthName = (m) => nameOf(m, locale());
  const provinceOf = (i) => stateCodeAt(w, i);
  const provinceName = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  const touch = () => !!app.isMobile?.();
  const hasFuture = !!country().data?.includes("clima_futuro");
  // «Lluvia» counts millimetres a month and «Paraguas sí o no» rainy days a year: its note names that lens by its own
  // title (DECISIONS A127, E325)
  const paraguas = app.lensById.get("paraguas");
  const rainNote = paraguas ? t("clima.note.prec", { other: paraguas.name }) : "";

  const lenses = new Map(S.VARIABLES.map((v) => [v, {
    id: S.LENS_ID[v], group: GROUP, name: t(`clima.lens.${v}`), icon: ICON[v], emoji: EMOJI[v], format: "float", decimals: 1,
    scale: S.SCALE[v], domain: null, higher_is: "neutral", unit: t(`clima.unit.${v}`), source: SOURCE[v],
    description: t(`clima.desc.${v}`), scale_text: t("clima.scale"), ramp: S.RAMPS[v], values: new Array(n).fill(null),
    heading: t("clima.loading"), click_hint: t("clima.tip.click"),
  }]));
  // What the observed mode writes back on a lens the future mode changed.
  const observed = new Map([...lenses].map(([v, l]) => [v, { ramp: l.ramp, scale: l.scale, unit: l.unit, decimals: l.decimals, signed: false,
    source: l.source, click_hint: l.click_hint }]));
  let after = app.data.lenses.lenses.filter((l) => l.group === GROUP).at(-1)?.id;
  for (const lens of lenses.values()) {
    app.addLens(lens, { after });
    after = lens.id;
  }
  const variableOf = (l) => S.VARIABLES.find((v) => lenses.get(v) === l) ?? null;
  const sunLens = lenses.get("sun");
  const projected = (v) => F.PROJECTED.includes(v);

  const ms = monthState(app);
  let variable = "temp";
  let model = null; // clima.json on this map, once loaded
  let built = false; // the dock holds the panel (build() ran since it opened), not the loading line
  let shown = null, pinned = null; // the province of the diagram, and whether a click fixed it
  let token = 0;
  // The future mode: pick = {scenario, period} or null (observed); future = clima_futuro.json's model, once loaded.
  let pick = null, future = null, futureLoad = null, pickToken = 0, hatchOn = true;
  let target = null; // the pick last asked for: what pick becomes once its file is in (a scenario click builds on it)
  let scenario = F.DEFAULT_SCENARIO; // the scenario a horizon opens with, kept while the observed mode is shown
  const wanted = { horizon: null, scenario: null }; // the URL's values, applied once they have both been read

  // --- the lenses ------------------------------------------------------------------------------------------------
  // All five take the month at once (a few ms), so moving between them paints the map once; only the one on screen
  // is repainted now, once.
  function paint() {
    const m = ms.month;
    for (const [v, lens] of lenses) {
      if (pick && projected(v)) paintFuture(v, lens, m);
      else paintObserved(v, lens, m);
    }
    if (variableOf(app.state.lens)) app.refreshLens();
  }

  function paintObserved(v, lens, m) {
    const L = S.layer(model, v, m);
    const value = { temp: (x) => fixed(x, 1), int, lens: (x) => formatLensValue(lens, x) };
    Object.assign(lens, observed.get(v), {
      values: L.values, domain: L.domain,
      tip: (i) => S.tipLines(L.facts(i), { say: t, value, frost: v === "frost", month: monthName(m) }),
      heading: t("clima.heading", { what: lens.name, month: monthName(m) }),
      note: [t(v === "sun" ? "clima.note.station" : "clima.note.grid", { month: monthName(m) }), v === "prec" ? rainNote : ""]
        .filter(Boolean).join(" "),
      null_label: t(`clima.none.${v === "sun" || v === "frost" || v === "tropical" ? v : "any"}`),
    });
  }

  function paintFuture(v, lens, m) {
    const L = F.futureLayer(future, v, m, pick);
    const doc = future.doc, models = doc.models;
    const obs = S.layer(model, v, m);
    const plain = observed.get(v);
    const tmax = { format: "float", decimals: 1, signed: true, unit: t("clima.unit.temp") };
    const fmt = {
      change: (x) => formatLensValue(lens, x),
      model: (x) => formatLensValue({ format: "float", decimals: 1, unit: plain.unit }, x), // as the observed line
      tmax: (x) => formatLensValue(tmax, x),
    };
    Object.assign(lens, {
      values: L.values, domain: L.domain, ramp: F.RAMPS[v], scale: "linear", decimals: F.DECIMALS[v], signed: true,
      unit: v === "prec" ? t("clima.futuro.unit.prec") : plain.unit, source: "adaptecca_cmip6",
      tip: (i) => F.futureTipLines(L.facts(i), {
        say: t, fmt, models, variable: v,
        observed: obs.values[i] != null && obs.facts(i)?.source === "grid" ? formatLensValue({ ...lens, ...plain }, obs.values[i]) : null,
      }),
      heading: t("clima.futuro.heading", { what: lens.name, month: monthName(m), years: F.HORIZON_YEARS[pick.period], scenario: F.scenarioName(pick.scenario) }),
      note: t("clima.futuro.note", { n: models }),
      null_label: t(v === "prec" ? "clima.futuro.none.prec" : "clima.futuro.none"),
      click_hint: t("clima.futuro.click"),
    });
  }

  const panel = lensPanel(app, [...lenses.values()], {
    mode: MODE, label: t("clima.mode"), pick: () => lenses.get(variable),
    open(dock) {
      built = false;
      dock.innerHTML = `<p class="muted">${esc(t("clima.loading"))}</p>`;
      load(++token);
    },
    close() {
      token++;
      pickToken++;
      built = false;
      pinned = shown = null;
      pick = target = null; // a panel opened again starts on the observed climate, unless its link says otherwise
      wanted.horizon = wanted.scenario = null;
    },
  });

  async function load(my) {
    const doc = await app.loadData("clima").catch(() => null);
    if (my !== token) return; // closed meanwhile
    const { dock } = panel;
    if (!doc?.cells || !proj) {
      dock.innerHTML = `<p class="muted">${esc(t("clima.loadError"))}</p>`;
      for (const lens of lenses.values()) lens.heading = t("clima.loadError");
      app.refreshLens();
      return;
    }
    model ??= S.climateModel(doc, { n, province: provinceOf, lonlat: (i) => proj.inverse(w.grid.cx(i), w.grid.cy(i)) });
    variable = variableOf(app.state.lens) ?? variable;
    build(dock);
    paint();
    update();
    if (wanted.horizon) applyWanted();
  }

  // Another of the five lenses (a tab, the lens picker, Back): the panel stays and shows it once it is built.
  // Sunshine has no projection: picking it goes back to the observed climate.
  app.on("lens", (l) => {
    const v = variableOf(l);
    if (!v || v === variable) return;
    variable = v;
    if (pick && !projected(v)) {
      setPick(null);
      return;
    }
    update();
  });

  ms.page({
    id: MODE, lensIds: [...lenses.values()].map((l) => l.id), active: () => app.mode === MODE, open: () => app.setMode(MODE),
    linkLabel: (m) => t("clima.link", { month: monthName(m) }),
    onMonth() {
      if (model && built) {
        paint();
        update();
      }
    },
  });

  // --- the future mode -------------------------------------------------------------------------------------------
  function loadFuture() {
    futureLoad ??= app.loadData("clima_futuro").then((doc) => {
      if (!doc?.ref) throw new Error("clima_futuro.json");
      future = F.futureModel(doc, { n, cells: landCells(w.raw.owner) });
      return future;
    }).catch((err) => {
      futureLoad = null; // a later pick tries again
      throw err;
    });
    return futureLoad;
  }

  async function loadCombo(p) {
    const key = F.comboKey(p.scenario, p.period);
    if (future.combos.has(key)) return;
    const file = await app.loadData(`clima_futuro_${key}`);
    if (!file?.change) throw new Error(`clima_futuro_${key}.json`);
    F.addCombo(future, file);
  }

  // While a pick's files load: the button that asked for it (the horizon, or the scenario of the horizon on screen)
  // is marked busy and the summary says so; update() or a failure clears it.
  function pending(p) {
    const dock = built && panel.dock;
    if (!dock) return;
    const busy = (b, on) => {
      b.setAttribute("aria-busy", String(on));
      b.classList.toggle("pending", on);
    };
    const sameHorizon = !!p && p.period === pick?.period;
    dock.querySelectorAll("[data-h]").forEach((b) => busy(b, !!p && !sameHorizon && b.dataset.h === p.period));
    dock.querySelectorAll("[data-s]").forEach((b) => busy(b, sameHorizon && b.dataset.s === p.scenario));
    if (p) dock.querySelector(".cl-sum").textContent = t("clima.futuro.loading");
  }

  // Show the observed climate (null) or a scenario and horizon: loads what it needs, then repaints once.
  async function setPick(p) {
    const my = ++pickToken;
    target = p;
    if (p) {
      scenario = p.scenario;
      if (!future?.combos.has(F.comboKey(p.scenario, p.period))) pending(p);
      try {
        await loadFuture();
        await loadCombo(p);
      } catch {
        if (my !== pickToken) return;
        target = pick; // the pick on screen stays
        pending(null);
        const sum = panel.dock?.querySelector(".cl-sum");
        if (sum) sum.textContent = t("clima.futuro.loadError");
        app.hash.update(); // the URL names the pick on screen again
        return;
      }
    }
    if (my !== pickToken) return; // another pick, or the panel closed, meanwhile
    pick = p;
    if (model && built) {
      paint();
      update();
      chart(shown);
    }
    app.hash.update();
  }

  // The URL's horizon and scenario: read together once both setters have run (a microtask), and only once the
  // panel holds clima.json (load() applies them otherwise). A horizon with the sunshine lens is dropped.
  let applyQueued = false;
  function applyWanted() {
    applyQueued = false;
    if (!hasFuture || !model || !built) return; // load() calls back
    const p = F.pickFromHash(wanted, variable);
    if (p && pick && p.period === pick.period && p.scenario === pick.scenario) return;
    if (p || pick) setPick(p);
    else if (wanted.horizon) app.hash.update(); // a horizon with sunshine, or an unknown one: dropped from the URL
  }
  const queueApply = () => {
    if (applyQueued) return;
    applyQueued = true;
    queueMicrotask(applyWanted);
  };
  if (hasFuture) {
    for (const [part, key] of Object.entries(F.HASH_KEYS)) {
      app.hash.register(key, {
        // While clima.json or a pick's files load, the URL keeps what was asked for (the link's keys, the pick on its
        // way), so a write meanwhile does not drop it.
        get: () => (app.mode !== MODE ? null : built ? F.hashKeys(target, variable)[part] : wanted[part]),
        set(v) {
          wanted[part] = v ?? null;
          queueApply();
        },
        legacy: part === "horizon" ? F.LEGACY_HORIZON : undefined,
      });
    }
  }

  // The agreement hatch: two short diagonal strokes on each hex where fewer than 80 % of the models agree on the
  // sign of the change, drawn into the cached map (its sig changes with the pick, the variable and the month).
  app.registerStaticLayer({
    id: "clima-hatch", z: HATCH_Z,
    visible: () => hasFuture && hatchOn && !!pick && !!future && projected(variableOf(app.state.lens)),
    sig: () => `${pick.scenario}|${pick.period}|${variableOf(app.state.lens)}|${ms.month}`,
    draw(ctx, vp, _w, o) {
      const L = F.futureLayer(future, variableOf(app.state.lens), ms.month, pick);
      const R = w.grid.R, a = 0.3 * R, px = R / o.Rpx; // km per css px
      ctx.beginPath();
      for (const c of future.ctx.cells) {
        if (!L.hatched(c)) continue;
        const x = w.grid.cx(c), y = w.grid.cy(c);
        if (x + R < vp.x0 || x - R > vp.x1 || y + R < vp.y0 || y - R > vp.y1) continue;
        for (const d of [-0.25 * R, 0.25 * R]) { // two parallel strokes, offset across their direction
          ctx.moveTo(x + d - a, y + d + a);
          ctx.lineTo(x + d + a, y + d - a);
        }
      }
      ctx.lineWidth = Math.max(px, 0.06 * R);
      ctx.strokeStyle = "rgba(20,16,10,.55)";
      ctx.stroke();
    },
  });

  // --- the sunshine stations -------------------------------------------------------------------------------------
  // 76 hexes among thousands: a disc of DISC_PX on each, in the lens's colour, so the lens reads at the country view
  // too. Drawn into the cached map (it changes with the lens and the month, which repaint it anyway).
  const sunStations = () => model.doc.stations.filter((s) => s.sun);
  const discKm = (Rpx) => (DISC_PX / 2) * (w.grid.R / Rpx);
  app.registerStaticLayer({
    id: "clima-sun", z: SUN_Z,
    visible: () => !!model && app.state.lens === sunLens && !!sunLens.domain,
    sig: () => String(ms.month),
    draw(ctx, vp, _w, o) {
      const scale = lensScale(sunLens), stops = sunLens.ramp.map(parseHex);
      const r = discKm(o.Rpx), px = w.grid.R / o.Rpx; // km per css px
      for (const s of sunStations()) {
        const x = w.grid.cx(s.cell), y = w.grid.cy(s.cell);
        if (x + r < vp.x0 || x - r > vp.x1 || y + r < vp.y0 || y - r > vp.y1) continue;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, 2 * Math.PI);
        ctx.fillStyle = css(rampColor(stops, scale(s.sun[ms.month - 1])));
        ctx.fill();
        ctx.lineWidth = 2 * px;
        ctx.strokeStyle = "rgba(20,16,10,.85)";
        ctx.stroke();
        ctx.lineWidth = px;
        ctx.strokeStyle = "rgba(255,240,200,.9)";
        ctx.stroke();
      }
    },
    hit(x, y, Rpx) {
      const r = discKm(Rpx);
      let best = null, bd = r;
      for (const s of sunStations()) {
        const d = Math.hypot(w.grid.cx(s.cell) - x, w.grid.cy(s.cell) - y);
        if (d <= bd) [best, bd] = [s, d];
      }
      return best;
    },
    tooltip(s) {
      const m = ms.month;
      return `<b>${esc(t("clima.tip.stationName", { name: s.name }))}</b> <span class="muted">· ${int(s.alt)} m</span><br>`
        + `${esc(provinceName.get(s.province) || s.province)}<br>`
        + `${glyph(sunLens, 13)} ${esc(sunLens.heading)}: <b>${esc(formatLensValue(sunLens, s.sun[m - 1]))}</b><br>`
        + `<span class="muted">${esc(t("clima.tip.sunStation", { hours: int(S.annualSun(s)) }))}</span><br>`
        + `<span class="muted">${esc(t("clima.tip.click"))}</span>`;
    },
  });

  // --- the province's diagram, or its table of projections -------------------------------------------------------
  app.on("hover", (h) => {
    if (!built || !model || pinned) return;
    const code = provinceOf(h.cell);
    if (code && code !== shown) chart(code);
  });
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !model || ev.city) return false;
    const code = provinceOf(ev.cell);
    if (!code) return false;
    pinned = code;
    chart(code);
    // On a phone the diagram is below the fold of the sheet: bring it up.
    if (touch()) panel.dock?.querySelector(".cl-chart")?.scrollIntoView?.({ block: "start", behavior: "smooth" });
    return true;
  });

  // --- the dock --------------------------------------------------------------------------------------------------
  // Built once when the data is in; a new month, variable or pick only updates it.
  function build(dock) {
    const tabs = S.VARIABLES.map((v) => `<button type="button" class="cl-tab" role="tab" data-v="${v}">${esc(lenses.get(v).name)}</button>`).join("");
    const horizons = hasFuture ? `
      <div class="cl-horizon" role="radiogroup" aria-label="${esc(t("clima.futuro.horizon"))}">
        <button type="button" class="cl-opt" role="radio" data-h="" title="${esc(t("clima.futuro.observed.title"))}">${esc(t("clima.futuro.observed"))}</button>
        ${F.HORIZONS.map((p) => `<button type="button" class="cl-opt" role="radio" data-h="${p}">${esc(F.HORIZON_YEARS[p])}</button>`).join("")}
      </div>
      <div class="cl-scen" role="radiogroup" aria-label="${esc(t("clima.futuro.scenario"))}" hidden>
        ${F.SCENARIOS.map((s) => `<button type="button" class="cl-opt" role="radio" data-s="${s}">${esc(t(`clima.futuro.${s}`))}</button>`).join("")}
      </div>` : "";
    dock.innerHTML = `
      ${panelHead("", t("clima.close"))}
      ${horizons}
      <div class="ms-strip" aria-label="${esc(t("clima.months"))}"></div>
      <div class="cl-tabs" role="tablist" aria-label="${esc(t("clima.variables"))}">${tabs}</div>
      ${panelKey()}
      <p class="cl-sum"></p>
      <p class="cl-rule muted"></p>
      ${hasFuture ? `<label class="cl-hatch muted" hidden><input type="checkbox" checked> ${esc(t("clima.futuro.hatch"))}</label>` : ""}
      <section class="cl-chart" aria-live="polite"></section>
      <div class="cl-links"></div>
      <p class="cl-credit muted"></p>`;
    built = true;
    dock.querySelector(".cl-tabs").onclick = (e) => {
      const b = e.target.closest("[data-v]");
      if (b && !b.disabled) app.setLens(lenses.get(b.dataset.v));
    };
    dock.querySelector(".cl-tabs").onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const open = S.VARIABLES.filter((v) => !(pick && !projected(v)));
      const next = open[(open.indexOf(variable) + step + open.length) % open.length];
      app.setLens(lenses.get(next));
      dock.querySelector(`.cl-tab[data-v="${next}"]`)?.focus();
    };
    if (hasFuture) {
      dock.querySelector(".cl-horizon").onclick = (e) => {
        const b = e.target.closest("[data-h]");
        if (!b) return;
        if (!b.dataset.h) setPick(null);
        else setPick({ scenario, period: b.dataset.h });
      };
      dock.querySelector(".cl-scen").onclick = (e) => {
        const b = e.target.closest("[data-s]");
        if (b && target) setPick({ scenario: b.dataset.s, period: target.period }); // a horizon may still be loading
      };
      dock.querySelector(".cl-hatch input").onchange = (e) => {
        hatchOn = e.target.checked;
        app.requestDraw?.();
      };
    }
    dock.querySelector(".cl-links").onclick = ms.follow;
    dock.querySelector(".cl-chart").onclick = (e) => {
      if (!e.target.closest("[data-unpin]")) return;
      pinned = null;
      chart(shown);
    };
    chart(shown);
  }

  // The summary under the tabs: AEMET's normal for peninsular Spain (temperature, rain), spainciv's mean of the land
  // hexes (tropical nights), else the stations with the most and the least of it (frost, sunshine); in future mode,
  // Spain's change and the models' annual range.
  function summary(lens, month) {
    if (pick && projected(variable)) {
      const s = F.spainChange(future, pick, variable);
      return t("clima.futuro.summary", {
        month: monthName(month), years: F.HORIZON_YEARS[pick.period], scenario: F.scenarioName(pick.scenario),
        value: formatLensValue(lens, s.months[month - 1]), n: future.doc.models,
        min: formatLensValue(lens, s.min), max: formatLensValue(lens, s.max),
      });
    }
    const doc = model.doc;
    const row = { temp: doc.peninsular.tmed, prec: doc.peninsular.prec }[variable];
    if (row) return t("clima.peninsular", { month: monthName(month), value: formatLensValue(lens, row[month - 1]) });
    if (variable === "tropical") return t("clima.landmean.tropical", { month: monthName(month), value: formatLensValue(lens, S.landMean(doc, "tropical", month)) });
    const ex = S.stationExtremes(doc, variable, month);
    if (!ex) return t(`clima.extremes.${variable}.none`, { month: monthName(month) });
    return t(`clima.extremes.${variable}`, {
      month: monthName(month), top: ex.top.name, max: formatLensValue(lens, ex.top.value),
      bottom: ex.bottom.name, min: formatLensValue(lens, ex.bottom.value),
    });
  }

  function update() {
    const dock = panel.dock;
    if (!dock || !model || !built) return;
    const { month } = ms, doc = model.doc, lens = lenses.get(variable);
    const ahead = !!pick && projected(variable);
    dock.querySelector(".lens-panel-head h2").textContent = month === currentMonth() ? t("clima.title.now") : t("clima.title", { month: monthName(month) });
    let bar, label, tone;
    if (ahead) {
      const bars = F.spainBars(future, pick, variable), s = F.spainChange(future, pick, variable);
      bar = (m) => bars[m - 1];
      tone = (m) => (s.months[m - 1] < 0 ? "down" : null); // a fall (less rain, fewer frosts) in another colour
      label = (m) => t("clima.futuro.bar", { month: monthName(m), value: formatLensValue(lens, s.months[m - 1]) });
    } else {
      const bars = S.stripBars(doc, variable);
      const row = { temp: doc.peninsular.tmed, prec: doc.peninsular.prec }[variable];
      bar = bars ? (m) => bars[m - 1] : undefined;
      label = row ? (m) => t("clima.month.bar", { month: monthName(m), value: formatLensValue(lens, row[m - 1]) }) : undefined;
    }
    monthStrip(dock.querySelector(".ms-strip"), { month, locale: locale(), bar, tone, onPick: (m) => ms.set(m), label });
    dock.querySelectorAll(".cl-tab").forEach((b) => {
      const on = b.dataset.v === variable;
      const off = !!pick && !projected(b.dataset.v);
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
      b.disabled = off;
      if (off) b.title = t("clima.futuro.sunOff");
      else b.removeAttribute("title");
    });
    if (hasFuture) {
      dock.querySelectorAll("[data-h]").forEach((b) => {
        const on = (b.dataset.h || null) === (pick?.period ?? null);
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", String(on));
      });
      dock.querySelector(".cl-scen").hidden = !pick;
      dock.querySelectorAll("[data-s]").forEach((b) => {
        const on = b.dataset.s === pick?.scenario;
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", String(on));
      });
      dock.querySelector(".cl-hatch").hidden = !ahead;
    }
    panel.updateKey(lens, lens.heading); // the key's caption, as the legend's title
    dock.querySelector(".cl-sum").textContent = summary(lens, month);
    if (hasFuture) pending(target !== pick ? target : null); // a pick still loading keeps its mark
    dock.querySelector(".cl-rule").textContent = ahead
      ? ["model", "change", "reference", "agreement", ...FUTURE_RULES[variable]].map((k) => future.doc.rules[k]).join(" ")
      : RULES[variable].map((k) => doc.rules[k]).join(" ");
    dock.querySelector(".cl-credit").textContent = pick ? t("clima.futuro.credit") : t("clima.credit");
    dock.querySelector(".cl-links").innerHTML = monthLinks(ms, MODE);
  }

  function chart(code) {
    const host = built && panel.dock?.querySelector(".cl-chart");
    if (!host || !model) return;
    shown = code;
    if (pick) return table(host, code);
    const p = code && model.doc.provinces[code];
    const how = (k) => t(touch() ? `${k}.touch` : k);
    if (!p) {
      host.innerHTML = `<h3>${esc(t("clima.chart.title"))}</h3><p class="muted">${esc(how("clima.chart.hint"))}</p>`;
      return;
    }
    const period = model.doc.provinces_period;
    const short = Array.from({ length: 12 }, (_, k) => nameOf(k + 1, locale(), "narrow"));
    const svg = walterSvg({
      tmed: p.tmed, prec: p.prec, tmin: p.tmin, place: provinceName.get(code) || code, period,
      months: short, num: (v, d) => fixed(v, d), labels: { frost: t("clima.chart.frost") }, id: "cl-wl",
    });
    const rows = Array.from({ length: 12 }, (_, k) => `<tr><th scope="row">${esc(nameOf(k + 1, locale(), "short").replace(/\.$/, ""))}</th>${TABLE.map((v) => `<td>${esc(fixed(p[v][k], 1))}</td>`).join("")}</tr>`).join("");
    const head = TABLE.map((v) => `<th scope="col">${esc(t(`clima.table.${v}`))}</th>`).join("");
    host.innerHTML = `
      <h3>${esc(t("clima.chart.title"))}${pinned ? ` <button type="button" class="ms-link" data-unpin>${esc(t("clima.chart.unpin"))}</button>` : ""}</h3>
      <p class="muted cl-chart-how">${esc(how(pinned ? "clima.chart.pinned" : "clima.chart.hover"))}</p>
      ${svg}
      <p class="muted cl-cap">${esc(t("clima.chart.caption"))}</p>
      <table class="cl-table"><caption>${esc(t("clima.table.caption", { place: provinceName.get(code) || code, period }))}</caption>
        <thead><tr><th></th>${head}</tr></thead><tbody>${rows}</tbody></table>`;
  }

  // The province's annual change in future mode: a row per horizon, a column per scenario, the shown one marked;
  // sunshine (no projection) never reaches here, as a pick drops it.
  function table(host, code) {
    const lens = lenses.get(variable);
    const how = (k) => t(touch() ? `${k}.touch` : k);
    const rows = code && projected(variable) && F.provinceTable(future, code, variable);
    const title = `<h3>${esc(t("clima.futuro.table.title", { what: lens.name }))}${pinned ? ` <button type="button" class="ms-link" data-unpin>${esc(t("clima.chart.unpin"))}</button>` : ""}</h3>`;
    if (!rows) {
      host.innerHTML = `${title}<p class="muted">${esc(how("clima.futuro.table.hint"))}</p>`;
      return;
    }
    const place = provinceName.get(code) || code;
    const head = F.SCENARIOS.map((s) => `<th scope="col">${esc(F.scenarioName(s))}</th>`).join("");
    const body = rows.map((r) => `<tr><th scope="row">${esc(r.years)}</th>${r.cells.map((c) => {
      const on = c.scenario === pick.scenario && r.period === pick.period;
      const range = c.min != null && c.max != null ? `<small>${esc(formatLensValue(lens, c.min))} … ${esc(formatLensValue(lens, c.max))}</small>` : "";
      return `<td${on ? ' class="on" aria-current="true"' : ""}>${esc(formatLensValue(lens, c.change))}${range}</td>`;
    }).join("")}</tr>`).join("");
    host.innerHTML = `${title}
      <p class="muted cl-chart-how">${esc(how(pinned ? "clima.chart.pinned" : "clima.chart.hover"))}</p>
      <table class="cl-ftable"><caption>${esc(t("clima.futuro.table.caption", { place, n: future.doc.models }))}</caption>
        <thead><tr><th></th>${head}</tr></thead><tbody>${body}</tbody></table>`;
  }
}
