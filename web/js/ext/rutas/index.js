// "En coche desde …" and the panel "De A a B", on a map whose data has rutas.json (Spain; DECISIONS A86, A87,
// E255-E258; the train of A151, E414, E415).
//
//   lens "coche" in Daily life, after "rail_madrid" (or "hospital"): the driving time from the departure hex to every
//     land hex, over OpenStreetMap's roads at OSRM's car speeds, without traffic; Madrid when no link names another
//   mode "ruta" (app/lensPanel.js): two tabs. «Ruta»: departure and destination (a tap on the map sets the
//     destination, or the departure after «Elegir en el mapa»; a list of the 86 urban areas for each; ⇄ swaps them),
//     the time, the km, the two roads with most km, the places on the way, the rules and the speeds. «¿Cuánto se
//     tarda?»: two urban areas drawn at random, a guess on a slider, the answer and a verdict; a tally for this visit.
//     The game keeps its own pair: it never changes the Ruta tab's ends, the lens or the link, and while a pair waits
//     for an answer the lens shows no times (the tooltip would give the answer away). With tren_coche.json (loaded with
//     rutas.json): under the car, the train (ext/trenCoche/model.js trainFor) and who arrives first; and a third tab,
//     «¿Tren o coche?», two urban areas and a guess of which gets there first, kept apart the same way; with
//     ida_vuelta.json (loaded with tren_coche.json), under the train's verdict, whether a day trip there and back works
//     (ext/trenCoche/idaVuelta.js), its exact times in the same fold
//   map layer "rutas-linea": the route through the centres of its hexes, flags at A and B (the game's pair while its
//     tab is open); it repaints once per route
//   URL hash: #lens=coche&desde=28079&hasta=46250 (an INE code, or h<cell> for a hex with no capital); the default
//     departure (Madrid) is left out
// rutas.json loads the first time the lens opens. A new departure replaces the lens's `values` and repaints with
// refreshLens() only; a new destination changes only the layer's sig. A18 and A26 stay intact.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int, fixed } from "../../format.js";
import { formatDuration } from "../../ui/lenses.js";
import { legs as legsText } from "../transit/model.js";
import * as TC from "../trenCoche/model.js";
import * as IV from "../trenCoche/idaVuelta.js";
import * as M from "./model.js";

