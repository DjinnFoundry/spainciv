// "En coche desde …" and the panel "De A a B en coche", on a map whose data has rutas.json (Spain; DECISIONS A86, A87,
// E255-E258).
//
//   lens "coche" in Daily life, after "rail_madrid" (or "hospital"): the driving time from the departure hex to every
//     land hex, over OpenStreetMap's roads at OSRM's car speeds, without traffic; Madrid when no link names another
//   mode "ruta" (app/lensPanel.js): two tabs. «Ruta»: departure and destination (a tap on the map sets the
//     destination, or the departure after «Elegir en el mapa»; a list of the 86 urban areas for each; ⇄ swaps them),
//     the time, the km, the two roads with most km, the places on the way, the rules and the speeds. «¿Cuánto se
//     tarda?»: two urban areas drawn at random, a guess on a slider, the answer and a verdict; a tally for this visit
//   map layer "rutas-linea": the route through the centres of its hexes, flags at A and B; it repaints once per route
//   URL hash: #lens=coche&desde=28079&hasta=46250 (an INE code, or h<cell> for a hex with no capital); the default
//     departure (Madrid) is left out
// rutas.json loads the first time the lens opens. A new departure replaces the lens's `values` and repaints with
// refreshLens() only; a new destination changes only the layer's sig. A18 and A26 stay intact.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int, fixed } from "../../format.js";
import { formatDuration } from "../../ui/lenses.js";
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
    id: LENS_ID, group: anchor?.group ?? "life", name: t("rutas.lens"), emoji: "🚗",
    format: "duration", scale: "linear", domain: [0, M.SCALE_MIN], higher_is: "bad", unit: "", hour_ticks: true,
    source: "osm_carreteras", description: t("rutas.desc"), ramp: RAMP, values: new Array(n).fill(null),
    null_label: t("rutas.loading"), click_hint: t("rutas.clickHint"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let net = null, res = null; // the hop graph and the Dijkstra of the departure
  let from = null, to = null, picking = null, tab = "route", shown = null; // shown: the route on screen
  let game = { pair: null, guess: 120, result: null, tally: { n: 0, clavado: 0, cerca: 0, lejos: 0 } };
  let wanted = {}, token = 0, el = {};

  const term = (name) => t("rutas.term", { name });
  const placeOf = (k) => M.placeName(net, k, term);
  const cellPlace = (cell) => {
    const a = M.anchorOf(net, cell);
    return a ? placeOf(a.k) : "";
  };
  const time = (s) => formatDuration(M.roundMinutes(s));
  const cities = () => [...(app.data.cities || [])].sort((a, b) => a.name.localeCompare(b.name, country().locale));

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    if (!net || !res) return null;
    const why = M.nullReason(net, res, i);
    if (why) return t(why === "noroad" ? "rutas.noRoad" : "rutas.ferry");
    const k = net.index.get(i);
    if (k == null) return null;
    return t("rutas.tip", { km: int(res.hm[k] / 10), place: placeOf(res.src) });
  };

  function paint() {
    const A = M.anchorOf(net, from);
    res = M.dijkstra(net, A.k);
    Object.assign(lens, {
      values: M.lensValues(net, res, n), heading: t("rutas.heading", { place: placeOf(A.k) }),
      null_label: t("rutas.none"), note: net.doc.rules.model,
    });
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
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("rutas.panel"), t("rutas.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("rutas.panel"),
    open(dock) {
      message(dock, "rutas.loading");
      load(++token);
    },
    close() {
      token++;
      picking = null;
      el = {};
      wanted = {};
      app.requestDraw?.();
    },
  });

  async function load(my) {
    const data = net ? net.doc : await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.cells?.length) return message(panel.dock, "rutas.loadError");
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
      if (l != null && l !== LENS_ID) return;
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
    if (!el.tabs) return;
    el.tabs.querySelectorAll("[data-tab]").forEach((b) => {
      b.classList.toggle("on", b.dataset.tab === tab);
      b.setAttribute("aria-selected", String(b.dataset.tab === tab));
    });
    el.route.hidden = tab !== "route";
    el.game.hidden = tab !== "game";
    if (tab === "game" && !game.pair) newPair();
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
      <div class="cl-tabs" role="tablist" aria-label="${esc(t("rutas.panel"))}" data-tabs>
        <button type="button" class="cl-tab" role="tab" data-tab="route">${esc(t("rutas.tab.route"))}</button>
        <button type="button" class="cl-tab" role="tab" data-tab="game">${esc(t("rutas.tab.game"))}</button>
      </div>
      <section data-route>
        ${endRow("from")}
        <button type="button" class="wk-btn rt-swap" data-swap aria-label="${esc(t("rutas.swap"))}" title="${esc(t("rutas.swap"))}">⇄</button>
        ${endRow("to")}
        <p class="muted" data-hint aria-live="polite"></p>
        <div class="rt-result" data-result aria-live="polite"></div>
        ${panelKey()}
        <h3 class="wk-h3">${esc(t("rutas.rules"))}</h3>
        <p class="muted wk-note">${esc([r.model, r.points, r.hexgraph, r.contrast, r.limits, r.rounding].join(" "))}</p>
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
        <p class="muted wk-note">${esc(t("rutas.game.note"))}</p>
      </section>`;
    const q = (s) => dock.querySelector(s);
    el = { tabs: q("[data-tabs]"), route: q("[data-route]"), game: q("[data-game]"), hint: q("[data-hint]"),
      result: q("[data-result]"), question: q("[data-question]"), guess: q("[data-guess]"), guessOut: q("[data-guess-out]"),
      verdict: q("[data-verdict]"), tally: q("[data-tally]") };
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

  function resultHtml(r) {
    if (!r) return "";
    const lines = [];
    if (r.borrowedA) lines.push(t("rutas.borrowedFrom", { place: placeOf(r.a) }));
    if (r.borrowedB) lines.push(t("rutas.borrowedTo", { place: placeOf(r.b) }));
    const notes = lines.map((x) => `<p class="muted">${esc(x)}</p>`).join("");
    if (r.same) return `<p>${esc(t("rutas.same"))}</p>${notes}`;
    if (r.unreachable) return `<p>${esc(t("rutas.unreachable"))}</p>${notes}`;
    const by = r.refs.length ? `<p>${esc(t("rutas.by", { refs: new Intl.ListFormat(country().locale, { type: "conjunction" }).format(r.refs) }))}</p>` : "";
    const via = r.via.length ? `<p class="muted">${esc(t("rutas.via", { places: r.via.map(placeOf).join(" · ") }))}</p>` : "";
    return `<p class="wk-big"><b>${esc(time(r.s))}</b></p><p>${esc(t("rutas.km", { km: int(r.m / 1000) }))}</p>${by}${via}${notes}`;
  }

  // --- the game ----------------------------------------------------------------------------------------------------
  function setGuess(v) {
    game.guess = Math.max(0, Math.min(M.GAME_MAX_MIN, v));
    if (el.guess) {
      el.guess.value = String(game.guess);
      el.guessOut.textContent = formatDuration(game.guess);
    }
  }

  function newPair() {
    game.pair = M.gamePair(net, app.data.cities || []);
    game.result = null;
    renderGame();
  }

  function check() {
    if (!game.pair || game.result) return;
    const [a, b] = game.pair;
    choose({ from: a.cell, to: b.cell });
    if (!shown || shown.same || shown.unreachable) return;
    const answer = M.roundMinutes(shown.s);
    game.result = { answer, ...M.rate(game.guess, answer) };
    game.tally.n++;
    game.tally[game.result.band]++;
    renderGame();
  }

  function renderGame() {
    if (!el.question) return;
    const p = game.pair;
    el.question.textContent = p ? t("rutas.game.question", { a: p[0].name, b: p[1].name }) : t("rutas.game.none");
    setGuess(game.guess);
    const g = game.result;
    el.verdict.innerHTML = g ? `<p class="wk-big"><b>${esc(t(`rutas.game.band.${g.band}`))}</b></p>
      <p>${esc(t("rutas.game.answerIs", { time: formatDuration(g.answer) }))}</p>
      <p class="muted">${esc(t(g.err === 0 ? "rutas.game.exact" : g.err > 0 ? "rutas.game.over" : "rutas.game.under",
        { err: formatDuration(Math.abs(g.err)), pct: fixed(100 * g.pct, 0) }))}</p>` : "";
    const tl = game.tally;
    el.tally.textContent = tl.n ? t(tl.n === 1 ? "rutas.game.tally1" : "rutas.game.tally", { n: int(tl.n), clavado: int(tl.clavado), cerca: int(tl.cerca), lejos: int(tl.lejos) }) : "";
  }

  // --- the line ----------------------------------------------------------------------------------------------------
  const cx = (c) => w.grid.cx(c), cy = (c) => w.grid.cy(c);
  app.registerStaticLayer({
    id: "rutas-linea", z: LINE_Z,
    visible: () => ours() && !!net && from != null,
    sig: () => `${from}|${to}`,
    draw(ctx, vp) {
      const px = 1 / vp.s;
      ctx.lineJoin = ctx.lineCap = "round";
      const chain = shown?.chain && !shown.unreachable ? shown.chain : null;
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
      flag(ctx, from, "#1d1a18", px);
      if (to != null) flag(ctx, to, "#c8372d", px);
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
