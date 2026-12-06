// The «Tres ciudades» / "Three cities" tab of the game dock: the mode, the turn bar, the preview of a site, the city
// cards with their yields, wonders and resources, the log, the advisors' lines on a founding, the hand-over to an
// advisor, the end with its score, the advisors' own games, share text and card, and a shared game opened from a
// link. It also draws the game on the map: one overlay (z 110) whose Path2D outlines are built again only when the
// game, the previewed hex or the hatched game changes (DECISIONS A130, A213; no static layer, so a drag keeps
// repainting only its strips, A18, A26). It frames the day's community, a new city and a shared
// game in the view, and tells the map's tooltip what a click does while the tab takes the clicks. In explore mode
// («Mandar al explorador», E500) it outlines where the explorer can go and the hexes it would reveal (A200). At the end
// it gives the game's mark against the best game the search found (nota.js, partida_mejor.json; A209). One game at a
// time is drawn hatched: an advisor's when asked for, else the reference when asked for, else a passed game.
// The model is partida.js; ext/game/index.js imports this module the first time the tab opens. The scenario «Tres
// ciudades en 1900» (A352, A353) is a second controller of this module on partida_1900.json, loaded when «Jugar en 1900»
// is first pressed: only the residents score, so its panel shows no yields, wonders, resources, hand-over or advisors,
// keeps its games apart and counts none in the stats.
import { country } from "../../app/country.js";
import { creditsBelowTopBar, dropMark, FLY_SCALE, phoneCover } from "../../app/flyToCells.js";
import { copyText, downloadCanvas } from "../../app/share.js";
import { approx, num } from "../../approx.js";
import { esc, int, pct } from "../../format.js";
import { t } from "../../i18n.js";
import { setClickHint } from "../../ui/tooltip.js";
import { fileOf, hasVoice, parts as voiceParts } from "../advisors/core/voice.js";
import * as N from "./nota.js";
import * as O from "./oficios.js";
import { endSpeaker, growthStyle, shortName } from "./caracter.js";
import { nextLine } from "./dailies.js";
import * as P from "./partida.js";
import { partidaCard } from "./partidaCard.js";
import * as stored from "../../gameStore.js";
import { fresh } from "../../app/stale.js";

const Z = 110; // with the hex game's marks: over the city banners
const { COLORS, ADVISORS } = P;
const RIVAL = "#d8d2c4";
const LABEL_PX = 22; // a border hex's points are written on it once it is this many css px across
const CITY_SCALE = 4; // css px per km a city is framed at, founded or selected: hexes wide enough for those points
const NAMES = 4; // a resource line names this many, then says how many more
// The resources a city card lists, with the lens each one opens.
const RES_LENSES = Object.freeze({ heritage: "heritage", museums: "museums", castles: "castles", fiestas: "fiestas", mw: "renewables_mw",
  crops: "crops", food: "food" });

// A screen without hover (a phone): the rules say tap and tap again (as the request tab does, E247).
const touchFirst = () => globalThis.matchMedia?.("(hover: none)").matches ?? false;
// Today's games and a scenario's are kept apart ("partida", "partida1900").
const storeName = (data) => `partida${data.scenario || ""}`;

const BEST = "partida_mejor"; // the references of the mark (nota.js), on a site that has them

export { codeDataId } from "./partida.js"; // index.js picks a link's controller by it
export const SCENARIO_FILE = "partida_1900"; // the scenario «Tres ciudades en 1900», on a site that has it

/** The scenario's data, the first time «Jugar en 1900» is pressed: partida_1900.json alone (no lens, wonder or yield
 *  of today enters it); null when it does not load. */
export async function loadScenario(app, w) {
  const part = await app.loadData(SCENARIO_FILE).catch(() => null);
  if (!part) return null;
  return P.partidaData({ w, part, people: null, lenses: new Map(), wonders: [], resources: null, states: app.data.states, nation: null });
}

/** The data, the first time the tab opens: partida.json, habitantes.json, wonders.json, partida_mejor.json where the
 *  site has it (as data.best; the tab works without it) and the values of the lenses the game reads (P.LENS_IDS, some
 *  in files of their own); the rest is already loaded. */
export async function loadPartida(app, w) {
  const best = country().data?.includes(BEST) ? app.loadData(BEST).catch(() => null) : null;
  // The recetario (recetarioPanel.js), on a map whose data has recetario.json, loaded beside the rest: if either
  // fails, the tab goes on without it.
  const recetario = Promise.all(country().data?.includes("recetario")
    ? [app.loadData("recetario").catch(() => null), fresh(import("./recetarioPanel.js")).catch(() => null)] : [null, null]);
  // The ranks (rangoPanel.js), the same way, on a map whose data has rangos.json (A346).
  const rangos = Promise.all(country().data?.includes("rangos")
    ? [app.loadData("rangos").catch(() => null), fresh(import("./rangoPanel.js")).catch(() => null)] : [null, null]);
  const [part, hab, wonders, values, ref] = await Promise.all([...["partida", "habitantes", "wonders"].map((n) => app.loadData(n)),
    app.lensValues(P.LENS_IDS.filter((id) => app.lensById.has(id))), best]);
  if (!part || !hab || values.some((v) => !v)) return null;
  const nation = app.data.nation?.nation || app.data.nation;
  const data = P.partidaData({ w, part, people: hab.people, lenses: app.lensById, wonders: wonders?.wonders || [], resources: app.data.resources,
    states: app.data.states, nation: nation.yields });
  data.best = ref?.best || null;
  // A file made on other data or rules gives no references at all, so the rules do not promise a mark that never comes.
  if (data.best && !N.benchmark(data, { region: null })) data.best = null;
  const [doc, m] = await recetario;
  if (doc && m) data.recetario = m.recetarioSection(app, data, doc);
  const [rDoc, rm] = await rangos;
  if (rDoc && rm) data.rango = rm.rangoSection(app, data, rDoc);
  return data;
}

/**
 * The tab's controller for day `day`. opts: {shareUrl(hashValue, extra), log(entry) (app.game.log: a finished daily
 * game goes into the diary, DECISIONS A343), footer(own, next) (index.js: the dailies left today and the line `next`)}.
 * Returns {render(el), click(cell, ev) → handled?, hover(cell), open(code) (a code from a link), enter(el), leave()}.
 */
