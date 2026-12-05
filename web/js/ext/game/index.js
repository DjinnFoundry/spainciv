// The daily game "Adivina el hexágono" / "Guess the hex", for a country whose page settings say `game: true`
// (pipeline/countries Page.game, written by pipeline/site.py).
//
//   app mode "game"; URL hash #juego (the link a finished game shares opens the game)
//   top-bar button "Juego" / "Game"
// The rules, clues and points live in puzzle.js; this module docks the game beside the map, takes map clicks as
// guesses, marks them on the map and flies to the answer at the end. Today's progress, the stats and the province
// album (album.js, drawn by albumPanel.js in the dock's last tab) are kept in localStorage when the browser allows
// it; without it the game still plays, it just forgets. The "Encargo" tab (#juego=encargo) is the advisors' daily
// request (requests.js, drawn by requestsPanel.js, loaded the first time the tab opens). The «Tres ciudades» tab
// (#juego=partida, a game code in #partida=…) is partida.js, drawn by partidaPanel.js, loaded the same way, on a map
// whose page lists its data file; its scenario «Tres ciudades en 1900» (a code in #partida1900=…) is a second
// controller of the same module on partida_1900.json, loaded when the player first asks for it. The "Diario" tab is this browser's log of the game (diary.js, drawn by
// diaryPanel.js, loaded the first time the tab opens): the hex, the request and the expeditions write to it through
// app.game.log. The "Camino" tab (#juego=camino, where the site has camino.json) walks the Camino Francés a stage per
// win (camino.js, drawn by caminoPanel.js, loaded the first time it is needed; DECISIONS A146). The «Una vida» tab
// (#juego=vida, a life's code in #vida=…, where the site has vida.json) tells a life drawn from INE's rates (vida.js,
// drawn by vidaPanel.js, loaded the first time it opens; DECISIONS A355). An earlier day's hex plays again in the
// "today" tab as a «reto» (#juego=d<N>, the day a shared game's link carries; goals.js): it counts for no stats, streak,
// level, album, Camino or diary, and its tries are kept apart, in `reto` (DECISIONS A451).
import { country } from "../../app/country.js";
import { retrying } from "../../app/data.js";
import { safeStorage } from "../../app/storage.js";
import { copyText, downloadCanvas } from "../../app/share.js";
import { t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import { mapProjection } from "../../geo.js";
import { hexPath } from "../../render/map.js";
import { showCellTooltip } from "../../ui/tooltip.js";
import * as P from "./puzzle.js";
import * as A from "./album.js";
import * as M from "./modes.js";
import * as L from "./levels.js";
import * as D from "./diary.js";
import * as V from "./visits.js";
import * as C from "./camino.js";
import * as DL from "./dailies.js";
import * as G from "./goals.js";
import { flatCover, flatLayer } from "./flatMap.js";
import { albumCard, renderAlbum } from "./albumPanel.js";
import { resultCard } from "./resultCard.js";
import { canStore, keepStorage, loadSaved, save, storeKey } from "../../gameStore.js";
import { dropMark } from "../../app/flyToCells.js";
import { fresh } from "../../app/stale.js";

const MODE = "game";
const HASH_KEY = "juego";
const REQUEST_HASH = "encargo"; // #juego=encargo opens the request tab
const PARTIDA = "partida"; // #juego=partida opens «Tres ciudades»; #partida=<code> carries a shared game
const SCENARIO = "partida1900"; // #partida1900=<code>: a shared game of «Tres ciudades en 1900» (its own key: clima has
// #escenario, and a key is one extension's)
const CAMINO_HASH = "camino"; // #juego=camino opens the Camino tab
const VIDA = "vida"; // #juego=vida opens «Una vida»; #vida=<code> carries a shared life
const MARK_Z = 110; // the numbered hexes go over the city banners (drawn between z 100 and the overlays above it)
const ANSWER_SCALE = 2.4; // css px per km when the answer flies into view (a hex about 14 px across)
const FLAT_COVER_Z = -1; // the flat land under «Por descubrir»'s fog on the minimap (z 0), as the fog overlay is on the map
const FONT = '-apple-system, "Segoe UI", system-ui, sans-serif';
const ICON = `<svg class="icon" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="7.5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="2.3" fill="currentColor"/><path d="M12 1.5v5M12 17.5v5M1.5 12h5M17.5 12h5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`;

const diaryKey = () => storeKey(D.KEY);

export function install(app) {
  if (!country().game) return;
  const { w } = app;
  const proj = mapProjection(app.data.world.country?.projection);
  if (!proj) return;
  const names = [...w.raw.counties, ...w.raw.states, ...app.data.cities].map((x) => x.name);
  const isLand = (i) => Number.isInteger(i) && i >= 0 && i < w.grid.size && w.raw.owner[i] >= 0;
  const placeOf = (i) => {
    const unit = w.raw.counties[w.raw.county[i]]?.name, region = w.raw.states[w.raw.owner[i]]?.name;
    return unit && region ? `${unit} (${region})` : region || unit || "";
  };

  // The album needs each province's community (states.json, Spain's), in world.json's order: a province is states[i]
  // for the hexes whose owner is i.
  const states = app.data.states;
  const albumOn = !!states?.length && states.length === w.raw.states.length
    && states.every((s, i) => s.fips && s.fips === w.raw.states[i].fips && s.community?.code);
  const fipsSet = new Set(albumOn ? states.map((s) => s.fips) : []);
  const fipsOf = (cell) => states[w.raw.owner[cell]]?.fips;

  let saved = loadSaved();
  let game = null; // {day, cell, mode (modes.js), level (levels.js), guesses: [cell], clues: n, list: buildClues()}
  let reto = null; // an earlier day's game, shaped as `game` with reto: true, while the "today" tab plays it
  let retoWanted = null; // the day of a reto asked for before the game's data had loaded
  let gameData = null; // a promise of P.gameData(), made the first time the game opens
  let data = null; // what it resolved to
  let tab = "today"; // the dock's tab (TABS); every opening starts on "today", or on "request" from its link
  let opening = "today";
  let modesOpen = false; // the mode chooser unfolded; kept across re-renders, every opening starts folded
  let levelOpen = false; // the level's fold, the same way
  let dock = null, mark = null, offOverlay = null, offRequest = null, token = 0, clock = 0;
  let request = null; // the request tab's controller (requestsPanel.js) for its day
  let requestLoad = null; // a promise of {m: requestsPanel.js, g: its data}, made the first time the tab opens
  let partida = null; // the «Tres ciudades» tab's controller shown (partidaPanel.js): today's game's or the scenario's
  let partidaToday = null, partidaScenario = null; // the two controllers, each made the first time it is shown
  let partidaLoad = null; // a promise of {m: partidaPanel.js, d: its data}, made the first time the tab opens
  let scenarioLoad = null; // a promise of the scenario's data, made the first time it is asked for
  const linkCodes = {}; // the last code read from each key: a link is opened once, not again on every hash change
  let pending = null; // {code, scenario} of a link, until its controller has loaded and opened it (openCode)
  let wantScenario = false; // the scenario is shown in the tab
  let diaryLoad = null; // a promise of diaryPanel.js, made the first time the tab opens
  const partidaOn = !!country().data?.includes(PARTIDA);
  const scenarioOn = partidaOn && !!country().data?.includes("partida_1900");
  const caminoOn = !!country().data?.includes("camino");
  let camino = null; // the Camino tab's controller (caminoPanel.js)
  let caminoDoc = null; // camino.json once loaded
  // The Camino tab's module and camino.json, {m: caminoPanel.js, doc}, loaded the first time the tab opens or a win
  // stamps the credencial. A load that failed is asked again the next time.
  const loadCamino = retrying(() => Promise.all([fresh(import("./caminoPanel.js")), app.loadData("camino")]).then(([m, doc]) => {
    if (!doc) throw new Error("camino.json unavailable");
    caminoDoc = doc;
    return { m, doc };
  }));
  const vidaOn = !!country().data?.includes(VIDA);
  let vida = null; // the «Una vida» tab's controller (vidaPanel.js)
  let vidaLoad = null; // a promise of {m: vidaPanel.js, doc: vida.json}, made the first time the tab opens
  let vidaCode = null; // the last life's code a link brought
  let vidaPending = false; // vidaCode waits for the tab to show (and its module to load) to open
  const TABS = ["today", "request", ...(partidaOn ? [PARTIDA] : []), ...(albumOn ? ["album"] : []),
    ...(caminoOn ? ["camino"] : []), ...(vidaOn ? [VIDA] : []), "diary"];
  const ownTab = () => tab === "request" || tab === PARTIDA || tab === VIDA; // a tab that draws its own marks and takes the clicks
  const cur = () => reto ?? game; // the game the "today" tab plays
  // The day of the reto the "today" tab plays, or will once the game's data has loaded (the link keeps it meanwhile).
  const retoShown = () => (tab === "today" ? reto?.day ?? retoWanted : null);
  const standingOf = (x) => P.standing({ grid: w.grid, proj, cell: x.cell, guesses: x.guesses, clues: x.clues, max: L.guessesOf(x.level) });
  const now = () => standingOf(cur());
  const daily = () => standingOf(game); // today's game, whatever the tab plays
  // For the expeditions (ext/expedicion): whether some of `cells` lies within P.HIT_KM of today's hex while today's game
  // is on and not over, so a card would give the answer away. A game is on from its first guess, clue or mode (what is
  // stored) or while its panel holds it.
  app.game = {
    spoils(cells) {
      const day = P.dayNumber(), today = game?.day === day ? game : loadSaved().today;
      if (today?.day !== day || !isLand(today.cell)) return false;
      const guesses = (today.guesses || []).filter(isLand);
      const max = L.guessesOf(L.validLevel(today.level) ?? 1);
      if (P.standing({ grid: w.grid, proj, cell: today.cell, guesses, clues: today.clues | 0, max }).over) return false;
      return [...cells].some((c) => isLand(c) && P.cellKm(w.grid, proj, c, today.cell) <= P.HIT_KM);
    },
    // The diary's one hook (diary.js, DECISIONS A140): an entry, written over what is stored now, a hex or request
    // with the codes of the place its cell lies in, a «Tres ciudades» game with those of each founding (A343); the
    // open tab repaints its panel. A win asks the browser to keep the site's storage (gameStore.keepStorage).
    log(entry) {
      const ids = (cell) => D.placeIds(w.raw, cell, fipsSet);
      const e = entry.k === "xp" ? entry : entry.cells ? { ...entry, fips: entry.cells.map((c) => ids(c).fips),
        munis: entry.cells.map((c) => ids(c).muni) } : { ...entry, ...ids(entry.cell) };
      const ok = D.record(safeStorage(), diaryKey(), e, fipsSet);
      if (ok && e.won) keepStorage(); // a stored win: the player now has something to lose
      markDone(); // a daily just over (the request's and «Tres ciudades»'s panels draw only themselves)
      if (ok && dock && game && tab === "diary") paintDiary();
      return ok;
    },
    // The advisors remember (memoria.js, DECISIONS A344, A345): what advisor `key` recalls from the diary for its voice
    // file `doc`, in words, or null; and the day its panel is opened (visits.js). memoria.js loads the first time a panel
    // has something to remember: with an empty diary and no earlier visit there is nothing, and it does not load.
    memory(key, doc) {
      const today = P.dayNumber(), entries = D.read(safeStorage(), diaryKey(), fipsSet), visits = loadSaved(V.KEY);
      if (!entries.length && V.lastSeen(visits, key, today) == null) return Promise.resolve(null);
      return memoria().then((M) => M.recall(app, key, doc, { c: { w, isLand, placeOf }, today, entries, visits }));
    },
    visited(key) {
      save(V.visit(loadSaved(V.KEY), key, P.dayNumber()), V.KEY);
      return Promise.resolve();
    },
  };
  let memoriaLoad = null;
  const memoria = () => (memoriaLoad ||= fresh(import("./memoria.js")).catch((err) => { memoriaLoad = null; throw err; }));

  // --- top-bar button and URL ---------------------------------------------------------------------------------
  const btn = app.ui.addTopButton({
    id: "btn-game", label: t("game.title"), title: t("game.button.title"),
    onClick: () => app.setMode(app.mode === MODE ? null : MODE),
  });
  if (btn) btn.innerHTML = `${ICON}<span class="lbl">${esc(t("game.title"))}</span><i class="top-dot" hidden></i>`;
  btn?.classList.add("dot-btn");
  app.on("mode", ({ name }) => btn?.setAttribute("aria-pressed", String(name === MODE)));
  btn?.setAttribute("aria-pressed", "false");
  // A dot while today's hex is unplayed by someone who has played it before (dailies.js reminder; none without storage,
  // as A62's), and the streak at stake in the button's title.
  function updateDot() {
    if (!btn) return;
    const due = canStore() ? DL.reminder(loadSaved().stats, P.dayNumber()) : null;
    btn.querySelector(".top-dot").hidden = !due;
    const title = !due ? t("game.button.title") : due.streak >= 2 ? t("game.button.streak", { n: due.streak }) : t("game.button.due");
    btn.title = title;
    btn.setAttribute("aria-label", title);
  }
  updateDot();
  app.hash.register(HASH_KEY, {
    get: () => (app.mode !== MODE ? null : tab === "request" ? REQUEST_HASH : tab === PARTIDA ? PARTIDA
      : tab === "camino" ? CAMINO_HASH : tab === VIDA ? VIDA : retoShown() ? G.dayValue(retoShown()) : "1"),
    // Back and Forward set every key again: only a change to or from a tab with its own value (the request, «Tres
    // ciudades», the Camino) moves the tab, so the album and the diary (#juego=1, like "today") stay where they are.
    set: (v) => {
      const want = v === REQUEST_HASH ? "request" : v === PARTIDA && partidaOn ? PARTIDA
        : v === CAMINO_HASH && caminoOn ? "camino" : v === VIDA && vidaOn ? VIDA : "today";
      const own = (x) => x === "request" || x === PARTIDA || x === "camino" || x === VIDA;
      const day = G.retoDay(v, game?.day ?? P.dayNumber()); // an earlier day: a reto in the "today" tab
      if (v != null && app.mode !== MODE) {
        opening = want;
        retoWanted = day;
        app.setMode(MODE);
      } else if (day) showReto(day);
      else if (v != null && want !== tab && (own(want) || own(tab))) showTab(want);
      else if (v != null && reto && tab === "today") leaveReto(); // Back to the plain #juego
      else if (v == null && app.mode === MODE) app.setMode(null);
    },
  });
  // A shared «Tres ciudades» game (#partida=<code>) or one of its scenario (#partida1900=<code>): read once from the
  // link, never written back (progress is kept in the browser). An open tab opens it now; otherwise the tab does when it
  // opens (#juego=partida). render() does nothing while the game is closed or still loading.
  const linkKey = (key, scenario) => app.hash.register(key, {
    get: () => null,
    set: (v) => {
      if (!v || v === linkCodes[key]) return;
      linkCodes[key] = v;
      pending = { code: v, scenario };
      if (tab === PARTIDA) render();
    },
  });
  if (partidaOn) linkKey(PARTIDA, false);
  if (scenarioOn) linkKey(SCENARIO, true);

  // A shared life: read once from the link, never written back. It opens when «Una vida» shows: a code that comes while
  // another tab is open waits, so it neither flies the map nor marks a province under that tab.
  if (vidaOn) app.hash.register(VIDA, {
    get: () => null,
    set: (v) => {
      if (!v || v === vidaCode) return;
      vidaCode = v;
      vidaPending = true;
      if (vida && tab === VIDA && app.mode === MODE && dock) openVida();
    },
  });
  function openVida() {
    vidaPending = false;
    vida.open(vidaCode);
  }

  // --- the map: guesses are hexes coloured like their share squares -------------------------------------------
  // Numbered hexes in their colour (colorOf(k)): the guesses of today's hex, or the tries of the request.
  function markHexes(ctx, cam, cells, colorOf) {
    const s = cam.scale;
    const px = Math.min(w.grid.R * 1.1, 13 / s);
    ctx.font = `bold ${px}px ${FONT}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    cells.forEach((g, k) => {
      hexPath(ctx, w.grid, g, 0.92);
      ctx.fillStyle = colorOf(k);
      ctx.globalAlpha = 0.85;
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.lineWidth = 1.5 / s;
      ctx.strokeStyle = "rgba(20,14,4,.9)";
      ctx.stroke();
      ctx.fillStyle = "#14100a";
      ctx.fillText(String(k + 1), w.grid.cx(g), w.grid.cy(g) + px * 0.05);
    });
  }
  const overlay = {
    id: "game-guesses", z: MARK_Z,
    draw(ctx, cam) {
      if (!game || ownTab()) return;
      const { kms } = now();
      markHexes(ctx, cam, cur().guesses, (k) => P.SQUARE_COLOR[P.square(kms[k])]);
    },
  };
  // The request's tries, green when they met everything, and the hex a first tap picked on a touch screen, outlined.
  const requestOverlay = {
    id: "game-request", z: MARK_Z,
    draw(ctx, cam) {
      if (tab !== "request" || !request) return;
      markHexes(ctx, cam, request.tries(), (k) => P.SQUARE_COLOR[request.allPass(k) ? "🟩" : "🟥"]);
      const p = request.pending();
      if (p < 0) return;
      hexPath(ctx, w.grid, p, 0.92);
      ctx.lineWidth = 3 / cam.scale;
      ctx.strokeStyle = "#f4e7c4";
      ctx.stroke();
    },
  };

  // «Sin relieve»: the flat land while today's game is on and no lens is (the reveal shows the real map), in that mode
  // or on a level that flattens the map (levels.js, E651). The request tab, whose conditions can ask for elevation,
  // always shows the real map.
  const flatGame = () => cur()?.mode === "flat" || L.flattens(cur()?.level);
  const flatOn = () => app.mode === MODE && !ownTab() && flatGame() && !now().over && !app.state.lens;
  app.registerStaticLayer(flatLayer(flatOn));
  const cover = flatCover(w, flatOn);
  // Only a flat game lays the cover; called again when flatOn() may have changed, so the minimap recomposes.
  const minimapFlat = () => app.minimap?.setCover(flatGame() ? cover : null, "game", FLAT_COVER_Z);

  // --- the mode -------------------------------------------------------------------------------------------------
  app.registerMode(MODE, {
    enter() {
      tab = opening;
      opening = "today";
      modesOpen = levelOpen = false;
      app.clearSelection();
      dock = app.ui.dock("left", { width: 360, label: t("game.title") });
      dock.classList.add("game-dock");
      dock.innerHTML = `<p class="gm-loading muted">${esc(t("game.loading"))}</p>`;
      dock.addEventListener?.("click", goto);
      // The end screens' time to midnight (dailies.js nextLine), every 30 s while the game is open. unref: a page has
      // no such call; node's does, and a test's process does not wait for the timer.
      clock = setInterval(() => DL.tickClocks(dock), 30e3);
      clock.unref?.();
      offOverlay = app.registerOverlay(overlay);
      offRequest = app.registerOverlay(requestOverlay);
      start(++token);
    },
    exit() {
      token++;
      offOverlay?.();
      offRequest?.();
      offOverlay = offRequest = null;
      request?.leave();
      partida?.leave();
      camino?.leave();
      vida?.leave();
      diaryLoad?.then((m) => m.leaveDiary(app));
      dock?.removeEventListener?.("click", goto);
      clearInterval(clock);
      mark = dropMark(app, mark);
      game = reto = retoWanted = null;
      app.minimap?.setCover(null, "game");
      dock?.classList.remove("game-dock");
      app.ui.undock("left");
      dock = null;
    },
  });

  // The files the clues read besides the map, and the values of the lenses they read (P.LENS_IDS, some in files of
  // their own); a country without a file plays without its things. A lens whose values fail to load would give this
  // player other clues than everyone else's: the game says it is unavailable, and tries again the next time it opens.
  async function loadGameData() {
    const files = ["personajes", "wonders", "resources", "infrastructure", "batallas", "silos"];
    const has = (n) => country().data?.includes(n);
    const lensIds = P.LENS_IDS.filter((id) => app.lensById.has(id));
    const [values, people, wonders, resources, infrastructure, battles, silos] = await Promise.all([app.lensValues(lensIds),
      ...files.map((n) => (has(n) ? app.loadData(n).catch(() => null) : null))]);
    if (values.some((v) => !v)) return null;
    return P.gameData({ w, proj, lenses: app.lensById, names, cities: app.data.cities, people: people?.people,
      wonders: wonders?.wonders, resources, infrastructure, battles, silos });
  }

  async function start(my) {
    data = await (gameData ||= loadGameData());
    if (!data) gameData = null; // a lens file failed: the next opening tries again
    if (my !== token) return; // the game was closed meanwhile
    if (!data?.pool.length) {
      dock.innerHTML = `<p class="gm-loading muted">${esc(t("game.unavailable"))}</p>`;
      return;
    }
    const day = P.dayNumber();
    const cell = P.dailyCell(data.pool, day);
    const today = P.savedGame(saved, day, cell);
    // Today's level, fixed when today's game is created (a game saved before the levels is on level 1); without storage,
    // level 1 (no streak is kept).
    const level = canStore() ? (L.validLevel(today?.level) ?? (today ? 1 : L.levelFor(saved.stats, day))) : 1;
    // Today's mode once chosen, else the last one chosen; without storage, Normal (no wins are kept to unlock one).
    game = puzzleOf(day, cell, today, canStore() ? M.validMode(today?.mode ?? saved.mode, saved.stats) : "normal", level);
    if (retoWanted) reto = retoOf(retoWanted);
    retoWanted = null;
    if (daily().won) recordWin(); // a game won before the album existed, or in another tab
    if (daily().over) logHex(); // a game finished before the diary existed, or in another tab
    render();
    if (now().over && tab === "today") reveal();
    minimapFlat();
    app.requestDraw();
  }

  // A game of puzzle `day` on hex `cell`, with the tries and clues `kept` saved for it (savedGame's, or null).
  function puzzleOf(day, cell, kept, mode, level) {
    return { day, cell, level, mode, guesses: (kept?.guesses || []).filter(isLand).slice(0, L.guessesOf(level)),
      clues: Math.max(1, Math.min(P.CLUES.length, kept?.clues | 0)), list: P.buildClues(data, cell) };
  }
  // An earlier day's game as a reto: Normal, level 1, with its tries if it is the reto last played here.
  function retoOf(day) {
    const cell = P.dailyCell(data.pool, day);
    return { ...puzzleOf(day, cell, P.savedGame({ today: loadSaved().reto }, day, cell), "normal", 1), reto: true };
  }
  // Play puzzle `day` (an earlier one) as a reto in the "today" tab; the game's data loads first when it has to.
  function showReto(day) {
    if (!game) return void (retoWanted = day);
    if (reto?.day !== day) {
      mark = dropMark(app, mark);
      reto = retoOf(day);
    }
    showTab("today");
  }
  // Back to today's game.
  function leaveReto() {
    reto = null;
    mark = dropMark(app, mark);
    showTab("today");
  }

  app.on("mapclick", (ev) => {
    // A finished game, or the album tab, lets the map open its panels; the request tab takes the clicks until it is over.
    if (app.mode !== MODE) return false;
    if (tab === "request") return request ? request.click(ev.cell, ev) : true;
    // A city's banner stands for the city's hex, as its tooltip says (partidaPanel.js clickHint).
    if (tab === PARTIDA) return partida ? partida.click(ev.city?.cell ?? ev.cell, ev) : true;
    if (tab === VIDA) return vida ? vida.click(ev.cell) : true;
    if ((game && now().over) || tab === "album" || tab === "camino" || tab === "diary") return false;
    if (game) guess(ev.cell);
    return true;
  });

  // Writes over what is stored now, so what another tab saved meanwhile (its stats, its album) is kept.
  function store(change) {
    saved = { ...saved, ...loadSaved() };
    saved = { ...saved, ...change(saved) };
    save(saved);
    markDone();
  }

  function persist() {
    const x = cur();
    store(() => ({ [reto ? "reto" : "today"]: { day: x.day, cell: x.cell, mode: x.mode, level: x.level, guesses: x.guesses, clues: x.clues } }));
  }

  // Today's game as another tab saved it, joined into this one (P.joinToday) before a guess, a clue or a mode, and
  // when that tab writes: two tabs play one game with one set of tries, and neither drops the other's guesses. A guess
  // or a clue of this tab's that the stored game lacks (both tabs wrote at once, the later over the earlier) is saved
  // again. True when it changed this tab's game, which is then drawn again (a game the other tab finished, finished
  // here too).
  function syncToday() {
    const stored = game && P.savedGame(loadSaved(), game.day, game.cell);
    if (!stored) return false;
    const before = JSON.stringify([game.guesses, game.clues, game.mode]);
    const mode = M.validMode(stored.mode, saved.stats) === stored.mode ? stored.mode : null;
    const theirs = (stored.guesses || []).filter(isLand);
    Object.assign(game, P.joinToday(game, { ...stored, mode, guesses: theirs }, L.guessesOf(game.level)));
    if (!reto && (game.guesses.some((c) => !theirs.includes(c)) || game.clues > (stored.clues | 0))) persist();
    if (JSON.stringify([game.guesses, game.clues, game.mode]) === before) return false;
    if (daily().over) {
      if (daily().won) recordWin();
      logHex();
      if (tab === "today" && !reto) reveal();
      minimapFlat();
    }
    render();
    app.requestDraw();
    return true;
  }
  globalThis.addEventListener?.("storage", (e) => {
    if (e.key === storeKey() && app.mode === MODE) syncToday();
  });

  const album = () => A.normalize(saved.album, fipsSet);

  // Today's win in the album: the province of the day's hex (the winning guess may be in a neighbouring one).
  function recordWin() {
    const fips = albumOn && fipsOf(game.cell);
    if (fips) store((x) => ({ album: A.addWin(A.normalize(x.album, fipsSet), fips, game.day) }));
    // A stamp only while a pilgrimage is on (camino.js), read from what is stored now; caminoLine() then says so.
    if (caminoOn) store((x) => (C.walking(C.normalize(x.camino)) ? { camino: C.stamp(C.normalize(x.camino), game.day) } : {}));
  }

  // The finished game in the diary (once a day: diary.js keys it by day).
  function logHex() {
    const s = daily();
    app.game.log({ k: "hex", day: game.day, cell: game.cell, won: s.won, tries: s.kms.length, best: Math.round(s.best), points: P.score(s), clues: s.clues, mode: game.mode, level: game.level });
  }

  function guess(cell) {
    if (!reto && syncToday() && now().over) return;
    if (!isLand(cell)) return app.ui.toast(t("game.notLand"));
    const g = cur();
    if (g.guesses.includes(cell)) return app.ui.toast(t("game.again"));
    g.guesses.push(cell);
    app.emit?.("reveal", { cell }); // «España por descubrir» keeps it, the fog shown or not (A453)
    const s = now();
    // The guess that ends the game opens no clue: a lost level-2 game keeps the five it played with (E650).
    if (!s.over) g.clues = M.cluesAfterGuess(g.mode, g.clues, g.guesses.length, s.won);
    persist();
    if (s.over) {
      // A reto counts for nothing: only the day's own game moves the stats, the album, the Camino and the diary.
      if (!reto) {
        store((x) => ({ stats: P.recordResult(x.stats, game.day, s.won) }));
        if (s.won) recordWin();
        logHex();
      }
      reveal();
      minimapFlat();
    }
    render();
    app.requestDraw();
  }

  function moreClue() {
    if (!reto) syncToday();
    const g = cur();
    if (!g || now().over || !M.canBuyClue(g.mode, g.clues)) return;
    g.clues++;
    persist();
    render();
    dock?.querySelector(`[data-clue="${g.clues - 1}"]`)?.scrollIntoView({ block: "nearest" });
  }

  // Before the first guess or bought clue: a mode the wins have unlocked, kept for today and as the next default.
  function chooseMode(id) {
    syncToday();
    if (!game || reto || !M.canChoose(game, now().over)) return;
    game.mode = M.validMode(id, saved.stats);
    store(() => ({ mode: game.mode }));
    persist();
    render();
    dock?.querySelector(`.gm-modes input[value="${game.mode}"]`)?.focus();
    minimapFlat();
    app.requestDraw();
  }

  // The answer flies into view with its outline and its map tooltip.
  function reveal() {
    const { cell } = cur(), x = w.grid.cx(cell), y = w.grid.cy(cell);
    mark = { cells: new Set([cell]) };
    app.setHighlight(mark);
    app.flyTo(x, y, Math.max(app.cam.scale, ANSWER_SCALE), 900);
    const my = token, until = performance.now() + 4000;
    const tip = () => {
      if (my !== token) return;
      if (app.cam.moving) return performance.now() < until && setTimeout(tip, 150); // once the flight lands
      const [sx, sy] = app.cam.toScreen(x, y);
      showCellTooltip(sx, sy, w, cell, app.state.lens, app.state.showResources);
    };
    setTimeout(tip, 950);
  }

  // --- the dock ---------------------------------------------------------------------------------------------------
  // A shared link goes to the game's share page where the site has one (page settings `game_page`, pipeline/site.py),
  // whose preview names the game; it opens the map on the link's hash.
  function shareUrl(value = null, extra = {}) {
    const c = country();
    const lang = c.data_lang && c.lang !== c.data_lang ? `&lang=${c.lang}` : "";
    const more = Object.entries(extra).map(([k, v]) => `&${k}=${encodeURIComponent(v)}`).join("");
    return `https://${c.site_url}/${c.game_page ?? ""}#${HASH_KEY}${value ? `=${value}` : ""}${more}${lang}`;
  }

  const view = () => A.albumView({ album: album(), states, raw: w.raw, pool: data.pool, firstFits: data.firstFits, stats: saved.stats });

  // Which of the day's dailies are over (dailies.js), from what is stored; null without storage, which keeps none.
  const doneNow = () => (canStore() ? DL.doneToday({ game: loadSaved(), partida: loadSaved(PARTIDA) }, game?.day ?? P.dayNumber()) : null);
  // What is over today, marked: a daily's tab (style.css .gm-tab.done) and the top-bar button's dot. The request's and
  // «Tres ciudades»'s panels redraw only themselves, so the ✓ widens a row wireHead measured: its edges again.
  function markDone() {
    const done = doneNow() ?? {};
    dock?.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("done", !!done[b.dataset.tab]));
    tabEdges();
    updateDot();
  }
  // A faded edge marks the side of a sideways-scrolling tab row with more tabs (style.css .gm-more-start/-end).
  function tabEdges() {
    const tabs = dock?.querySelector(".gm-tabs");
    if (!tabs || !Number.isFinite(tabs.scrollWidth)) return;
    tabs.classList?.toggle("gm-more-start", tabs.scrollLeft > 1);
    tabs.classList?.toggle("gm-more-end", tabs.scrollLeft + tabs.clientWidth < tabs.scrollWidth - 1);
  }
  // The end of a daily: the dailies still left today, each a button to its tab; «Copiar mi día» once the diary has two
  // of today's; then the line `next` (its «mañana»).
  const playDay = () => game?.day ?? P.dayNumber();
  const myDay = () => DL.dayText(D.read(safeStorage(), diaryKey(), fipsSet), playDay(), shareUrl(G.dayValue(playDay())));
  const footer = (own, next) => {
    const done = doneNow();
    const copy = myDay() ? `<div class="gm-buttons"><button type="button" class="btn" data-myday>${esc(t("game.myday"))}</button></div>` : "";
    return DL.leftHtml(done ? DL.leftToday(done, TABS, own) : []) + copy + DL.nextLine(own, next, playDay());
  };
  // The footer's buttons, on whichever panel drew it, and the reto's: «Volver al hexágono de hoy» (data-reto="") and a
  // day the Diario offers to play again (data-reto="<day>").
  async function goto(e) {
    const id = e.target?.closest?.("[data-goto]")?.dataset.goto;
    if (id === "today" && reto) return leaveReto();
    if (id && TABS.includes(id)) return showTab(id);
    const back = e.target?.closest?.("[data-reto]")?.dataset.reto;
    if (back != null) {
      const day = G.retoDay(G.dayValue(back), playDay());
      return day ? showReto(day) : leaveReto();
    }
    const text = e.target?.closest?.("[data-myday]") && myDay();
    if (text) app.ui.toast(t((await copyText(text)) ? "game.myday.copied" : "game.copyFailed"));
  }

  // The header, with the tabs when there is an album: one panel, labelled by the selected tab (roving tabindex).
  function head() {
    const done = doneNow() ?? {};
    const tabBtn = (id, label) => `<button type="button" role="tab" class="gm-tab${done[id] ? " done" : ""}" id="gm-tab-${id}" data-tab="${id}"
      aria-controls="gm-panel" aria-selected="${tab === id}" tabindex="${tab === id ? 0 : -1}">${esc(label)}</button>`;
    const label = { today: t("game.tab.today"), request: t("game.tab.request"), [PARTIDA]: t("game.tab.partida"),
      album: t("game.tab.album"), camino: t("game.tab.camino"), [VIDA]: t("game.tab.vida"), diary: t("game.tab.diary") };
    return `
      <header class="gm-head"><h2>${esc(t("game.title"))} <span class="gm-day">${esc(t("game.day", { n: (tab === "today" ? cur() : game).day }))}</span></h2>
        <button type="button" class="icon-btn gm-close" data-close aria-label="${esc(t("game.close"))}">✕</button></header>
      ${TABS.length > 1 ? `<div class="gm-tabs" role="tablist" aria-label="${esc(t("game.tabs"))}">${TABS.map((id) => tabBtn(id, label[id])).join("")}</div>` : ""}`;
  }
  const panel = (html) => (TABS.length > 1 ? `<div class="gm-panel" id="gm-panel" role="tabpanel" aria-labelledby="gm-tab-${tab}">${html}</div>` : html);

  app.on("hover", ({ cell, city }) => {
    if (app.mode === MODE && tab === PARTIDA) partida?.hover(city?.cell ?? cell);
  });

  function showTab(id) {
    if (tab === "request" && id !== "request") request?.leave();
    if (tab === PARTIDA && id !== PARTIDA) partida?.leave();
    if (tab === "camino" && id !== "camino") camino?.leave();
    if (tab === VIDA && id !== VIDA) vida?.leave();
    if (tab === "diary" && id !== "diary") diaryLoad?.then((m) => m.leaveDiary(app));
    tab = id;
    // A finished game shows its answer again; opened on another tab (a request link), it never flew to it.
    if (id === "today" && game && now().over) mark ? app.setHighlight(mark) : reveal();
    render();
    minimapFlat();
    app.requestDraw();
    app.hash.update?.();
    dock?.querySelector(`[data-tab="${id}"]`)?.focus();
  }

  function render() {
    if (!dock || !game) return;
    if (tab === "album" && albumOn) return renderAlbumTab();
    if (tab === "request") return renderRequestTab();
    if (tab === PARTIDA) return renderPartidaTab();
    if (tab === "camino") return renderCaminoTab();
    if (tab === VIDA) return renderVidaTab();
    if (tab === "diary") return renderDiaryTab();
    const x = cur(), s = now(), max = L.guessesOf(x.level);
    const shown = s.over ? P.CLUES.length : x.clues;
    // «Una pista» lists clue 1 alone while the game is on: the others never open in it. A level hides its facts until
    // the end.
    const all = L.visibleClues(x.list, x.level, s.over);
    const list = s.over || x.mode !== "one" ? all : all.slice(0, 1);
    const clues = list.map((c, k) => {
      const n = `<span class="gm-n">${esc(t("game.clue", { n: k + 1 }))}</span>`;
      return k < shown ? `
      <li class="gm-clue" data-clue="${k}"><h3>${n} ${esc(c.title)}</h3>
        <dl>${c.facts.map((f) => `<div><dt>${esc(f.label)}</dt><dd>${esc(f.value)}</dd></div>`).join("")}</dl></li>`
      : `<li class="gm-clue locked" aria-hidden="true"><h3>${n}</h3></li>`;
    }).join("");
    // Level 2 hides which way the hex lies (E720) and gives a band of km, not the km (E764), until the game ends.
    const arrows = s.over || L.showsArrow(x.level);
    const kmText = (km) => {
      const band = s.over ? null : L.bandOf(x.level, km);
      if (!band) return t("game.km", { n: int(km) });
      return band.hi == null ? t("game.km.over", { lo: int(band.lo) }) : t("game.km.band", { lo: int(band.lo), hi: int(band.hi) });
    };
    const guesses = x.guesses.map((g, k) => {
      const km = s.kms[k], prev = s.kms[k - 1];
      const trend = k && km > P.HIT_KM ? ` · ${esc(t(km < prev ? "game.warmer" : "game.colder"))}` : "";
      return `<li><span class="gm-sq" aria-hidden="true">${P.square(km)}</span>${esc(t("game.guess", {
        place: placeOf(g), km: kmText(km), arrow: arrows ? P.arrow(w.grid, g, x.cell) : "" }).trim())}${trend}</li>`;
    }).join("");
    // How to play comes first; the level and the modes (what the next wins open, E245) follow it.
    dock.innerHTML = head() + panel(`
      ${x.guesses.length ? "" : `<p class="gm-rules muted">${esc(t(x.mode === "one" ? "game.rules.one" : "game.rules", { max }))}</p>`}
      ${x.reto ? retoLine() : levelLine(s) + modes(s)}
      ${s.over ? end(s) : ""}
      ${guesses ? `<h3 class="gm-sub">${esc(t("game.guesses"))} <span class="muted">${x.guesses.length}/${max}</span></h3><ol class="gm-guesses">${guesses}</ol>` : ""}
      ${s.over ? "" : `<div class="gm-actions">
        ${x.mode === "one" ? "" : `<button type="button" class="btn gm-more"${M.canBuyClue(x.mode, x.clues) ? "" : " disabled"}>${esc(t("game.moreClue", { cost: P.CLUE_COST }))}</button>`}
        <p class="gm-prompt">${esc(t("game.prompt"))}</p></div>`}
      <ol class="gm-clues">${clues}</ol>`);
    wireHead();
    const more = dock.querySelector(".gm-more");
    if (more) more.onclick = moreClue;
    const pick = dock.querySelector(".gm-modes");
    if (pick) pick.onchange = (e) => chooseMode(e.target.value);
    const fold = dock.querySelector(".gm-modes-box");
    if (fold) fold.ontoggle = () => (modesOpen = fold.open);
    const levelFold = dock.querySelector(".gm-level-box");
    if (levelFold) levelFold.ontoggle = () => (levelOpen = levelFold.open);
    const copy = dock.querySelector(".gm-copy");
    if (copy) copy.onclick = async () => app.ui.toast(t((await copyText(text(s))) ? "game.copied" : "game.copyFailed"));
    const image = dock.querySelector(".gm-image");
    if (image) image.onclick = () => downloadCard(image, () => resultCard({ day: x.day, kms: s.kms, won: s.won, clues: s.clues, mode: x.mode, level: x.level, reto: !!x.reto }),
      t("game.imageName", { product: country().product, n: x.day }));
    const native = dock.querySelector(".gm-native");
    if (native) native.onclick = () => navigator.share({ text: text(s) }).catch(() => {});
    const open = dock.querySelector(".gm-album");
    if (open) open.onclick = () => showTab("album");
    const credencial = dock.querySelector(".gm-camino-open");
    if (credencial) credencial.onclick = () => showTab("camino");
  }

  // The level (levels.js), only where storage keeps the streak, as a fold styled like the mode chooser's, holding the
  // rules of every level. Before the first guess its summary says what level 2 asks or, on level 1, the wins still
  // needed while a streak is on (with no streak, or none that can still move the level, nothing: clue 1 stays in view on
  // a phone, E245). After the first guess, level 2 only, its summary is a badge beside the mode's.
  function levelLine(s) {
    if (!canStore()) return "";
    const name = esc(t("game.level.name", { n: game.level }));
    const line = (html) => `<p class="muted">${html}</p>`;
    const rules = [
      ...L.LEVELS.map((l) => line(`<b>${esc(t("game.level.name", { n: l.id }))}</b> · ${esc(t(`game.level.${l.id}.about`, { tries: l.guesses }))}`)),
      line(esc(t("game.level.down"))), line(esc(t("game.level.rule", { streak: L.LEVELS[1].streak }))),
      line(esc(t("game.level.bands", L.KM_BANDS_RULE))),
    ].join("");
    const fold = (summary, cls) => `<details class="gm-level-box${cls}"${levelOpen ? " open" : ""}><summary${summary}</summary>${rules}</details>`;
    if (!M.canChoose(game, s.over)) return game.level > 1 ? fold(` class="gm-mode-badge gm-level">${name}`, " gm-level-on") : "";
    const n = L.winsToNext(saved.stats, game.day);
    if (game.level === 1 && (!n || !P.currentStreak(saved.stats, game.day))) return "";
    const about = game.level > 1 ? t(`game.level.${game.level}.about`) : t("game.level.up", { n });
    return fold(`><b>${name}</b> · ${esc(about)}`, "");
  }

  // Before the first guess: once a mode besides Normal is unlocked, the mode chooser folded under a line naming today's
  // mode (locked modes say how many wins they need); before that, one line naming the next mode. Either way clue 1
  // stays in view on a phone. After the first guess, the mode as a badge.
  function modes(s) {
    const name = (id) => t(`game.mode.${id}`);
    if (!M.canChoose(game, s.over)) {
      return game.mode === "normal" ? "" : `<p class="gm-mode-badge">${esc(t("game.mode.badge", { mode: name(game.mode) }))}</p>`;
    }
    const note = (text) => `<p class="gm-mode-note muted">${esc(text)}</p>`;
    if (!canStore()) return note(t("game.mode.noStorage"));
    const st = saved.stats, open = M.unlocked(st);
    if (open.length === 1) {
      const next = M.MODES.find((m) => !open.includes(m.id));
      return note(t("game.mode.next", { mode: name(next.id), wins: next.wins, n: M.winsLeft(next, st) }));
    }
    const option = ({ id, wins }) => {
      const on = open.includes(id);
      const about = id === "normal" ? "" : on ? t(`game.mode.${id}.about`, { cost: P.CLUE_COST }) : t("game.mode.locked", { wins, n: M.winsLeft({ wins }, st) });
      return `<label class="gm-mode${on ? "" : " locked"}"><input type="radio" name="gm-mode" value="${id}"${id === game.mode ? " checked" : ""}${on ? "" : " disabled"}>
        <span><b>${esc(name(id))}</b>${about ? ` <span class="muted">${esc(about)}</span>` : ""}</span></label>`;
    };
    return `<details class="gm-modes-box"${modesOpen ? " open" : ""}><summary>${esc(t("game.modes.summary", { mode: name(game.mode) }))}</summary>
      <fieldset class="gm-modes" aria-label="${esc(t("game.modes.legend"))}">
      ${M.MODES.map(option).join("")}
      ${[t("game.mode.rule"), t("game.mode.fixed")].map((n) => `<p class="muted">${esc(n)}</p>`).join("")}</fieldset></details>`;
  }

  function wireHead() {
    dock.querySelector("[data-close]").onclick = () => app.setMode(null);
    dock.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
    const tabs = dock.querySelector(".gm-tabs");
    // A row wider than the dock scrolls sideways (style.css): the selected tab is brought into it.
    const sel = tabs?.querySelector?.('[aria-selected="true"]');
    const over = sel?.getBoundingClientRect ? sel.getBoundingClientRect().right - tabs.getBoundingClientRect().right : 0;
    if (over > 0) tabs.scrollLeft += over;
    if (tabs && Number.isFinite(tabs.scrollWidth)) {
      tabEdges();
      tabs.onscroll = tabEdges;
    }
    if (tabs) tabs.onkeydown = (e) => {
      const k = TABS.indexOf(tab), to = { ArrowRight: k + 1, ArrowLeft: k - 1, Home: 0, End: TABS.length - 1 }[e.key];
      if (to == null) return;
      e.preventDefault();
      showTab(TABS[(to + TABS.length) % TABS.length]);
    };
  }

  function renderAlbumTab() {
    const v = view(), albumText = () => A.shareText(v, shareUrl());
    dock.innerHTML = head() + panel("");
    wireHead();
    renderAlbum(dock.querySelector("#gm-panel"), v, {
      w, g: data, storageOk: canStore(), from: game.day + (daily().over ? 1 : 0), canShare: typeof navigator.share === "function",
      onCopy: async () => app.ui.toast(t((await copyText(albumText())) ? "game.album.copied" : "game.copyFailed")),
      onShare: () => navigator.share({ text: albumText() }).catch(() => {}),
      onImage: (e) => downloadCard(e.currentTarget, () => albumCard(v, w), t("game.album.imageName", { product: country().product })),
    });
  }

  // The request tab: its module and data load the first time it opens (about 200 ms, once a page). The controller is
  // for the hex game's day (worked out on every opening): a page left open past midnight gets the new day's request
  // with the new day's hex.
  function renderRequestTab() {
    if (request && request.day !== game.day) {
      request.leave();
      request = null;
    }
    dock.innerHTML = head() + panel(request ? "" : `<p class="gm-loading muted">${esc(t("game.req.loading"))}</p>`);
    wireHead();
    if (request) {
      request.render(dock.querySelector("#gm-panel"));
      request.enter();
      return;
    }
    requestLoad ||= fresh(import("./requestsPanel.js")).then(async (m) => ({ m, g: await m.loadRequests(app, w) }));
    requestLoad
      .then(({ m, g }) => {
        if (!game) return; // the game was closed meanwhile: the next opening builds it
        request ||= m.requestTab(app, g, { isLand, placeOf, saved: () => (saved = { ...saved, ...loadSaved() }), store, shareUrl,
          states: albumOn ? states : null, footer }, game.day);
        if (tab === "request" && dock) render();
        app.requestDraw();
      })
      .catch((err) => {
        console.warn(err);
        requestLoad = null;
        if (tab === "request" && dock) dock.querySelector("#gm-panel").innerHTML = `<p class="gm-loading muted">${esc(t("game.req.unavailable"))}</p>`;
      });
  }

  // The «Tres ciudades» tab: its module and data (partida.json, about 400 kB) load the first time it opens. A game code
  // from a link opens once they have, on the controller of its data (openCode).
  function renderPartidaTab() {
    const shown = !pending && (wantScenario ? partidaScenario : partidaToday);
    dock.innerHTML = head() + panel(shown ? "" : `<p class="gm-loading muted">${esc(t("game.loading"))}</p>`);
    wireHead();
    if (shown) {
      partida = shown;
      return partida.enter(dock.querySelector("#gm-panel"));
    }
    partidaLoad ||= fresh(import("./partidaPanel.js")).then(async (m) => ({ m, d: await m.loadPartida(app, w) }));
    partidaLoad
      .then(async ({ m, d }) => {
        if (!game || !d) throw new Error("partida data unavailable");
        partidaToday ||= m.partidaTab(app, d, { shareUrl, log: app.game.log, scenario: scenarioOn ? switchScenario : null, footer }, game.day);
        if (pending) await openCode(m);
        if (wantScenario && !(await scenarioController(m))) throw new Error("partida_1900 data unavailable");
        partida = wantScenario ? partidaScenario : partidaToday;
        if (tab === PARTIDA && dock) render();
      })
      .catch((err) => {
        console.warn(err);
        partidaLoad = null;
        if (tab === PARTIDA && dock) dock.querySelector("#gm-panel").innerHTML = `<p class="gm-loading muted">${esc(t("game.unavailable"))}</p>`;
      });
  }

  // The scenario's controller, made the first time it is asked for (its data loads then), or null when it cannot load.
  async function scenarioController(m) {
    if (partidaScenario) return partidaScenario;
    scenarioLoad ||= m.loadScenario(app, w).then((s) => s || Promise.reject(new Error("partida_1900 unavailable")));
    const s = await scenarioLoad.catch(() => (scenarioLoad = null));
    if (s && game) partidaScenario ||= m.partidaTab(app, s, { shareUrl, scenario: switchScenario }, game.day);
    return partidaScenario;
  }

  // The link's code on the controller of its data: the scenario's for a #partida1900 link or a code made on the
  // scenario's data (pasted under #partida), else today's, which plays a code of other data again on
  // today's and says so.
  async function openCode(m) {
    const p = pending;
    let ctl = partidaToday;
    if (scenarioOn && (p.scenario || m.codeDataId(p.code) !== partidaToday.id)) {
      const s = await scenarioController(m);
      if (s && (p.scenario || m.codeDataId(p.code) === s.id)) ctl = s;
    }
    if (pending !== p) return; // another link came in meanwhile: its own call opens it
    pending = null;
    wantScenario = ctl !== partidaToday;
    if (partida && partida !== ctl) partida.leave();
    partida = ctl;
    ctl.open(p.code);
  }

  // «Jugar en 1900» (on) or «Volver a la partida de hoy» (off): the tab shows the other controller, loading the
  // scenario's data the first time.
  function switchScenario(on) {
    partida?.leave();
    partida = null;
    wantScenario = on;
    if (tab === PARTIDA && dock) renderPartidaTab();
  }

  // The diary tab: its module loads the first time it opens; what it shows is read from storage on every paint. A
  // line logged while it is open repaints the panel alone (paintDiary), which keeps its open folds and scroll.
  function renderDiaryTab() {
    saved = { ...saved, ...loadSaved() };
    const v = albumOn ? view() : null;
    dock.innerHTML = head() + panel(`<p class="gm-loading muted">${esc(t("game.diary.loading"))}</p>`);
    wireHead();
    paintDiary(v);
  }
  function paintDiary(v) {
    if (v === undefined) {
      saved = { ...saved, ...loadSaved() };
      v = albumOn ? view() : null;
    }
    diaryLoad ||= fresh(import("./diaryPanel.js"));
    diaryLoad
      .then((m) => {
        if (tab !== "diary" || !dock || !game) return;
        m.renderDiary(dock.querySelector("#gm-panel"), app, {
          w, view: v, storageOk: canStore(), entries: D.read(safeStorage(), diaryKey(), fipsSet),
          stats: saved.stats, requestStats: saved.requestStats, today: game.day, placeOf, isLand, onImage: downloadCard,
          camino: caminoOn ? C.normalize(saved.camino) : null, explored: app.explore?.explored?.() ?? null, // «Tu España»
          onCard: () => (opening = "diary"), // an expedition's card closes the game; the next opening comes back here
        });
      })
      .catch((err) => {
        console.warn(err);
        diaryLoad = null; // the next opening of the tab tries again
        if (tab === "diary" && dock) dock.querySelector("#gm-panel").innerHTML = `<p class="gm-loading muted">${esc(t("game.diary.unavailable"))}</p>`;
      });
  }

  function renderCaminoTab() {
    dock.innerHTML = head() + panel(camino ? "" : `<p class="gm-loading muted">${esc(t("game.camino.loading"))}</p>`);
    wireHead();
    if (camino) {
      camino.render(dock.querySelector("#gm-panel"));
      return;
    }
    loadCamino()
      .then(({ m, doc }) => {
        if (!game) return;
        camino ||= m.caminoTab(app, doc, {
          w, shown: () => app.mode === MODE && tab === "camino", day: () => game?.day ?? P.dayNumber(),
          state: () => C.normalize((saved = { ...saved, ...loadSaved() }).camino),
          puzzle: () => ({ won: daily().won, over: daily().over }),
          begin: (giveUp) => store((x) => ({ camino: C.begin(C.normalize(x.camino), game.day, { won: daily().won, over: daily().over }, giveUp) })),
          storageOk: canStore, shareUrl, downloadCard,
        });
        if (tab === "camino" && dock) render();
        app.requestDraw();
      })
      .catch((err) => {
        console.warn(err);
        if (tab === "camino" && dock) dock.querySelector("#gm-panel").innerHTML = `<p class="gm-loading muted">${esc(t("game.camino.unavailable"))}</p>`;
      });
  }

  // The «Una vida» tab: its module and vida.json load the first time it opens; a life's code from a link opens then.
  function renderVidaTab() {
    dock.innerHTML = head() + panel(vida ? "" : `<p class="gm-loading muted">${esc(t("game.vida.loading"))}</p>`);
    wireHead();
    if (vida) {
      vida.render(dock.querySelector("#gm-panel"));
      if (vidaPending) openVida();
      return;
    }
    vidaLoad ||= Promise.all([fresh(import("./vidaPanel.js")), app.loadData(VIDA)]).then(([m, doc]) => ({ m, doc }));
    vidaLoad
      .then(({ m, doc }) => {
        if (!game || !doc) throw new Error("vida data unavailable");
        vida ||= m.vidaTab(app, doc, { w, shareUrl });
        if (tab === VIDA && dock) render();
      })
      .catch((err) => {
        console.warn(err);
        vidaLoad = null;
        if (tab === VIDA && dock) dock.querySelector("#gm-panel").innerHTML = `<p class="gm-loading muted">${esc(t("game.vida.unavailable"))}</p>`;
      });
  }

  // After a win that stamped the credencial: the new stamp, once camino.json is loaded (a reload of a day already won
  // loads it here).
  function caminoLine() {
    const state = caminoOn ? C.normalize(saved.camino) : null;
    if (!state?.stamps.includes(game.day)) return "";
    if (!caminoDoc) {
      loadCamino().then(() => tab === "today" && render()).catch(() => {});
      return "";
    }
    const news = C.stampNews(caminoDoc, state, game.day);
    return news ? `<p class="gm-album-line">${esc(news)} <button type="button" class="btn gm-camino-open">${esc(t("game.camino.open"))}</button></p>` : "";
  }

  // Draws a card and saves it as a PNG, with `button` disabled meanwhile (drawing and encoding can take a second or
  // two, and a second click would save a second file); says so when the browser cannot.
  async function downloadCard(button, draw, fileName) {
    if (button.disabled) return;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    await new Promise((r) => setTimeout(r, 30)); // let the disabled button paint before the card is drawn
    let ok = false;
    try {
      ok = await downloadCanvas(draw(), fileName);
    } catch (err) {
      console.warn(err);
    }
    button.disabled = false;
    button.removeAttribute("aria-busy");
    if (!ok) app.ui.toast(t("share.failed"));
  }

  // After a win: the day's province, new in the album or already there.
  function albumLine() {
    const news = albumOn && A.albumNews(view(), fipsOf(game.cell), game.day);
    if (!news) return "";
    const line = news.fresh ? t("game.album.new", news) : t("game.album.again", news);
    return `<p class="gm-album-line">${esc(line)} <button type="button" class="btn gm-album">${esc(t("game.album.open"))}</button></p>`;
  }

  // The link carries the game's day: opened on a later day, it plays that day's hex as a reto.
  const text = (s, x = cur()) => P.shareText({ day: x.day, kms: s.kms, won: s.won, clues: s.clues, mode: x.mode, level: x.level,
    max: L.guessesOf(x.level), reto: !!x.reto, url: shareUrl(G.dayValue(x.day)) });

  // Above a reto: which day it is, that it counts for nothing, and the way back to today's game.
  const retoLine = () => `<div class="gm-reto"><p><b>${esc(t("game.reto.head", { date: D.dateText(reto.day, game.day) }))}</b>
    ${esc(t("game.reto.rules"))}</p><div class="gm-buttons"><button type="button" class="btn" data-reto="">${esc(t("game.reto.back"))}</button></div></div>`;

  // At the end of a game on the top level (goals.js): the run of wins on it that today's extends, and the best one.
  function topLine(s) {
    if (game.level < G.TOP_LEVEL || !canStore()) return "";
    const { at, best } = G.levelStreaks(D.read(safeStorage(), diaryKey(), fipsSet), game.day);
    const lines = [s.won && at ? t("game.level.run", { n: at }) : "",
      best > at ? t("game.level.best", { n: best }) : at > 1 ? t("game.level.record") : ""].filter(Boolean);
    return lines.length ? `<p class="gm-level">${esc(lines.join(" "))}</p>` : "";
  }

  // At the end, tomorrow's level when it is not today's (only where storage keeps the streak).
  function tomorrowLine() {
    const next = canStore() ? L.nextLevel(saved.stats, game.day) : game.level;
    if (next === game.level) return "";
    return `<p class="gm-level">${esc(t(next > game.level ? "game.level.tomorrow.up" : "game.level.tomorrow.down", { n: next }))}</p>`;
  }

  // On the win that reaches a mode's wins.
  function unlockLine() {
    const id = M.justUnlocked(saved.stats, game.day);
    return id ? `<p class="gm-unlock">${esc(t("game.mode.unlocked", { mode: t(`game.mode.${id}`) }))}</p>` : "";
  }

  // The end of the game the tab plays; a reto's leaves out what it does not count for (the album, the Camino, the
  // modes, the stats and the level) and offers today's hex while it is still to play.
  function end(s) {
    const x = cur(), st = saved.stats || P.NO_STATS;
    const points = t("game.points", { n: P.score(s) });
    const counted = x.reto ? "" : `${s.won ? albumLine() + caminoLine() : ""}${unlockLine()}`;
    return `<section class="gm-end">
      <p class="gm-verdict">${esc(s.won ? t("game.won", { km: t("game.km", { n: int(s.best) }) }) : t("game.lost"))}</p>
      <p class="gm-answer">${esc(t("game.answer", { place: placeOf(x.cell) }))}</p>
      ${counted}
      <p>${esc(t("game.result", { points, tries: s.kms.length, max: L.guessesOf(x.level), clues: s.clues, cluesMax: P.CLUES.length }))}</p>
      ${x.reto ? "" : `<p class="muted">${esc(t("game.stats", { played: st.played, won: st.won, streak: P.currentStreak(st, game.day), best: st.best }))}</p>
      ${topLine(s)}${tomorrowLine()}`}
      <pre class="gm-share">${esc(text(s))}</pre>
      <p class="gm-bands muted">${esc(P.bandsLegend())}</p>
      <div class="gm-buttons"><button type="button" class="btn gm-copy">${esc(t("game.copy"))}</button>
        ${typeof navigator.share === "function" ? `<button type="button" class="btn gm-native">${esc(t("game.share"))}</button>` : ""}
        <button type="button" class="btn gm-image">${esc(t("game.image"))}</button></div>
      ${footer(x.reto ? null : "today", "game.next")}</section>`;
  }
}