const FILE = "rutas";
const MODE = "ruta";
const LENS_ID = "coche";
const KEYS = { from: "desde", to: "hasta" };
const HOME = "28079"; // Madrid, the departure when no link names one
const LINE_Z = 85; // with the long lines over everything on the map (render/map.js)
const RAMP = ["#f6f9cf", "#c2e39f", "#74c49f", "#2f979c", "#1f5f86", "#1b2f57"]; // the Hospital lens's

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const anchor = app.lensById.get("rail_madrid") ?? app.lensById.get("hospital");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "life", name: t("rutas.lens"), emoji: "🛣️",
    format: "duration", scale: "linear", domain: [0, M.SCALE_MIN], higher_is: "bad", unit: "", hour_ticks: true,
    source: "osm_carreteras", description: t("rutas.desc"), ramp: RAMP, values: new Array(n).fill(null),
    null_label: t("rutas.loading"), click_hint: t("rutas.clickHint"), click_city: true,
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let net = null, res = null, values = null; // the hop graph, the Dijkstra of the departure and its lens values
  let from = null, to = null, picking = null, tab = "route", shown = null; // shown: the Ruta tab's route
  // The game's pair, its route once answered, the guess, the verdict and the tally of this visit.
  let game = { pair: null, route: null, guess: 120, result: null, tally: { n: 0, clavado: 0, cerca: 0, lejos: 0 } };
  // tren_coche.json (null without it) and the «¿Tren o coche?» game: its pair (TC.gamePair), the answer, the tally.
  let td = null, duel = { pair: null, result: null, tally: { n: 0, right: 0 } };
  let dv = null; // ida_vuelta.json (null without it): the day trip under the train row
  let wanted = {}, token = 0, el = {};
  const blank = new Array(n).fill(null);

  const term = ({ name, province }) => t(province ? "rutas.term" : "rutas.term.alone", { name, province });
  const placeOf = (k) => M.placeName(net, k, term);
  const cellPlace = (cell) => {
    const a = M.anchorOf(net, cell);
    return a ? placeOf(a.k) : "";
  };
  const time = (s) => formatDuration(M.roundMinutes(s));
  const cities = () => [...(app.data.cities || [])].sort((a, b) => a.name.localeCompare(b.name, country().locale));

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    if (!net || !res || asking()) return null;
    const why = M.nullReason(net, res, i);
    if (why) return t(why === "noroad" ? "rutas.noRoad" : "rutas.ferry");
    const k = net.index.get(i);
    if (k == null) return null;
    return t("rutas.tip", { km: int(res.hm[k] / 10), place: placeOf(res.src) });
  };

  function paint() {
    const A = M.anchorOf(net, from);
    res = M.dijkstra(net, A.k);
    values = M.lensValues(net, res, n);
    Object.assign(lens, { heading: t("rutas.heading", { place: placeOf(A.k) }), note: net.doc.rules.model });
    showValues();
  }

  // The game's open question hides the lens's times; anything else shows them.
  const asking = () => (tab === "game" && !!game.pair && !game.result) || (tab === "duel" && !!duel.pair && !duel.result);
  function showValues() {
    if (!values) return;
    const hide = asking();
    if (lens.values === (hide ? blank : values)) return;
    Object.assign(lens, { values: hide ? blank : values, null_label: t(hide ? "rutas.game.hidden" : "rutas.none") });
    if (ours()) app.refreshLens();
  }

  // --- choosing the ends -------------------------------------------------------------------------------------------
  function choose(next, { hash = true } = {}) {
    if (!net) return;
    const before = from;
    if ("from" in next && next.from != null && M.anchorOf(net, next.from)) from = next.from;
    if ("to" in next) to = next.to != null && M.anchorOf(net, next.to) ? next.to : null;
    picking = null;
    if (from !== before) paint();
    shown = to == null ? null : M.route(net, from, to, res);
    app.requestDraw?.();
    render();
    if (hash) app.hash.update();
  }

  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !net) return false;
    const cell = ev.city ? ev.city.cell : ev.cell;
    if (cell == null || cell < 0 || w.raw.owner[cell] < 0) return true; // the sea or abroad: the panel keeps the tap
    if (tab !== "route") selectTab("route");
    choose(picking === "from" ? { from: cell } : { to: cell });
    return true;
  });

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key, retry = false) => {
    dock.innerHTML = `${panelHead(t("rutas.panel"), t("rutas.close"))}<p class="muted">${esc(t(key))}</p>` +
      (retry ? `<button type="button" class="wk-btn" data-retry>${esc(t("rutas.retry"))}</button>` : "");
    const b = dock.querySelector?.("[data-retry]");
    if (b) b.onclick = () => {
      message(dock, "rutas.loading");
      load(++token);
    };
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("rutas.panel"),
    open(dock) {
      message(dock, "rutas.loading");
      lens.null_label = t("rutas.loading");
      load(++token);
    },
    close() {
      token++;
      picking = null;
      el = {};
      wanted = {};
      app.requestDraw?.();
      app.hash.update();
    },
  });

  async function load(my) {
    // tren_coche.json loads in parallel with rutas.json and never holds up the car: once in, the panel is built again
    // with the train row and the third tab.
    if (!td && country().data?.includes(TC.FILE)) {
      TC.load(app).then((got) => {
        if (!got || td) return;
        td = got;
        build();
        render();
      });
    }
    if (!dv && country().data?.includes(IV.FILE)) {
      TC.loadOnce(app, IV.FILE, IV.decode).then((got) => {
        if (!got || dv) return;
        dv = got;
        render();
      });
    }
    const data = net ? net.doc : await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.cells?.length) {
      lens.null_label = t("rutas.loadError");
      if (ours()) app.refreshLens();
      return message(panel.dock, "rutas.loadError", true);
    }
    net ??= M.decode(data, w.grid);
    const linked = (key) => (wanted[key] == null ? undefined : M.parseEnd(net, wanted[key]));
    from = linked("from") ?? from ?? M.parseEnd(net, HOME) ?? net.doc.cells[0];
    if (linked("to") !== undefined) to = linked("to");
    wanted = {};
    build();
    paint();
    choose({});
  }

  // Each key of a link opens the panel unless the link names another lens. Before the file is in, the link's values
  // wait in `wanted` as they came.
  const linkFor = (key) => ({
    get() {
      if (!panel.dock) return null;
      if (!net || from == null) return wanted[key] ?? null;
      const v = M.formatEnd(net, key === "from" ? from : to);
      return key === "from" && v === HOME ? null : v;
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l !== LENS_ID && (l != null || v == null)) return; // another lens, or another extension's link
      if (!net || from == null) {
        if (v == null) delete wanted[key];
        else wanted[key] = v;
        if (v != null && app.mode !== MODE) app.setMode(MODE);
        return;
      }
      const cell = v == null ? (key === "from" ? M.parseEnd(net, HOME) : null) : M.parseEnd(net, v);
      if (v != null && cell == null) return app.hash.update(); // a value the file does not have: the link shows the screen
      if (app.mode !== MODE) app.setMode(MODE);
      choose({ [key]: cell }, { hash: false });
    },
  });
  app.hash.register(KEYS.from, linkFor("from"));
  app.hash.register(KEYS.to, linkFor("to"));

  function selectTab(next) {
    tab = next;
    if (tab === "game" && !game.pair && net) newPair();
    if (tab === "duel" && !duel.pair && net && td) newDuel();
    showValues();
    app.requestDraw?.();
    if (!el.tabs) return;
    el.tabs.querySelectorAll("[data-tab]").forEach((b) => {
      b.classList.toggle("on", b.dataset.tab === tab);
      b.setAttribute("aria-selected", String(b.dataset.tab === tab));
    });
    el.route.hidden = tab !== "route";
    el.game.hidden = tab !== "game";
    if (el.duel) el.duel.hidden = tab !== "duel";
    renderGame();
    renderDuel();
  }

  function cityOptions() {
    return `<option value="">${esc(t("rutas.cityNone"))}</option>` +
      cities().map((c) => `<option value="${c.cell}">${esc(c.name)}</option>`).join("");
  }

  function endRow(which) {
    return `<div class="rt-end" data-end="${which}">
        <div class="rt-end-head"><span class="muted">${esc(t(`rutas.${which}`))}</span>
          <button type="button" class="wk-btn" data-pick="${which}" aria-pressed="false">${esc(t("rutas.pick"))}</button></div>
        <p class="rt-place" data-place="${which}"></p>
        <label class="wk-year"><span class="sr-only">${esc(t("rutas.city"))}</span>
          <select data-city="${which}" aria-label="${esc(t(`rutas.cityFor.${which}`))}">${cityOptions()}</select></label>
      </div>`;
  }

  // One line on how fast the map drives, beside every time it gives.
  const pace = () => t("rutas.pace", {
    f: fixed(net.doc.maxspeed_factor, 1), v: int(120 * net.doc.maxspeed_factor), avg: fixed(net.doc.motorway_kmh, 0),
  });

  function rulesBlock() {
    const r = net.doc.rules;
    const ps = [r.model, r.points, r.hexgraph, r.contrast, r.limits, r.rounding].map((x) => `<p class="muted wk-note">${esc(x)}</p>`);
    return `<details class="rt-rules"><summary>${esc(t("rutas.rules"))}</summary>${ps.join("")}</details>`;
  }

  function speedsTable() {
    const rows = net.doc.speeds.map((s) => `<tr><th scope="row">${esc(s.name)}</th><td>${int(s.kmh)}</td></tr>`).join("");
    return `<details class="rt-speeds"><summary>${esc(t("rutas.speeds"))}</summary>
      <table class="cl-table"><thead><tr><th scope="col">${esc(t("rutas.speeds.type"))}</th><th scope="col">km/h</th></tr></thead>
      <tbody>${rows}</tbody></table>
      <p class="muted wk-note">${esc(t("rutas.speeds.max", { f: fixed(net.doc.maxspeed_factor, 1) }))}</p></details>`;
  }

  function build() {
    const dock = panel.dock;
    if (!dock || !net) return;
    const r = net.doc.rules;
    dock.innerHTML = `
      ${panelHead(t("rutas.panel"), t("rutas.close"))}
      <div class="cl-tabs${td ? " cl-tabs-3" : ""}" role="tablist" aria-label="${esc(t("rutas.panel"))}" data-tabs>
        <button type="button" class="cl-tab" role="tab" data-tab="route">${esc(t("rutas.tab.route"))}</button>
        <button type="button" class="cl-tab" role="tab" data-tab="game">${esc(t("rutas.tab.game"))}</button>
        ${td ? `<button type="button" class="cl-tab" role="tab" data-tab="duel">${esc(t("rutas.tab.duel"))}</button>` : ""}
      </div>
      <section data-route>
        ${endRow("from")}
        <button type="button" class="wk-btn rt-swap" data-swap aria-label="${esc(t("rutas.swap"))}" title="${esc(t("rutas.swap"))}">⇄</button>
        ${endRow("to")}
        <p class="muted" data-hint aria-live="polite"></p>
        <div class="rt-result" data-result aria-live="polite"></div>
        ${panelKey()}
        ${rulesBlock()}
        ${speedsTable()}
        <p class="muted wk-note">${esc(r.credit)}</p>
      </section>
      <section data-game hidden>
        <p class="rt-question" data-question></p>
        <div class="wk-steps">
          <button type="button" class="icon-btn" data-step="-1" aria-label="${esc(t("rutas.game.less"))}" title="${esc(t("rutas.game.less"))}">−</button>
          <input type="range" class="wk-slider rt-slider" min="0" max="${M.GAME_MAX_MIN}" step="${M.GAME_STEP_MIN}" data-guess aria-label="${esc(t("rutas.game.answer"))}">
          <button type="button" class="icon-btn" data-step="1" aria-label="${esc(t("rutas.game.more"))}" title="${esc(t("rutas.game.more"))}">+</button>
        </div>
        <p class="wk-big"><b data-guess-out></b></p>
        <div class="wk-jumps">
          <button type="button" class="wk-btn" data-check>${esc(t("rutas.game.check"))}</button>
          <button type="button" class="wk-btn" data-next>${esc(t("rutas.game.next"))}</button>
        </div>
        <div class="rt-result" data-verdict aria-live="polite"></div>
        <p class="muted" data-tally></p>
        <p class="muted wk-note">${esc(t("rutas.game.note", {
          n: int(gameCities().length), f: fixed(net.doc.maxspeed_factor, 1), x: fixed(1 / net.doc.maxspeed_factor, 2) }))}</p>
      </section>
      ${td ? `<section data-duel hidden>
        <p class="rt-question" data-duel-question></p>
        <div class="wk-jumps">
          <button type="button" class="wk-btn" data-choose="train">🚆 ${esc(t("rutas.duel.train"))}</button>
          <button type="button" class="wk-btn" data-choose="car">🚗 ${esc(t("rutas.duel.car"))}</button>
          <button type="button" class="wk-btn" data-duel-next>${esc(t("rutas.game.next"))}</button>
        </div>
        <div class="rt-result" data-duel-verdict aria-live="polite"></div>
        <p class="muted" data-duel-tally></p>
        <p class="muted wk-note">${esc(td.doc.rules.game)}</p>
        <p class="muted wk-note">${esc(td.doc.rules.credit)}</p>
      </section>` : ""}`;
    const q = (s) => dock.querySelector(s);
    el = { tabs: q("[data-tabs]"), route: q("[data-route]"), game: q("[data-game]"), hint: q("[data-hint]"),
      result: q("[data-result]"), question: q("[data-question]"), guess: q("[data-guess]"), guessOut: q("[data-guess-out]"),
      verdict: q("[data-verdict]"), tally: q("[data-tally]") };
    if (td) {
      Object.assign(el, { duel: q("[data-duel]"), duelQuestion: q("[data-duel-question]"),
        duelVerdict: q("[data-duel-verdict]"), duelTally: q("[data-duel-tally]") });
      el.duel.onclick = (e) => {
        const b = e.target.closest("[data-choose], [data-duel-next]");
        if (!b) return;
        if (b.dataset.choose) answerDuel(b.dataset.choose);
        else newDuel();
      };
    }
    el.tabs.onclick = (e) => {
      const b = e.target.closest("[data-tab]");
      if (b) selectTab(b.dataset.tab);
    };
    el.route.onclick = (e) => {
      const b = e.target.closest("[data-pick], [data-swap]");
      if (!b) return;
      if (b.dataset.swap != null) return to != null && choose({ from: to, to: from });
      picking = picking === b.dataset.pick ? null : b.dataset.pick;
      render();
    };
    el.route.onchange = (e) => {
      const s = e.target.closest("[data-city]");
      if (!s || s.value === "") return;
      choose({ [s.dataset.city]: +s.value });
    };
    el.guess.oninput = () => setGuess(+el.guess.value);
    el.game.onclick = (e) => {
      const b = e.target.closest("[data-step], [data-check], [data-next]");
      if (!b) return;
      if (b.dataset.step) setGuess(game.guess + +b.dataset.step * M.GAME_STEP_MIN);
      else if (b.dataset.check != null) check();
      else newPair();
    };
    selectTab(tab);
  }

  function endText(which) {
    const cell = which === "from" ? from : to;
    if (cell == null) return t("rutas.toHint");
    return cellPlace(cell);
  }

  function render() {
    if (!net || !el.result) return;
    for (const which of ["from", "to"]) {
      panel.dock.querySelector(`[data-place="${which}"]`).textContent = endText(which);
      const btn = panel.dock.querySelector(`[data-pick="${which}"]`);
      btn.setAttribute("aria-pressed", String(picking === which));
      const sel = panel.dock.querySelector(`[data-city="${which}"]`);
      const cell = which === "from" ? from : to;
      sel.value = cities().some((c) => c.cell === cell) ? String(cell) : "";
    }
    el.hint.textContent = picking ? t("rutas.picking", { which: t(`rutas.${picking}`).toLocaleLowerCase(country().locale) }) : "";
    el.result.innerHTML = resultHtml(shown);
    if (ours()) panel.updateKey(lens, lens.heading);
  }

  // A borrowed end's note; a «término de» reads «sale del término de …», «llega al término de …».
  const borrowedNote = (key, k) => t(net.term.has(k) ? `${key}.term` : key, { place: placeOf(k) });

  function resultHtml(r) {
    if (!r) return "";
    const lines = [];
    if (r.borrowedA) lines.push(borrowedNote("rutas.borrowedFrom", r.a));
    if (r.borrowedB) lines.push(borrowedNote("rutas.borrowedTo", r.b));
    const notes = lines.map((x) => `<p class="muted">${esc(x)}</p>`).join("");
    if (r.same) return `<p>${esc(r.sameCell ? t("rutas.same") : t("rutas.samePoint", { place: placeOf(r.a) }))}</p>${notes}`;
    if (r.unreachable) return `<p>${esc(t("rutas.unreachable"))}</p>${notes}`;
    const by = r.refs.length ? `<p>${esc(t("rutas.by", { refs: new Intl.ListFormat(country().locale, { type: "conjunction" }).format(r.refs) }))}</p>` : "";
    const via = r.via.length ? `<p class="muted">${esc(t("rutas.via", { places: r.via.map(placeOf).join(" · ") }))}</p>` : "";
    return `<p class="wk-big"><b>${esc(time(r.s))}</b></p><p>${esc(t("rutas.km", { km: int(r.m / 1000) }))}</p>${by}${via}${notes}` +
      `<p class="muted wk-note">${esc(pace())}</p>${trainHtml(r)}`;
  }

  // The train beside the car (tren_coche.json): its time and station, who arrives first, the credit, and in a fold the
  // exact figures with the formula that adds them up (the journey, the straight line to or from the station at
  // access_kmh) and the rules. With ida_vuelta.json, the day trip under its own label after the verdict, and its exact
  // times in the fold after the row's.
  function trainHtml(r) {
    if (!td) return "";
    const tr = TC.trainFor(td, from, to);
    if (tr.none) return `<p class="muted">${esc(TC.reasonText(td, tr))}</p>`;
    const j = tr.journey, way = tr.kind === "from" ? "from" : "to", rules = td.doc.rules;
    const ends = { to: [tr.station, j.madrid], from: [j.madrid, tr.station], pair: [tr.station, j.alight] }[tr.kind];
    // The fold's lines, as HTML (legsText escapes its names): the train row's times, the day trip's (ida_vuelta.json),
    // then the rules.
    const iv = IV.dayTrip(td, dv, from, to);
    const exact = [
      esc(t("rutas.train.legs", { dep: j.dep, from: ends[0], arr: j.arr, to: ends[1] })),
      `${esc(t(j.changes ? "rutas.train.changes" : "rutas.train.direct", { n: j.changes }))} ${legsText(TC.shownLegs(td, j.legs))}.`,
      esc(t("rutas.train.journey", { min: int(j.min) })),
      esc(t(`rutas.train.access.${way}`, { min: int(tr.min - j.min), kmh: td.doc.params.access_kmh })),
      esc(t("rutas.train.total", { min: int(tr.min) })),
      esc(t("rutas.train.car", { min: int(Math.round(r.s / 60)) })),
      ...[...(iv ? IV.exactLines(iv) : []), rules.train, rules.compare, rules.car, ...(iv ? IV.ruleLines(dv) : [])].map(esc),
    ];
    const stay = iv && IV.stayText(dv, iv);
    const trip = iv ? `<div class="rt-daytrip"><p class="rt-daytrip-head">${esc(t("idaVuelta.lead"))}</p>
      <p><b>${esc(IV.verdictText(iv))}</b></p>${stay ? `<p>${esc(stay)}</p>` : ""}</div>` : "";
    return `<div class="rt-train"><p>🚆 ${esc(t(`rutas.train.row.${way}`,
        { time: formatDuration(M.roundMinutes(tr.min * 60)), station: tr.station }))}</p>
      <p><b>${esc(TC.verdictText(td, TC.verdict(td, tr.min, r.s)))}</b></p>${trip}
      <details class="rt-rules"><summary>${esc(t("rutas.train.exact"))}</summary>
        ${exact.map((x) => `<p class="muted wk-note">${x}</p>`).join("")}</details>
      <p class="muted wk-note">${esc(rules.credit)}</p></div>`;
  }

  // --- the game ----------------------------------------------------------------------------------------------------
  function setGuess(v) {
    game.guess = Math.max(0, Math.min(M.GAME_MAX_MIN, v));
    if (el.guess) {
      el.guess.value = String(game.guess);
      el.guessOut.textContent = formatDuration(game.guess);
    }
  }

  // The urban areas that can play: those whose hex leaves from their own municipality (M.gamePair).
  const gameCities = () => (app.data.cities || []).filter((c) => M.anchorOf(net, c.cell) && M.formatEnd(net, c.cell) === c.id);

  function newPair() {
    game.pair = M.gamePair(net, app.data.cities || []);
    game.route = null;
    game.result = null;
    showValues();
    app.requestDraw?.();
    renderGame();
  }

  function check() {
    if (!game.pair || game.result) return;
    const [a, b] = game.pair;
    const r = M.route(net, a.cell, b.cell);
    if (!r || r.same || r.unreachable) return;
    const answer = M.roundMinutes(r.s);
    game.route = r;
    game.result = { answer, ...M.rate(game.guess, answer) };
    game.tally.n++;
    game.tally[game.result.band]++;
    showValues();
    app.requestDraw?.();
    renderGame();
  }

  function renderGame() {
    if (!el.question) return;
    const p = game.pair;
    el.question.textContent = p ? t("rutas.game.question", { a: p[0].name, b: p[1].name }) : t("rutas.game.none");
    setGuess(game.guess);
    const g = game.result;
    el.verdict.innerHTML = g ? `<p class="wk-big"><b>${esc(t(`rutas.game.band.${g.band}`))}</b></p>
      <p>${esc(t("rutas.game.answerIs", { time: formatDuration(g.answer), km: int(game.route.m / 1000) }))}</p>
      <p class="muted wk-note">${esc(pace())}</p>
      <p class="muted">${esc(t(g.err === 0 ? "rutas.game.exact" : g.err > 0 ? "rutas.game.over" : "rutas.game.under",
        { err: formatDuration(Math.abs(g.err)), pct: fixed(100 * g.pct, 0) }))}</p>` : "";
    const tl = game.tally;
    el.tally.textContent = tl.n ? t(tl.n === 1 ? "rutas.game.tally1" : "rutas.game.tally", { n: int(tl.n), clavado: int(tl.clavado), cerca: int(tl.cerca), lejos: int(tl.lejos) }) : "";
  }

  // --- the game «¿Tren o coche?» ----------------------------------------------------------------------------------
  function newDuel() {
    duel.pair = TC.gamePair(td, net, app.data.cities || [], Math.random, duel.pair?.k);
    duel.result = null;
    showValues();
    app.requestDraw?.();
    renderDuel();
  }

  function answerDuel(choice) {
    if (!duel.pair || duel.result) return;
    duel.result = TC.rate(choice, duel.pair.winner);
    duel.tally.n++;
    if (duel.result.right) duel.tally.right++;
    showValues();
    app.requestDraw?.();
    renderDuel();
  }

  function renderDuel() {
    if (!el.duelQuestion) return;
    const p = duel.pair, g = duel.result;
    el.duelQuestion.textContent = p ? TC.questionText(p.a.name, p.b.name) : t("rutas.game.none");
    el.duelVerdict.innerHTML = g ? `<p class="wk-big"><b>${esc(TC.revealText(g))}</b></p>
      <p>🚆 ${esc(t("rutas.train.row.to", { time: formatDuration(M.roundMinutes(p.train.min * 60)), station: p.train.station }))}</p>
      <p>🚗 ${esc(t("rutas.duel.carTime", { time: time(p.carS) }))}</p>` : "";
    el.duelTally.textContent = duel.tally.n ? TC.tallyText(duel.tally) : "";
  }

  // --- the line ----------------------------------------------------------------------------------------------------
  const cx = (c) => w.grid.cx(c), cy = (c) => w.grid.cy(c);
  // What the layer draws: the game's pair (its route once answered) while its tab is open, else the Ruta tab's route.
  const onMap = () => (tab === "game" && game.pair
    ? { a: game.pair[0].cell, b: game.pair[1].cell, r: game.route }
    : tab === "duel" && duel.pair
      ? { a: duel.pair.a.cell, b: duel.pair.b.cell, r: duel.result ? duel.pair.route : null }
      : { a: from, b: to, r: shown });
  app.registerStaticLayer({
    id: "rutas-linea", z: LINE_Z,
    visible: () => ours() && !!net && onMap().a != null,
    sig: () => {
      const m = onMap();
      return `${tab}|${m.a}|${m.b}|${!!m.r}`; // the tab too: the game and the duel may draw the same pair
    },
    draw(ctx, vp) {
      const px = 1 / vp.s, { a, b, r } = onMap();
      ctx.lineJoin = ctx.lineCap = "round";
      const chain = r?.chain && !r.unreachable ? r.chain : null;
      if (chain && chain.length > 1) {
        const path = new Path2D();
        chain.forEach((c, i) => (i ? path.lineTo(cx(c), cy(c)) : path.moveTo(cx(c), cy(c))));
        ctx.strokeStyle = "rgba(255,250,238,.9)";
        ctx.lineWidth = 6 * px;
        ctx.stroke(path);
        ctx.strokeStyle = "#c8372d";
        ctx.lineWidth = 3 * px;
        ctx.stroke(path);
      }
      flag(ctx, a, "#1d1a18", px);
      if (b != null) flag(ctx, b, "#c8372d", px);
    },
  });

  function flag(ctx, cell, color, px) {
    const x = cx(cell), y = cy(cell);
    ctx.lineWidth = 1.5 * px;
    ctx.strokeStyle = "#1d1a18";
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x, y - 16 * px);
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(x, y - 16 * px);
    ctx.lineTo(x + 10 * px, y - 12.5 * px);
    ctx.lineTo(x, y - 9 * px);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#fffaf0";
    ctx.beginPath();
    ctx.arc(x, y, 3 * px, 0, 2 * Math.PI);
    ctx.fill();
    ctx.stroke();
  }
}