export function partidaTab(app, data, { shareUrl, log = () => false, scenario: toScenario = null, footer = nextLine }, day) {
  const lang = country().lang;
  const sc = data.scenario; // a scenario's controller (A353), or null for today's game
  const loadSaved = () => stored.loadSaved(storeName(data));
  const save = (change) => stored.save({ ...loadSaved(), ...change }, storeName(data));
  const saved = loadSaved();
  let mode = saved.mode === "free" ? "free" : "daily";
  let notice = "";
  const games = { daily: resume(saved.daily, "daily"), free: resume(saved.free, "free") };
  let challenge = null; // a daily game of another day, from a link: not kept, not in the stats
  let shared = null; // a free game from a link, shown as it ended
  let rival = null; // {game, score}: the sharer's daily game, shown beside one's own of the same day once it is over
  let ghostKey = null; // the advisor whose game is drawn hatched instead of the rival's (A213)
  let framed = null; // the game the view was last framed for
  let benchOn = false, benchOpen = false; // the reference drawn on the map; its fold open
  let selected = -1, preview = -1, pending = -1;
  let exploring = false; // explore mode: a click sends the explorer
  let moved = 0; // bumped when the game changes or another is shown, never on a hover: the reach is worked out again then
  let reachAt = -1, reachCells = null, reachPath = null;
  let voices = []; // the advisors' lines on the player's last founding
  let el = null, offOverlay = null, offHint = null, mark = null, version = 0, paths = null, pathsAt = -1;
  const lineDocs = new Map(); // advisor key → Promise<consejeros doc | null>
  let ending = null; // {g, speaker}: who speaks at the end of game g (caracter.js endSpeaker, E517), once worked out
  // The tab's sections (recetarioPanel.js, rangoPanel.js), those the map's data has: each gives the hooks it has, and the tab calls
  // them in this order (A347). `sectionsHtml(hook, ...args)`: what every section's hook returns, joined.
  const sections = [data.recetario, data.rango].filter(Boolean);
  const sectionsHtml = (hook, ...args) => sections.map((s) => s[hook]?.(...args) || "").join("");

  // The saved game; one saved on other data is played again on today's, and the panel says so (as for a link).
  function resume(entry, m) {
    const r = P.resumeGame(data, entry, m, day);
    if (r.warning && m === mode) notice = t(`game.pt.code.${r.warning}`);
    return r.game;
  }
  const game = () => shared || challenge || games[mode];
  const playing = () => !shared && !game().over;
  const counts = () => !shared && !challenge && mode === "daily" && !sc; // a scenario stays out of the stats
  const shownRival = (g) => (P.rivalShown(g, rival) ? rival : null);
  // The advisors' games beside one's own finished game, never beside a shared one.
  const advisorGames = (g) => (shared ? [] : P.advisorGames(g));
  // The game drawn hatched: the advisor's toggled on, else the passed rival's.
  // The advisor's game asked for (A213), else null: hatched() puts it before the reference and the passed game.
  const ghost = (g) => (ghostKey ? P.ghostGame(advisorGames(g), ghostKey, null) : null);

  function persist() {
    const g = game();
    if (shared || challenge) return;
    const entry = { code: P.encode(g), ended: g.turn, ...(mode === "daily" ? { day } : {}) };
    save({ [mode]: entry, mode });
    for (const s of sections) s.record?.(g);
  }
  function changed() {
    version++;
    app.requestDraw();
  }
  // Where the explorer can go now (a Set), worked out once per change of the game.
  function reachable() {
    if (reachAt !== moved) [reachAt, reachCells, reachPath] = [moved, new Set(P.reach(game())), null];
    return reachCells;
  }

  // --- the map ------------------------------------------------------------------------------------------------------
  const grid = data.grid;
  // Each hex edge of `cells` that does not face another of them, into `path` (map km).
  function outline(path, cells) {
    const set = cells instanceof Set ? cells : new Set(cells);
    for (const c of set) {
      const x = grid.cx(c), y = grid.cy(c);
      for (let d = 0; d < 6; d++) {
        if (set.has(grid.neighbour(c, d))) continue;
        const [ax, ay] = grid.corners[d], [bx, by] = grid.corners[(d + 1) % 6];
        path.moveTo(x + ax, y + ay);
        path.lineTo(x + bx, y + by);
      }
    }
    return path;
  }
  function hexes(path, cells, f = 1) {
    for (const c of cells) {
      const x = grid.cx(c), y = grid.cy(c);
      path.moveTo(x + grid.corners[0][0] * f, y + grid.corners[0][1] * f);
      for (let k = 1; k < 6; k++) path.lineTo(x + grid.corners[k][0] * f, y + grid.corners[k][1] * f);
      path.closePath();
    }
    return path;
  }
  function build() {
    const g = game();
    const cities = g.cities.map((c) => ({ fill: hexes(new Path2D(), c.cells), edge: outline(new Path2D(), c.cells) }));
    const border = !g.over && selected >= 0 ? P.frontier(g, selected) : [];
    const front = border.length ? hexes(new Path2D(), border, 0.9) : null;
    const label = (faint) => (cell) => ({ cell, faint, text: P.myriadText(P.hexGain(g, cell, selected), lang) });
    // With a city selected, the hexes the explorer saw just beyond its frontier carry their points too, fainter.
    const labels = [...border.map(label(false)), ...(border.length ? P.seenBeyond(g, selected) : []).map(label(true))];
    const next = g.over || shared ? [] : P.growth(g).filter((x) => x.cell >= 0);
    const scouting = exploring && playing();
    const ring = preview >= 0 && selected < 0 && !scouting && playing() && !P.foundError(g, preview) ? outline(new Path2D(), P.ring(g, preview)) : null;
    // Before the first city the reach is the whole community or all of Spain, whose edge is already on the map.
    if (scouting && g.cities.length) {
      const cells = reachable(); // first: a change of the game drops the old outline
      reachPath ||= outline(new Path2D(), cells);
    }
    const target = scouting && preview >= 0 ? outline(new Path2D(), P.revealed(data, preview)) : null;
    // One hatched layer: the reference when asked for, else the game passed for the same day.
    const other = hatched(g), rv = other && [...P.territory(other)];
    const founders = other && other === benchGame(g) ? other.cities.map((c) => c.cell) : [];
    return { cities, front, labels, next, ring, founders, reach: scouting && g.cities.length ? reachPath : null, target,
      rival: rv && { fill: hexes(new Path2D(), rv), edge: outline(new Path2D(), rv) } };
  }
  let hatch = null;
  function hatchPattern(ctx) {
    if (hatch) return hatch;
    const c = document.createElement("canvas");
    c.width = c.height = 10;
    const x = c.getContext("2d");
    x.strokeStyle = RIVAL;
    x.lineWidth = 2;
    x.beginPath();
    x.moveTo(0, 10);
    x.lineTo(10, 0);
    x.stroke();
    hatch = ctx.createPattern(c, "repeat");
    return hatch;
  }
  const overlay = {
    id: "game-partida", z: Z,
    draw(ctx, cam) {
      if (pathsAt !== version) [paths, pathsAt] = [build(), version];
      const s = cam.scale;
      ctx.save();
      ctx.lineJoin = "round";
      if (paths.rival) {
        const pat = hatchPattern(ctx);
        pat.setTransform?.(new DOMMatrix().scale(1 / s));
        ctx.fillStyle = pat;
        ctx.globalAlpha = 0.8;
        ctx.fill(paths.rival.fill);
        ctx.globalAlpha = 1;
        ctx.setLineDash([5 / s, 4 / s]);
        ctx.strokeStyle = RIVAL;
        ctx.lineWidth = 2 / s;
        ctx.stroke(paths.rival.edge);
        ctx.setLineDash([]);
      }
      // The reference's founding hexes: a ring each, so its three cities can be told apart from the hatch.
      for (const cell of paths.founders) {
        ctx.beginPath();
        ctx.arc(grid.cx(cell), grid.cy(cell), Math.max(grid.R * 0.6, 6 / s), 0, Math.PI * 2);
        ctx.lineWidth = 4 / s;
        ctx.strokeStyle = "rgba(20,14,4,.85)";
        ctx.stroke();
        ctx.lineWidth = 2 / s;
        ctx.strokeStyle = RIVAL;
        ctx.stroke();
      }
      paths.cities.forEach((p, k) => {
        ctx.fillStyle = COLORS[k];
        ctx.globalAlpha = 0.38;
        ctx.fill(p.fill);
        ctx.globalAlpha = 1;
        ctx.strokeStyle = "rgba(20,14,4,.85)";
        ctx.lineWidth = 4 / s;
        ctx.stroke(p.edge);
        ctx.strokeStyle = COLORS[k];
        ctx.lineWidth = (k === selected ? 3 : 2) / s;
        ctx.stroke(p.edge);
      });
      if (paths.front) {
        ctx.setLineDash([4 / s, 3 / s]);
        ctx.strokeStyle = COLORS[selected];
        ctx.lineWidth = 1.5 / s;
        ctx.stroke(paths.front);
        ctx.setLineDash([]);
      }
      // The hex each city takes at the turn's end: a dot, ringed when the player picked it.
      for (const { k, cell, picked } of paths.next) {
        const x = grid.cx(cell), y = grid.cy(cell), r = Math.max(grid.R * 0.28, 3 / s);
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fillStyle = COLORS[k];
        ctx.fill();
        ctx.lineWidth = (picked ? 2.5 : 1.2) / s;
        ctx.strokeStyle = picked ? "#fff8e6" : "rgba(20,14,4,.9)";
        ctx.stroke();
      }
      // The points each border hex would add every turn, once the hexes are wide enough to hold them.
      if (paths.labels.length && 2 * grid.R * s >= LABEL_PX) {
        const px = 11 / s;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.lineWidth = 3 / s;
        ctx.strokeStyle = "rgba(20,14,4,.9)";
        ctx.fillStyle = "#fff8e6";
        for (const { cell, text, faint } of paths.labels) {
          const x = grid.cx(cell), y = grid.cy(cell) - grid.R * 0.45;
          ctx.font = `${faint ? "italic 500" : "600"} ${px}px system-ui, sans-serif`; // seen, not on the border
          ctx.globalAlpha = faint ? 0.5 : 1;
          ctx.strokeText(text, x, y);
          ctx.fillText(text, x, y);
        }
        ctx.globalAlpha = 1;
      }
      if (paths.reach) {
        ctx.strokeStyle = "rgba(20,14,4,.75)";
        ctx.lineWidth = 3 / s;
        ctx.stroke(paths.reach);
        ctx.setLineDash([3 / s, 3 / s]);
        ctx.strokeStyle = "#bfe3ff";
        ctx.lineWidth = 1.5 / s;
        ctx.stroke(paths.reach);
        ctx.setLineDash([]);
      }
      for (const p of [paths.ring, paths.target]) {
        if (!p) continue;
        ctx.setLineDash([6 / s, 4 / s]);
        ctx.strokeStyle = "rgba(20,14,4,.85)";
        ctx.lineWidth = 4 / s;
        ctx.stroke(p);
        ctx.strokeStyle = "#fff1c4";
        ctx.lineWidth = 2 / s;
        ctx.stroke(p);
        ctx.setLineDash([]);
      }
      ctx.restore();
    },
  };

  // The day's community, the rest dimmed (the app caches the highlight's geometry).
  function highlight() {
    const g = game();
    if (g.mode !== "daily" || shared) {
      mark = dropMark(app, mark);
      return;
    }
    if (mark?.region !== g.region) {
      const states = new Set(app.data.states.flatMap((s, i) => (s.community?.code === g.region ? [i] : [])));
      mark = { states, dimOthers: true, region: g.region };
    }
    app.setHighlight(mark);
  }
  const regionName = (code) => app.data.states.find((s) => s.community?.code === code)?.community?.name || "";

  // Bring `target` ({cells} or {states}) into the visible area, zooming in to `scale` at most (never out of a closer
  // view), clear of the bottom sheet and the lens legend on a phone.
  function frame(target, scale = FLY_SCALE) {
    const b = app.highlightBounds?.(target);
    if (!b) return;
    const phone = globalThis.matchMedia?.("(max-width: 700px)").matches;
    const pads = phone ? phoneCover(app) : { padTop: 24 + creditsBelowTopBar(app) };
    app.fitBounds(b.x0, b.y0, b.x1, b.y1, { ...pads, maxScale: Math.max(app.cam.scale, scale) });
  }
  // A game's territory and that of the game hatched beside it (the reference or the passed one).
  function withOther(g) {
    const cells = P.territory(g), other = hatched(g);
    if (other) for (const c of P.territory(other)) cells.add(c);
    return cells;
  }
  // Once per game shown: its territories (a shared game, a game under way), else the day's community.
  function frameGame() {
    const g = game();
    if (framed === g) return;
    framed = g;
    const cells = withOther(g);
    if (cells.size) frame({ cells });
    else if (g.mode === "daily" && mark) frame(mark);
  }

  // --- moves -------------------------------------------------------------------------------------------------------
  function reveal(cells) {
    if (cells.length) app.emit("reveal", { cells });
  }

  function click(cell, ev = {}) {
    if (!el) return false;
    const g = game();
    if (!playing()) return false; // a finished or shared game lets the map open its panels
    const touch = ev.pointerType === "touch" || ev.pointerType === "pen";
    if (exploring) return scout(g, cell, touch);
    const k = g.held.get(cell);
    if (selected >= 0 && P.frontier(g, selected).includes(cell)) {
      const err = P.pick(g, selected, cell);
      if (err) app.ui.toast(t(`game.pt.err.${err}`));
      preview = -1; // the preview shows the city's pick now
      after();
      if (touch) el?.querySelector(".pt-preview")?.scrollIntoView?.({ block: "nearest" });
      return true;
    }
    if (k != null) {
      select(selected === k ? -1 : k);
      return true;
    }
    if (g.cities.length >= P.CITIES) {
      app.ui.toast(t(selected >= 0 ? "game.pt.err.notFrontier" : "game.pt.err.pickCity"));
      return true;
    }
    const err = P.foundError(g, cell);
    if (err) {
      pending = -1;
      app.ui.toast(t(`game.pt.err.${err}`));
      return true;
    }
    if (touch && pending !== cell) { // first tap: the preview (E247); a second tap on the same hex founds
      pending = cell;
      setPreview(cell);
      // On a phone the sheet keeps its scroll: bring the preview, with its «tap again», into view.
      el.querySelector(".pt-preview")?.scrollIntoView?.({ block: "nearest" });
      return true;
    }
    pending = -1;
    P.found(g, cell);
    selected = -1;
    preview = -1;
    reveal(g.cities.at(-1).cells);
    frame({ cells: new Set(g.cities.at(-1).cells) }, CITY_SCALE);
    advise(g, g.cities.length - 1);
    after();
    el?.querySelector(".pt-city:last-of-type")?.scrollIntoView?.({ block: "start" }); // its heading, under the turn bar
    return true;
  }
  // Explore mode: send the explorer to `cell` (on a touch screen, a first tap previews it, as founding does).
  function scout(g, cell, touch) {
    const err = P.exploreError(g, cell);
    if (err) {
      pending = -1;
      app.ui.toast(t(`game.pt.err.${err}`));
      return true;
    }
    if (touch && pending !== cell) {
      pending = cell;
      setPreview(cell);
      el.querySelector(".pt-preview")?.scrollIntoView?.({ block: "nearest" });
      return true;
    }
    P.explore(g, cell);
    exploring = false;
    pending = preview = -1;
    reveal(P.revealed(data, cell));
    after();
    el?.querySelector(".pt-preview")?.scrollIntoView?.({ block: "nearest" });
    return true;
  }
  function setExploring(on) {
    exploring = on;
    selected = preview = pending = -1;
    after(false);
  }

  // Select city k (-1: none) to choose where it grows; its territory and border come into view, close enough for the
  // border's points.
  function select(k) {
    selected = k;
    exploring = false;
    preview = -1;
    if (k >= 0) frame({ cells: new Set([...game().cities[k].cells, ...P.frontier(game(), k)]) }, CITY_SCALE);
    after(false);
  }

  function endTurn() {
    const g = game();
    if (!playing()) return;
    const before = g.log.length;
    P.endTurn(g);
    reveal(g.log.slice(before).map((e) => e.cell));
    selected = -1;
    exploring = false;
    if (g.over) finish(g);
    after();
    el?.querySelector(g.over ? ".pt-end" : ".pt-turn")?.scrollIntoView?.({ block: "nearest" });
  }

  // «Que gobierne un consejero»: advisor `key` plays the rest of the game at once (E514). The advisors' lines stay
  // those of the player's own founding: the advisor's foundings were not the player's choice. The view takes in the
  // whole game.
  function govern(key) {
    const g = game();
    if (!playing() || P.governError(g)) return;
    const before = g.log.length, had = g.cities.length;
    P.govern(g, key);
    reveal([...g.cities.slice(had).flatMap((c) => c.cells), ...g.log.slice(before).map((e) => e.cell)]);
    selected = preview = pending = -1;
    finish(g);
    after();
    frame({ cells: P.territory(g) });
    el?.querySelector(".pt-end")?.scrollIntoView?.({ block: "nearest" });
  }

  function finish(g) {
    if (!counts()) return;
    const s = loadSaved();
    const won = P.heritageVictory(g).won;
    save({ stats: P.recordResult(s.stats, day, won, !!g.governor) });
    if (g.cities.length) log({ k: "pt", day, cells: g.cities.map((c) => c.cell), gov: g.governor ?? null, won });
  }

  function after(store = true) {
    moved++;
    if (store) persist();
    changed();
    render();
  }

  function setPreview(cell) {
    if (cell === preview) return;
    preview = cell;
    changed();
    const box = el?.querySelector(".pt-preview");
    if (box) box.innerHTML = previewHtml();
    wireLensButtons(box);
  }

  function hover(cell) {
    if (!el || pending >= 0) return;
    const g = game();
    if (exploring) return setPreview(playing() && reachable().has(cell) ? cell : -1);
    const canFound = selected < 0 && g.cities.length < P.CITIES && data.isLand(cell) && !g.held.has(cell);
    const border = selected >= 0 && !P.turnSpent(g) && P.frontier(g, selected).includes(cell);
    const seen = g.seen.has(cell) && !g.held.has(cell);
    setPreview(playing() && (canFound || border || seen) ? cell : -1);
  }

  // What a click on `cell` does while the tab takes the clicks, for the map's tooltip: null keeps the map's own line
  // (a finished or shared game lets the map open its panels).
  // What a section adds to a border hex's tooltip, after « · » (the ranks: the rank it brings, A346).
  const sectionTips = (g, cell) => sections.map((s) => s.tip?.(g, selected, cell)).filter(Boolean).map((x) => ` · ${x}`).join("");
  function clickHint(cell) {
    const g = game();
    if (!el || !playing()) return null;
    if (exploring) return P.scoutTurnError(g) || !reachable().has(cell) ? "" : t("game.pt.tip.explore"); // cached reach
    const k = g.held.get(cell);
    if (selected >= 0 && P.frontier(g, selected).includes(cell)) {
      return P.turnSpent(g) ? "" : t("game.pt.tip.pick", { name: g.cities[selected].name }) + sectionTips(g, cell);
    }
    if (k != null) return t("game.pt.tip.select", { name: g.cities[k].name });
    return P.foundError(g, cell) ? "" : t("game.pt.tip.found");
  }

  // The five advisors' consejeros files this map has, loaded once: [keys, Promise<[doc | null]>].
  function voiceDocs() {
    const keys = ADVISORS.filter(hasVoice);
    return [keys, Promise.all(keys.map((key) => {
      if (!lineDocs.has(key)) lineDocs.set(key, app.loadData(fileOf(key)).catch(() => null));
      return lineDocs.get(key);
    }))];
  }

  // The advisors' lines on the player's founding of city k: each of the five says its first line about the city's
  // place that it did not say about an earlier city (P.foundingVoices).
  async function advise(g, k) {
    const city = g.cities[k];
    voices = [];
    if (sc) return; // the advisors speak of today's figures
    const [keys, loading] = voiceDocs();
    const docs = await loading;
    if (game() !== g || g.cities[k] !== city) return;
    const sources = new Map((app.data.sources || []).map((s) => [s.id, s]));
    voices = P.foundingVoices(keys.map((key, i) => ({ key, doc: docs[i] })), g.cities.slice(0, k + 1), data.stateOf)
      .filter((v) => v.k === k)
      .map(({ key, doc, line }) => {
        const chars = new Map(doc.characters.map((x) => [x.id, x]));
        return { key, k, city: city.name, ...voiceParts(line, chars.get(line.character), lang, sources.get(line.source)) };
      });
    render();
  }

  // --- the panel ----------------------------------------------------------------------------------------------------
  // A part's chip; `tags`, one or a list: «estimado» (an estimated share of the yield) and «regla del juego» (the
  // entorno, E504, and the oficios, E659, which can be estimated as well).
  // The figures each rule paragraph fills in (the others take the entorno's).
  const RULE_VARS = { oficios: () => O.oficiosRuleVars(data, lang), diminish: () => P.diminishRuleVars(lang), vocation: () => P.vocationRuleVars(lang) };
  const TAGS = { est: ["pt-est", "game.pt.estimado"], rule: ["pt-est pt-rule", "game.pt.rule.tag"] };
  const tagHtml = (tag) => ` <span class="${TAGS[tag][0]}">${esc(t(TAGS[tag][1]))}</span>`;
  const chip = (key, x, tags = [], sign = "", unit = "‱") => `<span class="pt-chip pt-${key}" title="${esc(t(`game.pt.part.${key}`))}">${P.EMOJI[key]} ${esc(t(`game.pt.part.${key}`))}
    <b>${sign}${esc(P.myriadText(x, lang))} ${esc(unit)}</b>${[tags].flat().filter(Boolean).map(tagHtml).join("")}</span>`;
  // The residents' chip: their ‱ or, under the square root of E726, its points, a game rule. `x`: what they score
  // or, for a border hex, what they add to the city (P.peopleGain).
  const peopleChip = (g, x) => (g.rules.rootPeople ? chip("people", x, "rule", "", t("game.pt.unit.root")) : chip("people", x));
  // The sign of a gain that can go either way (the oficios): myriadText writes a loss's minus, and a gain that rounds to
  // nothing gets no plus.
  const plus = (x) => (x > 0 && /[1-9]/.test(P.myriadText(x, lang)) ? "+" : "");

  // What a set of hexes holds this year: the yields in ‱ and the residents' part (`people`: what a border hex adds to
  // its city; by default the part of `cells` alone), the `entorno` they add (a preview: what joining gains, with its
  // reasons and sentence; a city: its own, with its reasons on one line), the `oficios` ({x: the part, or what joining
  // changes; lines: its sentences}, E659) under the bar of what `cells` work at, the wonders, the resources. A
  // scenario shows only the part that scores (A447). `diminish`: what the diminishing returns take away (E762).
  function bodyHtml(cells, year, { perHex = false, entorno = 0, oficios = null, people = null, diminish = 0 } = {}) {
    const y = P.territoryYields(data, cells, year), g = game();
    if (sc) return `<div class="pt-chips">${P.partsOf(data, g.rules).map((k) => chip(k, P.turnParts(data, cells, year, null, g.rules)[k])).join("")}</div>`;
    const chips = P.YIELDS.map((k) => chip(k, P.perMyriad(y[k], data.nation[k]), y.modelled[k] > 0 ? "est" : null)).join("")
      + peopleChip(g, people ?? P.peoplePart(data, cells, year, g.rules))
      + (entorno ? chip("entorno", entorno, "rule", "+") : "")
      + (oficios?.x ? chip("oficios", oficios.x, O.cityMix(data, oficios.of || cells).modelled ? ["rule", "est"] : "rule", plus(oficios.x)) : "")
      + (/[1-9]/.test(P.myriadText(diminish, lang)) ? chip("diminish", diminish, "rule") : "");
    const reasons = entorno ? P.entornoReasons(g, cells) : [];
    const why = !entorno ? "" : perHex ? `<ul class="pt-why">${reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      <p>${esc(P.entornoSentence(g, cells, lang))}</p>` : `<p class="pt-why-line muted">${esc(reasons.join(" · "))}</p>`;
    const set = new Set(cells), wonders = P.wondersIn(data, set), res = P.resourcesIn(data, cells);
    const byClass = P.CLASSES.map((cls) => [cls, wonders.filter((wd) => wd.rule === cls)]).filter(([, l]) => l.length);
    const pat = perHex ? `<p class="pt-pat muted">${esc(t("game.pt.patrimonio"))}: ${cells.map((c) => `<span title="${esc(data.nameOf(c))}">${data.patrimonio(c)}</span>`).join(" · ")}</p>` : "";
    return `<div class="pt-chips">${chips}</div>
      ${why}
      ${oficiosHtml(cells, oficios?.lines || [], oficios?.figures)}
      ${pat}
      ${byClass.length ? `<ul class="pt-wonders">${byClass.map(([cls, l]) => `<li><b>${esc(t(`game.pt.class.${cls}`))}</b> ${esc(l.map((wd) => wd.name).join(" · "))}</li>`).join("")}</ul>` : ""}
      ${resHtml(res)}`;
  }

  // The bar of what the workers of `cells` do (five groups, their share of those who state an occupation), «estimado»
  // when part of it comes from the rest of the province (E660), its sentence and `lines` (the trades above Spain, or
  // what a border hex would change) with `figures` under them, muted. The legend gives the three trades that score
  // with Spain's share beside them, with one decimal or as many as tell the two apart, so the bonus can be read off it. Nothing on a file without trades.
  function oficiosHtml(cells, lines, figures = []) {
    if (!data.part.oficios) return "";
    const mix = O.cityMix(data, cells);
    if (!mix.stated) return "";
    const es = O.spainShares(data), share = (k) => O.shareOf(mix, k), name = (k) => t(`game.pt.oficio.${k}`);
    const label = (k) => {
      if (!(k in O.TRADES)) return `${name(k)} ${pct(share(k), 0)}`;
      const d = O.digitsApart(share(k), O.shareOf(es, k));
      return t("game.pt.oficios.legend", { name: name(k), share: pct(share(k), d), spain: pct(O.shareOf(es, k), d) });
    };
    const est = mix.modelled ? t("game.pt.estimado") : "";
    return `<div class="pt-of"><div class="pt-of-bar" role="img" aria-label="${esc([`${t("game.pt.oficios.bar")}: ${O.GROUPS.map(label).join(" · ")}`, est].filter(Boolean).join(" · "))}">
        ${O.GROUPS.map((k) => `<span class="pt-of-${k}" style="width:${(100 * share(k)).toFixed(2)}%" title="${esc(label(k))}"></span>`).join("")}</div>
      <ul class="pt-of-legend" aria-hidden="true">${O.GROUPS.map((k) => `<li><i class="pt-of-${k}"></i>${esc(label(k))}</li>`).join("")}${est ? `<li>${tagHtml("est")}</li>` : ""}</ul>
      ${[O.mixSentence(data, cells, lang), ...lines].filter(Boolean).map((x) => `<p>${esc(x)}</p>`).join("")}
      ${figures.map((x) => `<p class="muted">${esc(x)}</p>`).join("")}</div>`;
  }

  function resHtml(res) {
    const rows = [];
    const lensBtn = (key) => (app.lensById.has(RES_LENSES[key]) ? `<button type="button" class="adv-mini pt-lens" data-lens="${esc(RES_LENSES[key])}">${esc(t("game.pt.lens"))}</button>` : "");
    const list = (names) => (names.length > NAMES ? [...names.slice(0, NAMES), t("game.pt.more", { n: names.length - NAMES })] : names).join(" · ");
    const named = (key, r) => r.n && rows.push(`<li><span>${esc(t(`game.pt.res.${key}`, { n: r.n }))}${r.names.length ? `: ${esc(list(r.names))}` : ""}</span>${lensBtn(key)}</li>`);
    if (res.heritage) rows.push(`<li><span>${esc(t("game.pt.res.heritage", { n: res.heritage }))}</span>${lensBtn("heritage")}</li>`);
    named("castles", res.castles);
    named("museums", res.museums);
    named("fiestas", res.fiestas);
    named("food", res.food);
    if (res.mw > 0) rows.push(`<li><span>${esc(t("game.pt.res.mw", { n: approx(res.mw, lang) }))}</span>${lensBtn("mw")}</li>`);
    if (res.crops.length) rows.push(`<li><span>${esc(t("game.pt.res.crops", { list: res.crops.join(" · ") }))} ${res.cropsNote ? `<span class="muted" title="${esc(res.cropsNote)}">${esc(res.cropsNote.split(":")[0])}</span>` : ""}</span>${lensBtn("crops")}</li>`);
    if (res.items.length) rows.push(`<li><span>${esc(t("game.pt.res.items", { list: list(res.items.map((it) => `${data.types.get(it.type)?.emoji || ""} ${it.name}`)) }))}</span></li>`);
    return rows.length ? `<ul class="pt-res">${rows.join("")}</ul>` : "";
  }

  // With a city selected: the border hex under the pointer, else the one the city takes now (its pick or default).
  // Once the explorer has used up the turn, only the default: there is no pick to make.
  function growHtml(g) {
    const next = P.growth(g).find((x) => x.k === selected), spent = P.turnSpent(g);
    const cell = preview >= 0 && !spent ? preview : next?.cell ?? -1;
    if (cell < 0) return "";
    const city = g.cities[selected].name, name = data.nameOf(cell);
    const head = cell === next?.cell && !next.picked ? t("game.pt.growDefault", { city, name }) : t("game.pt.growPreview", { city, name });
    const own = g.cities[selected].cells;
    const oficios = { x: P.oficiosGain(g, selected, [cell]), of: [...own, cell], lines: O.flipSentences(data, own, cell), figures: O.flipShares(data, own, cell, lang) };
    return `<h4>${esc(head)}</h4><p>${esc(P.growthSentence(g, cell, lang, selected))}</p>
      ${vocationHint(g, [cell], selected)}
      ${sectionsHtml("preview", g, [cell], { city: selected, cell })}
      ${bodyHtml([cell], P.playYear(g), { perHex: true, entorno: P.entornoGain(g, [cell]), oficios, people: P.peopleGain(g, selected, [cell]), diminish: P.diminishGain(g, selected, [cell]) })}
      ${spent ? `<p class="pt-hint muted">${esc(t("game.pt.err.explored"))}</p>` : ""}`;
  }

  // A hex's terrain, as the map's tooltip has it (CORINE Land Cover 2018, ETOPO1): all a site shows before it is known.
  function terrainHtml(cell) {
    const { name, elev } = P.terrainOf(data, cell);
    return `<p class="pt-terrain">${esc(t("game.pt.terrain", { what: name || t("core.tip.land"), m: int(elev) }))}</p>`;
  }
  const hint = (cell, tap, click) => `<p class="pt-hint muted">${esc(t(pending === cell ? tap : click))}</p>`;

  // The preview, by priority (E502): a selected city's border; explore mode; a site to found on (its figures only once
  // known); a hex the explorer saw; failing those, this turn's scout report.
  function previewHtml() {
    const g = game();
    if (!playing()) return "";
    if (selected >= 0 && (preview < 0 || P.frontier(g, selected).includes(preview))) return growHtml(g);
    if (exploring) {
      const how = `game.pt.exploreHow${g.cities.length ? "" : "First"}${touchFirst() ? "Touch" : ""}`;
      return preview < 0 ? `<p class="pt-hint">${esc(t(how))}</p>` : `<h4>${esc(t("game.pt.exploreHere", { name: data.nameOf(preview) }))}</h4>${terrainHtml(preview)}
        <p>${esc(P.exploreSentence(g, preview))}</p>${hint(preview, "game.pt.tapAgainExplore", "game.pt.clickToExplore")}`;
    }
    if (preview < 0) {
      const sc = P.scouts(g).find((e) => e.turn === g.turn);
      return sc ? seenHtml(t("game.pt.seenFrom", { name: data.nameOf(sc.cell), n: P.revealed(data, sc.cell).length }), P.revealed(data, sc.cell)) : "";
    }
    if (selected < 0 && !P.foundError(g, preview)) {
      const known = P.siteKnown(g, preview);
      return `<h4>${esc(t("game.pt.preview", { name: data.nameOf(preview) }))}</h4>
        ${known ? "" : terrainHtml(preview)}
        <p>${esc(P.previewSentence(g, preview, lang))}</p>
        ${known ? vocationHint(g, P.ring(g, preview)) : ""}
        ${known ? sectionsHtml("preview", g, P.ring(g, preview), { site: preview }) : ""}
        ${known ? bodyHtml(P.ring(g, preview), P.yearOf(g.turn, data), { perHex: true, entorno: P.entornoGain(g, P.ring(g, preview)), oficios: cityOficios(P.ring(g, preview)), diminish: P.diminishGain(g, null, P.ring(g, preview)) }) : ""}
        ${hint(preview, "game.pt.tapAgain", "game.pt.clickToFound")}`;
    }
    return g.seen.has(preview) && !g.held.has(preview) ? seenHtml(t("game.pt.seenHex", { name: data.nameOf(preview) }), [preview]) : "";
  }
  // What the explorer saw: `cells`' figures under `head`, which says whether they are one hex or a trip's sum.
  const seenHtml = (head, cells) => `<h4>${esc(head)}</h4>${bodyHtml(cells, P.playYear(game()), { perHex: true, entorno: P.entornoGain(game(), cells) })}`;

  // A city's oficios, or a new one's on a site (E659): its part and a line per trade above Spain.
  const cityOficios = (cells) => ({ x: O.oficiosPoints(data, cells), lines: O.bonusLines(data, cells) });

  // The oficios rows of the exact figures: each group with its share and Spain's (one decimal), then the part.
  function oficiosRows(cells, row) {
    if (!data.part.oficios) return "";
    const mix = O.cityMix(data, cells), es = O.spainShares(data), one = (x) => O.pctOne(x, lang);
    const above = O.oficiosBonuses(data, cells).map((k) => t(`game.pt.oficios.who.${k}`));
    return O.GROUPS.map((k) => row(t(`game.pt.oficio.${k}`), int(mix[k]), t("game.pt.exact.oficios", { share: one(O.shareOf(mix, k)), spain: one(O.shareOf(es, k)) }))).join("")
      + row(t("game.pt.part.oficios"), `${num(O.oficiosPoints(data, cells), 2, lang)}\u00a0‱`,
        [above.length ? t("game.pt.exact.oficiosAbove", { list: above.join(", ") }) : "", mix.modelled ? t("game.pt.exact.modelled", { n: int(mix.modelled) }) : ""].filter(Boolean).join(" · "));
  }

  // The exact figures of a city and where they come from (A128, A129: prose carries one rounded figure).
  function exactHtml(g, k, year) {
    const c = g.cities[k];
    if (sc) return exactScenarioHtml(g, c, year);
    const y = P.territoryYields(data, c.cells, year), prov = data.provinceOf(c.cell), gold = P.goldYear(data, prov?.fips, year);
    const v = data.part.vintage;
    const row = (label, value, note = "") => `<tr><th scope="row">${esc(label)}</th><td>${esc(value)}</td><td class="muted">${esc(note)}</td></tr>`;
    // What each yield row says beside its figure: Science is always a split of the community's R&D; the rest only
    // when part of it is estimated.
    const note = (k) => [k === "science" ? t("game.pt.exact.science") : "",
      y.modelled[k] ? t("game.pt.exact.modelled", { n: int(y.modelled[k]) }) : ""].filter(Boolean).join(" · ");
    const stage = gold.year != null && data.part.gdp_stage?.[String(gold.year)];
    return `<details class="pt-exact"><summary>${esc(t("game.pt.exact"))}</summary>
      <table>${P.YIELDS.map((k) => row(t(`game.pt.part.${k}`), int(y[k]), note(k))).join("")}
      ${row(t("game.pt.part.people"), int(y.people), String(year))}
      ${g.rules.rootPeople ? row(t("game.pt.exact.root"), num(P.peoplePart(data, c.cells, year, g.rules), 2, lang),
        t("game.pt.exact.rootOf", { x: `${num(P.perMyriad(y.people, data.spainPop(year)), 2, lang)}\u00a0‱` })) : ""}
      ${row(t("game.pt.part.entorno"), `${num(P.entornoPoints(data, g.held, c.cells), 2, lang)}\u00a0‱`, t("game.pt.exact.entorno", P.entornoCounts(data, g.held, c.cells)))}
      ${oficiosRows(c.cells, row)}
      ${g.rules.saturate ? row(t("game.pt.part.diminish"), `${num(P.turnParts(data, c.cells, year, g.held, g.rules).diminish, 2, lang).replace("-", "\u2212")}\u00a0‱`, t("game.pt.exact.diminish", P.diminishCounts(data, g.held, c.cells))) : ""}
      ${gold.value != null ? row(t("game.pt.exact.gold", { province: prov.name }), `${int(gold.value)}\u00a0€`, stage ? t("game.pt.exact.stage", { year: gold.year, stage }) : String(gold.year)) : ""}
      ${sectionsHtml("exactRows", g, k)}</table>
      <p class="muted">${esc([v.census, v.rd, v.padron, v.gdp].filter(Boolean).join(" · "))}</p>
      ${v.oficios ? `<p class="muted">${esc(t("game.pt.exact.oficiosSource", { vintage: v.oficios }))}</p><p class="muted">${esc(data.part.notes.oficios)}</p>` : ""}
      ${y.modelled.food + y.modelled.production + y.modelled.culture + y.modelled.science ? `<p class="muted">${esc(data.part.notes.estimado)}</p>` : ""}
      ${y.science || y.noScience ? `<p class="muted">${esc(data.part.notes.science)}</p>` : ""}
      ${sectionsHtml("exactAfter", g, k)}</details>`;
  }

  // A scenario's city: its residents in the census and Spain's, its share and, when it scores the growth (A447), the
  // same hexes' share in the first census and the last, and where they come from.
  function exactScenarioHtml(g, c, year) {
    const v = data.part.vintage, people = P.territoryYields(data, c.cells, year).people, years = data.part.years;
    const row = (label, value) => `<tr><th scope="row">${esc(label)}</th><td>${esc(value)}</td></tr>`;
    const share = (y) => `${num(P.perMyriad(P.territoryYields(data, c.cells, y).people, data.spainPop(y)), 2, lang)}\u00a0‱`;
    const growth = g.rules.gain1900 ? row(t("game.pt.goal.share", { year: years[0] }), share(years[0])) + row(t("game.pt.goal.share", { year: years.at(-1) }), share(years.at(-1)))
      + row(t("game.pt.part.growth"), `${num(P.STYLES.growth(data, c.cells), 2, lang)}\u00a0‱`) : "";
    return `<details class="pt-exact"><summary>${esc(t("game.pt.exact"))}</summary>
      <table>${row(t("game.pt.exact.census", { year }), int(people))}${row(t("game.pt.exact.spain", { year }), int(data.spainPop(year)))}
      ${row(t("game.pt.part.people"), share(year))}${growth}</table>
      <p class="muted">${esc([v.censos, v.padron].filter(Boolean).join(" · "))}</p>
      <p class="muted">${esc(data.part.notes.derecho)}</p><p class="muted">${esc(data.part.notes.units)}</p>
      <p class="muted">${esc(data.part.notes.spain)}</p></details>`;
  }

  // The goal of a finished scenario game (A353): the exact shares and residents behind its one rounded sentence.
  function objectiveHtml(g) {
    const o = P.objective(g);
    const row = (label, value) => `<tr><th scope="row">${esc(label)}</th><td>${esc(value)}</td></tr>`;
    const share = (x) => `${num(x, 2, lang)}\u00a0‱`;
    return `<details class="pt-exact pt-goal"><summary>${esc(t("game.pt.exact"))}</summary>
      <table>${row(t("game.pt.goal.share", { year: o.first }), share(o.then))}${row(t("game.pt.goal.share", { year: o.last }), share(o.now))}
      ${row(t("game.pt.exact.census", { year: o.first }), int(o.people.then))}${row(t("game.pt.exact.census", { year: o.last }), int(o.people.now))}
      ${row(t("game.pt.exact.spain", { year: o.first }), int(data.spainPop(o.first)))}${row(t("game.pt.exact.spain", { year: o.last }), int(data.spainPop(o.last)))}</table>
      <p class="muted">${esc(t("game.pt.goal.rule"))}</p><p class="muted">${esc(data.part.notes.spain)}</p></details>`;
  }

  function cityHtml(g, k) {
    const c = g.cities[k], year = P.playYear(g);
    const sentences = P.citySentences(g, k, lang);
    const gold = sentences.length && P.goldYear(data, data.provinceOf(c.cell)?.fips, year).value != null ? sentences.pop() : null;
    const canPick = playing() && P.frontier(g, k).length;
    return `<li class="pt-city" style="--pt:${COLORS[k]}">
      <h4><span class="pt-dot" aria-hidden="true"></span>${esc(c.name)} <span class="muted">${esc(t("game.pt.founded", { year: P.yearOf(c.founded, data) }))}</span></h4>
      ${bodyHtml(c.cells, year, { entorno: P.entornoPoints(data, g.held, c.cells), oficios: cityOficios(c.cells), diminish: P.turnParts(data, c.cells, year, g.held, g.rules).diminish })}
      ${sentences.map((s) => `<p>${esc(s)}</p>`).join("")}
      ${gold ? `<p class="pt-gold">${esc(gold)}</p>` : ""}
      ${sectionsHtml("city", g, k)}
      ${canPick ? `<button type="button" class="btn pt-select" data-city="${k}" aria-pressed="${selected === k}">${esc(t(selected === k ? "game.pt.selectDone" : "game.pt.select"))}</button>` : ""}
      ${exactHtml(g, k, year)}</li>`;
  }

  function voicesHtml() {
    if (!voices.length) return "";
    const tag = (v) => [t(`adv.${v.key}.name`), v.trait && t("adv.voice.traitTag", { word: v.trait.word })].filter(Boolean).join(" · ");
    const voice = (v) => `<div class="pt-voice"><p><b>${esc(v.name)}</b> <span class="muted">${esc(tag(v))}</span></p>
        <p>${esc(v.text)}</p>${v.fact ? `<details><summary>${esc(t("adv.voice.more"))}</summary><p class="muted">${esc(v.fact)}</p><p class="muted">${esc(v.data)}</p></details>` : ""}</div>`;
    const cities = [...new Set(voices.map((v) => v.k))]; // by index, the order the cities were founded in
    return `<section class="pt-voices" aria-label="${esc(t("game.pt.voices"))}">
      ${cities.map((k) => { const vs = voices.filter((v) => v.k === k);
        return `<h4>${esc(t("game.pt.voices.title", { name: vs[0].city }))}</h4>${vs.map(voice).join("")}`; }).join("")}</section>`;
  }

  function title(g) {
    const head = shared ? t("game.pt.titleShared")
      : g.mode === "daily" ? t(challenge ? "game.pt.titleChallenge" : "game.pt.titleDaily", { n: g.day, region: regionName(g.region) })
        : t("game.pt.titleFree");
    return sc ? t("game.pt.titleScenario", { head }) : head;
  }

  // A vocation by name (a yield's), or that a territory without yields has none.
  const vocationName = (v) => t(v ? `game.pt.part.${v}` : "game.pt.voc.none");
  // The vocation a hex or a site would leave city k with (null: a new city), when it is not the one it has (E765).
  function vocationHint(g, cells, k = null) {
    if (!g.rules.vocation || sc) return "";
    const v = P.vocationWith(g, cells, k);
    if (k == null) return `<p class="pt-voc-hint">${P.EMOJI.vocation} ${esc(t("game.pt.voc.site", { vocation: vocationName(v) }))}</p>`;
    return v === P.vocationWith(g, [], k) ? "" : `<p class="pt-voc-hint">${P.EMOJI.vocation} ${esc(t("game.pt.voc.flip", { city: g.cities[k].name, vocation: vocationName(v) }))}</p>`;
  }
  // The cities' vocations (E765): a chip per city, what they add (or would, as the game stands) and what a vocation is.
  function vocationHtml(g, s) {
    const v = s.vocation;
    if (!v || !g.cities.length) return "";
    const chips = v.list.map((x, k) => `<span class="pt-chip pt-voc-chip" style="--pt:${COLORS[k]}"><span class="pt-dot" aria-hidden="true"></span>${esc(g.cities[k].name)}
      <b>${x ? P.EMOJI[x] : ""} ${esc(vocationName(x))}</b></span>`).join("");
    return `<section class="pt-voc"><h4>${P.EMOJI.vocation} ${esc(t("game.pt.part.vocation"))}</h4><div class="pt-chips">${chips}</div>
      <p>${esc(P.vocationSentence(g, v, lang))}</p>
      <p class="muted">${esc(g.region != null ? t("game.pt.voc.what", { region: regionName(g.region) }) : t("game.pt.voc.whatFree"))}${g.over ? "" : ` ${esc(t("game.pt.voc.when"))}`}</p></section>`;
  }

  function scoreHtml(g, s) {
    // One part that scores is the total itself; the vocations belong to no city and get a row of their own.
    const all = P.partsOf(g.data, g.rules).filter((p) => p !== "vocation"), parts = all.length > 1 ? all : [];
    const head = `<tr><th scope="col">${esc(t("game.pt.city"))}</th>${parts.map((p) => `<th scope="col" title="${esc(t(`game.pt.part.${p}`))}">${P.EMOJI[p]}</th>`).join("")}<th scope="col">${esc(t("game.pt.total"))}</th></tr>`;
    const figure = (x) => int(Math.round(x)).replace("-", "\u2212"); // a part below zero (the diminishing returns) with the minus sign
    const row = (name, pp, total) => `<tr><th scope="row">${esc(name)}</th>${parts.map((p) => `<td>${figure(pp[p])}</td>`).join("")}<td><b>${figure(total)}</b></td></tr>`;
    // In its own box, which scrolls sideways when the parts do not fit the panel (a phone, a big city's figures).
    const bonus = Math.round(s.parts.vocation) ? `<tr class="pt-score-voc"><th scope="row">${P.EMOJI.vocation} ${esc(t("game.pt.part.vocation"))}</th>
      <td colspan="${parts.length}"></td><td><b>+${figure(s.parts.vocation)}</b></td></tr>` : "";
    return `<div class="pt-score-box"><table class="pt-score"><thead>${head}</thead><tbody>${s.cities.map((c) => row(c.name, c.parts, c.total)).join("")}
      ${bonus}${s.cities.length > 1 ? row(t("game.pt.total"), s.parts, s.total) : ""}</tbody></table></div>`;
  }

  // The hand-over fold, closed, once the player has founded a city and while the game is under way.
  function governHtml(g) {
    if (!playing() || P.governError(g)) return "";
    return `<details class="pt-gov"><summary>${esc(t("game.pt.gov.title"))}</summary><p class="muted">${esc(t("game.pt.gov.intro"))}</p>
      <ul>${ADVISORS.map((key) => `<li><button type="button" class="btn pt-govern" data-advisor="${key}">${esc(t(`adv.${key}.name`))}</button>
        <span>${esc(P.styleSentence(key, g.rules))}</span></li>`).join("")}</ul></details>`;
  }

  // The advisors' own games beside a finished one (E513): a list that fits a phone, then one sentence per advisor.
  function advisorsHtml(g) {
    const games = advisorGames(g);
    if (!games.length) return "";
    const [summary, ...lines] = P.comparisonSentences(g, lang), on = games.find((a) => a.key === ghostKey);
    return `<section class="pt-advs"><h4>${esc(t("game.pt.adv.title"))}</h4>
      ${g.mode === "free" ? `<p class="muted">${esc(t("game.pt.adv.region", { region: regionName(P.advisorRegion(g)) }))}</p>` : ""}
      <p><b>${esc(summary)}</b></p>
      <ul>${games.map((a, i) => `<li><p><b>${esc(t(`adv.${a.key}.name`))}</b> · ${int(a.score.total)} ${esc(t("game.pt.points"))}
          ${a.victory ? `<span class="pt-victory">${esc(t("game.pt.victory"))}</span>` : ""}</p>
        <p class="muted">${esc(a.game.cities.map((c) => c.name).join(" · "))}</p><p>${esc(lines[i])}</p>
        <button type="button" class="adv-mini pt-ghost" data-advisor="${a.key}" aria-pressed="${a.key === ghostKey}">${esc(t(a.key === ghostKey ? "game.pt.adv.hide" : "game.pt.adv.show"))}</button></li>`).join("")}</ul>
      ${on ? `<p class="pt-rival">${esc(t("game.pt.adv.ghost", { name: t(`adv.${on.key}.name`) }))}</p>` : ""}
      <p class="muted">${esc(t("game.pt.adv.rule"))}</p></section>`;
  }

  // One character speaks at the end when more than half of the growth was of one kind (E517). Their files load once;
  // the panel is drawn again when they arrive.
  function endSayHtml(g) {
    const style = !sc && growthStyle(g); // the characters speak of today's yields
    if (!style) return "";
    if (ending?.g !== g) {
      ending = { g, speaker: null };
      voiceDocs()[1].then((docs) => {
        if (ending?.g !== g) return;
        ending.speaker = endSpeaker(style, docs, g.mode === "daily" ? g.day : P.encode(g));
        if (ending.speaker) render();
      });
      return "";
    }
    const sp = ending.speaker;
    return sp ? `<p class="pt-say">${esc(t("game.said", { name: shortName(sp.character), text: t(`game.pt.say.${style}`) }))}</p>` : "";
  }

  function endHtml(g) {
    const s = P.score(g), v = P.heritageVictory(g), wonders = P.wondersIn(data, P.territory(g));
    const st = { ...P.NO_STATS, ...loadSaved().stats };
    const rv = shownRival(g);
    const text = shared ? "" : shareText(g, s); // a shared game shows no share text (nor its advisors, E513)
    return `<section class="pt-end">
      <p class="pt-total"><b>${int(s.total)}</b> ${esc(t("game.pt.points"))}</p>
      ${notaHtml(g, s)}
      ${v.won ? `<p class="pt-victory">${esc(t("game.pt.victory"))} · ${esc(v.classes.map((c) => t(`game.pt.class.${c}`)).join(" · "))}</p>` : ""}
      <p>${esc(P.verdict(g, !!shared, lang))}</p>
      ${sc ? objectiveHtml(g) : ""}
      ${g.governor ? `<p>${esc(t("game.pt.gov.done", { name: t(`adv.${g.governor}.name`), year: P.yearOf(g.governedAt, data) }))}</p>` : ""}
      ${endSayHtml(g)}
      ${scoreHtml(g, s)}
      ${vocationHtml(g, s)}
      ${wonders.length ? `<p class="muted">${esc(t(shared ? "game.pt.shared.wondersHeld" : "game.pt.wondersHeld"))}: ${esc(wonders.map((wd) => wd.name).join(" · "))}</p>` : ""}
      ${rv ? `<p class="pt-rival">${esc(rivalText(s, rv))}</p>` : ""}
      ${advisorsHtml(g)}
      ${counts() ? `<p class="muted">${esc(t(st.governed ? "game.pt.statsGov" : "game.pt.stats", st))}</p>` : ""}
      ${shared ? `<button type="button" class="btn pt-own">${esc(t("game.pt.playOwn"))}</button>` : `
      <pre class="gm-share">${esc(text)}</pre>
      <div class="gm-buttons"><button type="button" class="btn pt-copy">${esc(t("game.copy"))}</button>
        ${typeof navigator.share === "function" ? `<button type="button" class="btn pt-native">${esc(t("game.share"))}</button>` : ""}
        <button type="button" class="btn pt-image">${esc(t("game.image"))}</button></div>
      ${g.mode === "free" ? `<button type="button" class="btn pt-new">${esc(t("game.pt.newFree"))}</button>` : ""}`}
      ${g.mode === "daily" && !shared ? footer("partida", "game.pt.next") : ""}</section>`;
  }

  // The mark against the best game the search found (A209): one rounded figure, then a fold with that game's table,
  // the exact figures, how it was found and a button that draws it on the map.
  // Today's community before today's game is over shows no places of the reference (N.hidesPlaces).
  function notaHtml(g, s) {
    const bench = N.benchmark(data, g);
    if (!bench) return "";
    const sentence = N.notaSentence(g, bench, lang, !!shared), region = g.region && regionName(g.region), places = showsPlaces(g);
    const row = (label, value) => `<tr><th scope="row">${esc(label)}</th><td>${esc(value)}</td></tr>`;
    return `${sentence ? `<p class="pt-nota">${esc(sentence)}</p>` : ""}
      <details class="pt-nota-fold"${benchOpen ? " open" : ""}><summary>${esc(t("game.pt.nota.fold"))}</summary>
        ${places ? scoreHtml(bench.game, P.score(bench.game)) : `<p class="muted">${esc(t("game.pt.nota.later"))}</p>`}
        <table class="pt-nota-exact">${row(t("game.pt.nota.yours"), int(s.total))}${row(t("game.pt.nota.best"), int(bench.total))}
          ${row(t("game.pt.nota.ratio"), exactShare(N.rating(s.total, bench)))}</table>
        <p class="muted">${esc(region ? t("game.pt.nota.how", { region }) : t("game.pt.nota.howFree"))}</p>
        ${region ? `<p class="muted">${esc(t("game.pt.nota.again", { region }))}</p>` : ""}
        ${places ? `<button type="button" class="btn pt-bench" aria-pressed="${benchOn}">${esc(t(benchOn ? "game.pt.nota.hide" : "game.pt.nota.show"))}</button>` : ""}
      </details>`;
  }
  // One decimal, three below N.UNDER, so a game with a few points does not read «0,0 %».
  const exactShare = (r) => pct(r, r > 0 && r < N.UNDER ? 3 : 1);
  const showsPlaces = (g) => !N.hidesPlaces(g, day, games.daily.over);
  const benchGame = (g) => N.benchmark(data, g)?.game ?? null;
  const hatched = (g) => ghost(g) || N.hatched(data, g, { benchOn, places: showsPlaces(g), rival: shownRival(g) });

  // The reference on the map or off it; on, the view frames both games.
  function toggleBench(g) {
    benchOn = !benchOn;
    if (benchOn) ghostKey = null; // one hatched game at a time
    changed();
    render();
    if (benchOn) frame({ cells: withOther(g) });
    el?.querySelector(".pt-bench")?.focus();
  }

  const notaLine = (g) => N.notaShare(g, N.benchmark(data, g), lang);
  // The mark's line and the sections' go before the link.
  const shareText = (g, s) => P.shareText(g, s, shareUrl("partida", { [`partida${sc || ""}`]: P.encode(g) }),
    [notaLine(g), ...sections.map((x) => x.shareLine?.(g))].filter(Boolean));

  // The passed game beside one's own: who governed it, if an advisor did, and that it is off the map while an
  // advisor's game is hatched in its place.
  function rivalText(s, rv) {
    const gov = rv.game.governor, nums = { mine: int(s.total), theirs: int(rv.score.total) };
    const head = gov ? t("game.pt.rivalGov", { ...nums, name: t(`adv.${gov}.name`), year: P.yearOf(rv.game.governedAt, data) }) : t("game.pt.rival", nums);
    return ghostKey ? `${head} ${t("game.pt.rivalHidden")}` : head;
  }

  function render(into = el) {
    el = into;
    if (!el) return;
    const g = game(), year = P.playYear(g);
    const modes = shared ? "" : `<fieldset class="pt-modes"><legend class="sr-only">${esc(t("game.pt.modes"))}</legend>
      ${["daily", "free"].map((m) => `<label><input type="radio" name="pt-mode" value="${m}"${(challenge ? "daily" : mode) === m ? " checked" : ""}> ${esc(t(`game.pt.mode.${m}`))}</label>`).join("")}</fieldset>`;
    const turn = g.over ? "" : `<div class="pt-turn"><p><b>${esc(t("game.pt.turn", { n: g.turn + 1, max: P.TURNS }))}</b> · ${year}
        ${g.cities.length < P.CITIES ? `· <span class="muted">${esc(t(g.turn === P.TURNS - 1 ? "game.pt.leftLast" : "game.pt.left", { n: P.CITIES - g.cities.length }))}</span>` : ""}</p>
      <div class="pt-turn-btns">${shared || P.scoutTurnError(g) || !reachable().size ? "" : `<button type="button" class="btn pt-explore" aria-pressed="${exploring}"
        title="${esc(t(P.scoutFree(g) ? "game.pt.exploreTitleFree" : "game.pt.exploreTitle"))}">${esc(t(exploring ? "game.pt.exploreCancel" : "game.pt.explore"))}</button>`}
      <button type="button" class="btn pt-end-turn">${esc(t(g.turn === P.TURNS - 1 ? "game.pt.lastTurn" : "game.pt.endTurn"))}</button></div></div>`;
    // The hexes taken (and the explorer's trips), the trades gained or lost and, after those of the same turn, each
    // section's lines (the recipes made).
    const taken = [...g.log.map((e) => ({ turn: e.turn, text: P.logLine(g, e, lang) })), ...P.oficiosLog(g)].sort((a, b) => a.turn - b.turn);
    const lines = sections.reduce((ls, x) => (x.log ? x.log(g, ls) : ls), taken);
    const log = lines.length ? `<details class="pt-log"${g.over ? "" : " open"}><summary>${esc(t("game.pt.log"))}</summary><ol>${lines.reverse().slice(0, g.over ? undefined : 9)
      .map((e) => `<li><span class="muted">${P.yearOf(e.turn, data)}</span> ${esc(e.text)}</li>`).join("")}</ol></details>` : "";
    // «Jugar en 1900» from today's game, «Volver a la partida de hoy» from the scenario (A353).
    const switcher = toScenario ? `<p class="pt-scenario"><button type="button" class="btn pt-switch">${esc(t(sc ? "game.pt.scenario.back" : "game.pt.scenario.play"))}</button>
      ${sc ? "" : `<span class="muted">${esc(t("game.pt.scenario.what"))}</span>`}</p>` : "";
    el.innerHTML = `<div class="pt">
      <h3 class="gm-sub">${esc(title(g))}</h3>
      ${switcher}
      ${notice ? `<p class="pt-notice" role="status">${esc(notice)}</p>` : ""}
      ${modes}
      ${g.cities.length || g.turn ? "" : `<p class="gm-rules muted">${esc(t(`game.pt.rules.${g.mode}${touchFirst() ? "Touch" : ""}`, { region: regionName(g.region) }))}</p>`}
      ${sc && !g.cities.length && !g.turn ? `<p class="gm-rules muted">${esc(t("game.pt.rules.scenario"))}</p>` : ""}
      ${turn}
      ${g.over ? "" : vocationHtml(g, P.score(g))}
      ${governHtml(g)}
      ${g.over ? endHtml(g) : ""}
      <div class="pt-preview" aria-live="polite">${previewHtml()}</div>
      ${voicesHtml()}
      ${g.cities.length ? `<ol class="pt-cities">${g.cities.map((_, k) => cityHtml(g, k)).join("")}</ol>` : ""}
      ${sectionsHtml("html", g)}
      ${log}
      ${hatched(g) && hatched(g) === benchGame(g) ? `<p class="pt-legend pt-bench-legend">${esc(t("game.pt.nota.legend"))}</p>` : ""}
      <p class="pt-legend muted">${esc(t(sc ? "game.pt.legend1900" : "game.pt.legend", { first: data.part.years[0], last: data.part.years.at(-1) }))}</p>
      <details class="pt-rules"><summary>${esc(t("game.pt.rules"))}</summary>${sc ? scenarioRulesHtml() : `
        ${["found", "grow", "explore", "score", "entorno", ...(data.part.oficios ? ["oficios"] : []), ...(g.rules.saturate ? ["diminish"] : []), ...(g.rules.vocation ? ["vocation"] : []), "victory", ...(data.best ? ["nota"] : [])]
          .map((k) => `<p>${esc(t(`game.pt.rule.${k}`, RULE_VARS[k]?.() ?? P.entornoRuleVars(data, lang)))}</p>`).join("")}
        ${g.region != null && g.rules.regionVictory ? `<p>${esc(P.victoryNeedSentence(g, regionName(g.region), lang))}</p>` : ""}
        ${sectionsHtml("rulesHtml")}
        <p class="muted">${esc(data.part.notes.census)}</p><p class="muted">${esc(data.part.notes.gold)}</p>`}</details></div>`;
    wire(g);
  }

  // The scenario's rules (A353): its turns, its score, its goal and why the rest is off.
  function scenarioRulesHtml() {
    const years = data.part.years, span = { first: years[0], last: years.at(-1) };
    return `<p>${esc(t("game.pt.rule1900.found"))}</p><p>${esc(t("game.pt.rule.explore"))}</p>
      <p>${esc(t("game.pt.rule1900.turns", { first: years[0], last: years.at(-1), n: years.length }))}</p>
      <p>${esc(t("game.pt.rule1900.grow", span))}</p><p>${esc(t("game.pt.rule1900.score", span))}</p><p>${esc(t("game.pt.rule1900.goal", span))}</p>
      <p class="muted">${esc(data.part.notes.off)}</p><p class="muted">${esc(data.part.notes.derecho)}</p><p class="muted">${esc(data.part.notes.units)}</p>
      <p class="muted">${esc(data.part.notes.spain)}</p>`;
  }

  function wireLensButtons(root) {
    root?.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
  }

  function wire(g) {
    wireLensButtons(el);
    const sw = el.querySelector(".pt-switch");
    if (sw) sw.onclick = () => toScenario(!sc);
    for (const s of sections) s.wire?.(el, () => render());
    el.querySelector(".pt-modes")?.addEventListener("change", (e) => setMode(e.target.value));
    const end = el.querySelector(".pt-end-turn");
    if (end) end.onclick = endTurn;
    const scoutBtn = el.querySelector(".pt-explore");
    if (scoutBtn) scoutBtn.onclick = () => {
      setExploring(!exploring);
      el.querySelector(".pt-explore")?.focus();
    };
    el.querySelectorAll(".pt-govern").forEach((b) => (b.onclick = () => govern(b.dataset.advisor)));
    el.querySelectorAll(".pt-ghost").forEach((b) => (b.onclick = () => toggleGhost(b.dataset.advisor)));
    el.querySelectorAll(".pt-select").forEach((b) => (b.onclick = () => {
      const k = Number(b.dataset.city);
      select(selected === k ? -1 : k);
      el.querySelector(`.pt-select[data-city="${k}"]`)?.focus();
    }));
    const s = g.over && P.score(g);
    const copy = el.querySelector(".pt-copy");
    if (copy) copy.onclick = async () => app.ui.toast(t((await copyText(shareText(g, s))) ? "game.copied" : "game.copyFailed"));
    const native = el.querySelector(".pt-native");
    if (native) native.onclick = () => navigator.share({ text: shareText(g, s) }).catch(() => {});
    const image = el.querySelector(".pt-image");
    if (image) image.onclick = () => downloadImage(image, g, s);
    const own = el.querySelector(".pt-own");
    if (own) own.onclick = () => playFree(P.freeGame(data, games.free));
    const fresh = el.querySelector(".pt-new");
    if (fresh) fresh.onclick = () => playFree(P.newGame(data, "free"));
    const bench = el.querySelector(".pt-bench");
    if (bench) bench.onclick = () => toggleBench(g);
    el.querySelector(".pt-nota-fold")?.addEventListener("toggle", (e) => (benchOpen = e.target.open));
  }

  // Draw advisor `key`'s game hatched on the map, or take it off; its territories come into view.
  function toggleGhost(key) {
    const g = game();
    ghostKey = ghostKey === key ? null : key;
    if (ghostKey) benchOn = false; // one hatched game at a time
    const gh = ghost(g);
    if (ghostKey && gh) frame({ cells: new Set([...P.territory(g), ...P.territory(gh)]) });
    changed();
    render();
    el?.querySelector(`.pt-ghost[data-advisor="${key}"]`)?.focus();
  }

  async function downloadImage(button, g, s) {
    if (button.disabled) return;
    button.disabled = true;
    await new Promise((r) => setTimeout(r, 30));
    let ok = false;
    try {
      ok = await downloadCanvas(partidaCard(g, s, data.w, regionName(g.region), notaLine(g) || ""), t(sc ? "game.pt.imageName1900" : "game.pt.imageName", { product: country().product }));
    } catch (err) {
      console.warn(err);
    }
    button.disabled = false;
    if (!ok) app.ui.toast(t("share.failed"));
  }

  // Mode `m` on its own game: no challenge, selection, preview, advisors' lines or notice; a game passed for
  // another day goes too.
  function toMode(m) {
    challenge = null;
    mode = m;
    if (m !== "daily" || rival?.game.day !== day) rival = null;
    selected = preview = pending = -1;
    exploring = false;
    ghostKey = null;
    voices = [];
    notice = "";
    benchOn = benchOpen = false;
  }

  // The free mode with game `g` (the one under way or a new one), kept as the free game.
  function playFree(g) {
    shared = null;
    games.free = g;
    toMode("free");
    persist();
    enter();
  }

  function setMode(m) {
    if (m !== "daily" && m !== "free") return;
    toMode(m);
    save({ mode });
    enter();
  }

  /** A code from a link (#juego=partida&partida=<code>). */
  function open(code) {
    const r = P.decode(data, code);
    // A daily game of a day still to come is refused: its community, and the reference the end shows, are not out yet.
    const future = r.game?.mode === "daily" && r.game.day > day;
    if (r.error || future) {
      notice = future ? t("game.pt.code.future", { n: r.game.day }) : t(`game.pt.code.${r.error}`);
      render();
      return;
    }
    notice = r.warning ? t(`game.pt.code.${r.warning}`) : "";
    const g = r.game;
    if (g.mode === "free") {
      shared = g;
    } else {
      shared = null;
      rival = { game: g, score: P.score(g) };
      if (g.day !== day) {
        challenge = P.newGame(data, "daily", g.day);
        notice ||= t("game.pt.code.challenge", { n: g.day });
      } else {
        mode = "daily";
        challenge = null;
        if (!games.daily.over) notice ||= t(sc ? "game.pt.code.today1900" : "game.pt.code.today");
      }
    }
    selected = preview = pending = -1;
    exploring = false;
    benchOn = benchOpen = false;
    ghostKey = null;
    framed = null;
    enter();
  }

  /** The tab is shown (in `into`, or where it was): the overlay, the day's community, the panel. */
  function enter(into = el) {
    el = into;
    moved++; // the game shown may be another one (a mode, a link)
    offOverlay ||= app.registerOverlay(overlay);
    offHint ||= setClickHint(clickHint);
    highlight();
    changed();
    render();
    if (el) frameGame();
  }

  return {
    render, click, hover, open, enter,
    id: data.id, // the data its codes are made on
    /** The tab is left or the game closed: the overlay and the highlight go. */
    leave() {
      el = null;
      pending = preview = -1;
      exploring = false;
      framed = null;
      offOverlay?.();
      offHint?.();
      offOverlay = offHint = null;
      dropMark(app, mark);
    },
  };
}
