// «Tres ciudades» / "Three cities", without the DOM: the game's view of the data, its rules, the score, the game code
// and every sentence the tab shows. partidaPanel.js draws it; tests/test_partida_js.py runs it in node on Spain's data
// (DECISIONS A130-A134, A200, E373-E382, E500-E502).
//
// Three foundations over ten turns, the Padrón of 1 January 2016 to 2025. A city is its founding hex and its land
// neighbours (radius 1); at every turn's end each city takes one hex of its frontier, the one the player picked or the
// one with the most patrimonio (BIC + museums + castles + fiestas). A city scores from the turn it is founded, so a
// later founding always scores less (E373): the choices are where the cities go and where they grow. Each turn
// scores, for every city, its Food,
// Production, Science and Culture (census 2024, R&D 2025: partida.json) and its residents of the turn's year, each in
// ‱ of Spain's, and its entorno: ENTORNO_PCT % more of each hex's yields for each of a river of the map, the sea and a
// wonder of the player's beside it (a game rule, E504; worked out here from world.json, never written into a yield). In the daily game the three cities go in the community of the day, drawn from the 17 with the hex
// game's day number, generator and seed (puzzle.js); in the free game anywhere on land.
//
// What the tab's figures may show is what the player knows (E500): the territory, its frontier, what the explorer saw,
// and everything once the game is over. Elsewhere a hex shows only its terrain. Sending the explorer uses up the turn.
//
// Only moves travel in a game code, so the score is always worked out again here, on the data the browser has.
import { t } from "../../i18n.js";
import { approx, num } from "../../approx.js";
import { terrainOf as worldTerrain } from "../../world.js";
import { dailyCell, shuffled } from "./puzzle.js";
import { ON_KM, RIVER_KM, riverReach, touchesSea } from "./shore.js";

export const VERSION = "P2"; // the code's format and rules (A131, A200, A205)
// Earlier rules with the same moves, played again under today's; P1 has no explorer, so it refuses an `x` move.
export const LEGACY = Object.freeze(["P1"]);
export const REACH = 2; // the explorer goes this many steps from the territory at most (E500)
export const TURNS = 10;
export const FIRST_YEAR = 2016;
export const CITIES = 3;
export const YIELDS = Object.freeze(["food", "production", "science", "culture"]);
// The entorno (E504, a game rule): each of these next to a hex adds ENTORNO_PCT % of its yields, apart from them.
export const ENTORNO_PCT = 10;
export const ENTORNO = Object.freeze(["river", "coast", "wonder"]);
export const PARTS = Object.freeze([...YIELDS, "people", "entorno"]); // what a turn scores
export const PATRIMONIO = Object.freeze(["heritage", "museums", "castles", "fiestas"]);
// City 1, 2, 3 on the map and the card; none is the highlight's gold (#ffe08a) that outlines the day's community.
export const COLORS = Object.freeze(["#b98cff", "#5ec2e6", "#e2766c"]);
export const EMOJI = Object.freeze({ food: "🌾", production: "⚙️", science: "🔬", culture: "🎭", people: "👥", entorno: "🏞️" }); // as nation.json's yields
export const CLASSES = Object.freeze(["world_heritage", "national_park", "great_university", "cathedral"]);
export const VICTORY_CLASSES = 3; // the Heritage victory: wonders of this many of the CLASSES (E380, a convention)
// The 17 autonomous communities (INE codes, pipeline/sources/es/provinces.py); Ceuta (18) and Melilla (19) have one land
// hex each, too little for three cities.
export const REGIONS = Object.freeze(["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "13", "14", "15", "16", "17"]);
const ORDER = shuffled(REGIONS);
const CELL_DIGITS = 3; // a cell in base 36: 46,656 values, more than the grid's cells
const LETTER = "abc"; // a border pick of city 1, 2, 3
// The lenses whose names say why a hex joined a city, in this order (the BIC lens has counts, no names).
const NAMED = ["castles", "museums", "fiestas"];
// Every lens the game reads (the patrimonio, the names, a city's resources): loadPartida gets their values first, as
// some keep them in a file of their own (DECISIONS A178). A test plays through a map that records the lenses asked for.
export const LENS_IDS = Object.freeze([...new Set([...PATRIMONIO, ...NAMED, "crops", "food", "renewables_mw"])]);

/** The community of puzzle `day`: the same day number, generator and seed as «Adivina el hexágono», over REGIONS. */
export const dailyRegion = (day) => dailyCell(REGIONS, day, ORDER);

export const yearOf = (turn) => FIRST_YEAR + turn;
/** The year being played: the turn's, or the last once the game is over. */
export const playYear = (game) => yearOf(Math.min(game.turn, TURNS - 1));

/**
 * The game's view of the data. part: partida.json; people: habitantes.json's people; lenses: Map id → lens (the
 * patrimonio lenses and those the city card names); wonders: wonders.json's list; resources: resources.json; states:
 * states.json (the province's fips and community per world state); nation: nation.json's yields.
 */
export function partidaData({ w, part, people, lenses, wonders = [], resources = null, states, nation }) {
  const { grid, raw } = w;
  const idx = new Int32Array(grid.size).fill(-1);
  part.cells.forEach((c, k) => (idx[c] = k));
  const lens = (id) => lenses.get(id) || null;
  const value = (id, c) => lens(id)?.values?.[c] || 0;
  const wondersAt = new Map(); // cell → its wonders, in wonders.json's order
  for (const wd of wonders) {
    for (const c of new Set([wd.cell, ...(wd.cells || [])])) if (c != null) (wondersAt.get(c) || wondersAt.set(c, []).get(c)).push(wd);
  }
  const rank = new Map(wonders.map((wd, k) => [wd, k]));
  const itemsAt = new Map();
  for (const it of resources?.items || []) (itemsAt.get(it.cell) || itemsAt.set(it.cell, []).get(it.cell)).push(it);
  const types = new Map((resources?.types || []).map((x) => [x.id, x]));
  const nameOf = (c) => raw.counties[raw.county[c]]?.name || raw.states[raw.owner[c]]?.name || "";
  const isLand = (c) => Number.isInteger(c) && c >= 0 && c < grid.size && raw.owner[c] >= 0 && idx[c] >= 0;
  const great = riverReach(raw, grid, isLand, { minKm: RIVER_KM }), every = riverReach(raw, grid, isLand);
  const on = (r) => (r && r.km <= ON_KM ? r.name : null);
  // The great river the puzzle names when one is within ON_KM, else the nearest of every river the map draws.
  const riverAt = (c) => on(great(c)) ?? on(every(c));
  let rivers = null;
  return {
    w, grid, part, people, nation, lens, wondersAt, itemsAt, types, id: part.id,
    wonderRank: (wd) => rank.get(wd),
    isLand,
    /** The river of the map whose line passes within ON_KM of the hex's centre, by name, or null. */
    riverAt,
    /** Every river some land hex is by (riverAt), in alphabetical order. */
    riverNames: () => (rivers ||= [...new Set(part.cells.map(riverAt).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"))),
    /** Whether the hex has the sea beside it. */
    coastAt: (c) => touchesSea(grid, w.water, c),
    index: (c) => idx[c],
    yieldOf: (key, c) => part.yields[key][idx[c]],
    modelledOf: (key, c) => part.modelled[key][idx[c]],
    popOf: (c, year) => (year === part.years.at(-1) ? people[c] || 0 : part.pop[String(year)]?.[idx[c]] ?? 0),
    spainPop: (year) => part.spain_pop[String(year)],
    patrimonio: (c) => PATRIMONIO.reduce((s, id) => s + value(id, c), 0),
    value,
    nameOf,
    // A city founded on the hex of one of the map's cities takes its name (Granada's hex is in Vegas del Genil).
    cityNameOf: (c) => w.cityByCell?.get(c)?.name || nameOf(c),
    stateOf: (c) => raw.owner[c],
    provinceOf: (c) => states[raw.owner[c]],
    regionOf: (c) => states[raw.owner[c]]?.community?.code ?? null,
  };
}

// --- the state of a game ------------------------------------------------------------------------------------------

/** A new game: mode "daily" (with its day, and the day's community) or "free". */
export function newGame(data, mode = "free", day = null) {
  return {
    data, mode, day: mode === "daily" ? day : null, region: mode === "daily" ? dailyRegion(day) : null,
    turn: 0, cities: [], held: new Map(), picks: [], moves: Array.from({ length: TURNS }, () => []),
    log: [], points: [], over: false, seen: new Set(), // seen: the hexes the explorer revealed
  };
}

/** The cell and its land neighbours that no own city holds: a new city's territory (radius 1, 7 hexes at most). */
export function ring(game, cell) {
  const { data } = game, out = [cell];
  for (let d = 0; d < 6; d++) {
    const j = data.grid.neighbour(cell, d);
    if (data.isLand(j) && !game.held.has(j)) out.push(j);
  }
  return out;
}

/** The land hexes next to city k's territory that no own city holds, in cell order. */
export function frontier(game, k) {
  const { data } = game, out = new Set();
  for (const c of game.cities[k]?.cells || []) {
    for (let d = 0; d < 6; d++) {
      const j = data.grid.neighbour(c, d);
      if (data.isLand(j) && !game.held.has(j)) out.add(j);
    }
  }
  return [...out].sort((a, b) => a - b);
}

/** The hex a city takes when the player picks none: the most patrimonio, then the most residents in the turn's year,
 *  then the lower cell (E377). -1 when the city is enclosed. */
export function defaultPick(game, k, taken = new Set()) {
  const { data } = game, year = playYear(game);
  let best = -1, key = null;
  for (const c of frontier(game, k)) {
    if (taken.has(c)) continue;
    const ck = [data.patrimonio(c), data.popOf(c, year)];
    if (best < 0 || ck[0] > key[0] || (ck[0] === key[0] && ck[1] > key[1])) [best, key] = [c, ck];
  }
  return best;
}

/** Why a hex can be a city's founding hex now (null when it can). */
export function foundError(game, cell) {
  const { data } = game;
  if (game.over) return "over";
  if (exploredThisTurn(game)) return "explored";
  if (game.cities.length >= CITIES) return "noMore";
  if (!data.isLand(cell)) return "notLand";
  if (game.held.has(cell)) return "own";
  if (game.mode === "daily" && data.regionOf(cell) !== game.region) return "outside";
  return null;
}

/** Found a city on `cell`. A border pick of this turn that the new territory takes is dropped. → error key or null. */
export function found(game, cell) {
  const err = foundError(game, cell);
  if (err) return err;
  const cells = ring(game, cell), k = game.cities.length;
  game.cities.push({ cell, name: game.data.cityNameOf(cell), founded: game.turn, cells, start: cells.length });
  for (const c of cells) game.held.set(c, k);
  game.picks.forEach((p, j) => {
    if (p != null && game.held.has(p)) dropPick(game, j);
  });
  game.moves[game.turn].push(`f${cellCode(cell)}`);
  return null;
}

function dropPick(game, k) {
  game.picks[k] = null;
  game.moves[game.turn] = game.moves[game.turn].filter((m) => m[0] !== LETTER[k]);
}

/** City k takes `cell` at the end of this turn instead of its default; picking the same hex again drops the pick. */
export function pick(game, k, cell) {
  if (game.over) return "over";
  if (exploredThisTurn(game)) return "explored";
  if (!game.cities[k]) return "noCity";
  if (game.picks[k] === cell) {
    dropPick(game, k);
    return null;
  }
  if (!frontier(game, k).includes(cell)) return "notFrontier";
  if (game.picks.some((p, j) => j !== k && p === cell)) return "picked";
  dropPick(game, k);
  game.picks[k] = cell;
  game.moves[game.turn].push(`${LETTER[k]}${cellCode(cell)}`);
  return null;
}

/** The hex each city takes at the end of this turn, in founding order: the picks first, then the defaults among what
 *  is left. [{k, cell, picked}] (cell -1: an enclosed city). */
export function growth(game) {
  const taken = new Set(game.picks.filter((p) => p != null));
  const out = game.cities.map((_, k) => ({ k, cell: game.picks[k] ?? -1, picked: game.picks[k] != null }));
  for (const g of out) {
    if (g.picked) continue;
    g.cell = defaultPick(game, g.k, taken);
    if (g.cell >= 0) taken.add(g.cell);
  }
  return out;
}

// --- what the player knows and the explorer (E500) -------------------------------------------------------------------

/** The explorer's trips, in order: the log entries {turn, cell, scout: true}. */
export const scouts = (game) => game.log.filter((e) => e.scout);
export const exploredThisTurn = (game) => game.log.some((e) => e.scout && e.turn === game.turn);
const landAround = (data, c) => [0, 1, 2, 3, 4, 5].map((d) => data.grid.neighbour(c, d)).filter((j) => data.isLand(j));
/** What the explorer sees from `cell`: the hex and its land neighbours. */
export const revealed = (data, cell) => [cell, ...landAround(data, cell)];

/** Whether the tab may show a hex's figures: the game is over, the hex is the player's or on a city's frontier (a land
 *  hex next to the territory), or the explorer saw it. */
export function isKnown(game, c) {
  if (game.over || game.held.has(c) || game.seen.has(c)) return true;
  return game.data.isLand(c) && landAround(game.data, c).some((j) => game.held.has(j));
}

/** Whether every hex a city founded on `cell` would start with is known: its preview shows figures only then. */
export const siteKnown = (game, cell) => ring(game, cell).every((c) => isKnown(game, c));

/** Where the explorer can go, in cell order: the land hexes at most REACH steps from the territory that are not known.
 *  Before the first city, every hex where it could be founded (the community of the day, or all of Spain). */
export function reach(game) {
  const { data } = game;
  if (!game.cities.length) {
    return data.part.cells.filter((c) => (game.mode !== "daily" || data.regionOf(c) === game.region) && !isKnown(game, c));
  }
  return [...withinReach(data, game.held.keys())].filter((c) => data.isLand(c) && !isKnown(game, c)).sort((a, b) => a - b);
}

// The cells at most REACH steps from `cells` (any hex, `cells` included), as a Set.
function withinReach(data, cells) {
  const near = new Set(cells);
  let edge = [...near];
  for (let s = 0; s < REACH; s++) {
    const next = [];
    for (const c of edge) {
      for (let d = 0; d < 6; d++) {
        const j = data.grid.neighbour(c, d);
        if (j < 0 || near.has(j)) continue;
        near.add(j);
        next.push(j);
      }
    }
    edge = next;
  }
  return near;
}

/** Why the explorer cannot go out this turn, wherever (null when it can): the turn bar shows its button only then. */
export function scoutTurnError(game) {
  if (game.over) return "over";
  if (game.turn === TURNS - 1) return "last"; // nothing seen could still be used
  if (game.moves[game.turn].some((m) => m[0] === "f")) return "foundedThisTurn";
  return exploredThisTurn(game) ? "explored" : null;
}

/** Why the explorer cannot go to `cell` now (null when it can). */
export function exploreError(game, cell) {
  const { data } = game;
  const turnErr = scoutTurnError(game);
  if (turnErr) return turnErr;
  if (!data.isLand(cell)) return "notLand";
  if (!game.cities.length && game.mode === "daily" && data.regionOf(cell) !== game.region) return "exploreOutside";
  if (isKnown(game, cell)) return "known"; // the territory, its frontier or a hex seen already
  return reach(game).includes(cell) ? null : "reach";
}

/** The hexes the explorer saw near city k, beyond its frontier: seen, not held, not on k's frontier and at most REACH
 *  steps from k's territory, in cell order. With k selected they carry their points, fainter (E502). */
export function seenBeyond(game, k) {
  const cells = game.cities[k]?.cells;
  if (!cells || !game.seen.size) return [];
  const front = new Set(frontier(game, k)), near = withinReach(game.data, cells);
  return [...game.seen].filter((c) => near.has(c) && !game.held.has(c) && !front.has(c)).sort((a, b) => a - b);
}

/** Send the explorer to `cell`: it reveals the hex and its land neighbours and uses up the turn, so this turn's border
 *  picks are dropped and the cities grow by their default rule. → error key or null. */
export function explore(game, cell) {
  const err = exploreError(game, cell);
  if (err) return err;
  game.picks.forEach((p, k) => p != null && dropPick(game, k));
  for (const c of revealed(game.data, cell)) game.seen.add(c);
  game.log.push({ turn: game.turn, cell, scout: true });
  game.moves[game.turn].push(`x${cellCode(cell)}`);
  return null;
}

/** A hex's terrain, as the map's tooltip names it: {name: CORINE cover · ETOPO1 relief ("" when neither), elev (m)}. */
export const terrainOf = (data, cell) => worldTerrain(data.w, cell);

/** Why `cell` joined a city, for its log line: a castle, museum or fiesta by name, else its BIC; failing those, the
 *  player's pick, else its residents in `year` (the default's tie-break), else nothing. */
export function reason(data, cell, year, picked = false) {
  for (const id of NAMED) {
    const l = data.lens(id), ks = l?.labels?.[cell];
    if (ks?.length) return { kind: id, name: l.names[ks[0]] };
  }
  const bic = data.value("heritage", cell);
  if (bic) return { kind: "heritage", n: bic };
  if (picked) return { kind: "picked" };
  return { kind: data.popOf(cell, year) ? "people" : "none" };
}

/** «Fin del turno»: every city grows by its hex, the turn scores with its year's residents, the next turn starts. */
export function endTurn(game) {
  if (game.over) return "over";
  const year = yearOf(game.turn);
  for (const { k, cell, picked } of growth(game)) {
    if (cell < 0) continue;
    game.cities[k].cells.push(cell);
    game.held.set(cell, k);
    game.log.push({ turn: game.turn, k, cell, picked, why: reason(game.data, cell, year, picked) });
  }
  game.points.push(game.cities.map((c) => turnParts(game.data, c.cells, year, game.held)));
  game.picks = [];
  game.turn++;
  if (game.turn >= TURNS) game.over = true;
  return null;
}

// --- yields and points ----------------------------------------------------------------------------------------------

/** A territory's yields (workers and R&D personnel, partida.json), their modelled part, and its residents in `year`. */
export function territoryYields(data, cells, year) {
  const sum = Object.fromEntries(YIELDS.map((y) => [y, 0])), modelled = { ...sum };
  let people = 0, noScience = false;
  for (const c of cells) {
    for (const y of YIELDS) {
      const v = data.yieldOf(y, c);
      if (v == null) noScience = true;
      sum[y] += v || 0;
      modelled[y] += data.modelledOf(y, c) || 0;
    }
    people += data.popOf(c, year);
  }
  return { ...sum, people, modelled, noScience };
}

/** A part of Spain's total in ‱ (diezmilésimas). */
export const perMyriad = (value, total) => (total ? (1e4 * value) / total : 0);

/** The hex's own yields in ‱ of Spain's, all four added up. */
const hexYieldPoints = (data, c) => YIELDS.reduce((s, k) => s + perMyriad(data.yieldOf(k, c) || 0, data.nation[k]), 0);

/** Why hex `c` has an entorno (E504), given the player's territory `held` (a Map or Set of cells): [{kind, name?}] in
 *  ENTORNO's order. river: a river of the map within ON_KM; coast: the sea beside it; wonder: a hex of `held`, `c` or
 *  one of its neighbours, holds a wonder (the first of wonders.json's order is named). */
export function entornoOf(data, held, c) {
  const out = [], river = data.riverAt(c);
  if (river) out.push({ kind: "river", name: river });
  if (data.coastAt(c)) out.push({ kind: "coast" });
  let first = null;
  for (let d = -1; d < 6; d++) {
    const j = d < 0 ? c : data.grid.neighbour(c, d);
    const wd = j >= 0 && held.has(j) ? data.wondersAt.get(j)?.[0] : null;
    if (wd && (!first || data.wonderRank(wd) < data.wonderRank(first))) first = wd;
  }
  if (first) out.push({ kind: "wonder", name: first.name });
  return out;
}

/** The entorno of `cells` with the territory `held`, in ‱: ENTORNO_PCT % of each hex's yields per reason it has. */
export const entornoPoints = (data, held, cells) =>
  cells.reduce((s, c) => s + (ENTORNO_PCT / 100) * entornoOf(data, held, c).length * hexYieldPoints(data, c), 0);

/** How many of `cells` are by a river, on the coast and by a wonder of `held`. */
export function entornoCounts(data, held, cells) {
  const out = Object.fromEntries(ENTORNO.map((k) => [k, 0]));
  for (const c of cells) for (const { kind } of entornoOf(data, held, c)) out[kind]++;
  return out;
}

/** One city's points in one turn, by part (‱ of Spain's, unrounded). The entorno needs the player's territory `held`
 *  (every city's hexes); without it, it is 0. */
export function turnParts(data, cells, year, held = null) {
  const y = territoryYields(data, cells, year);
  const out = Object.fromEntries(YIELDS.map((k) => [k, perMyriad(y[k], data.nation[k])]));
  out.people = perMyriad(y.people, data.spainPop(year));
  out.entorno = held ? entornoPoints(data, held, cells) : 0;
  return out;
}

/** What a turn adds for every city: the sum of its parts. */
export const turnPoints = (parts) => PARTS.reduce((s, p) => s + parts[p], 0);

/** What one hex's data add to a city's score each turn in `year`, its entorno apart (unrounded). */
export const hexPoints = (data, cell, year) => turnPoints(turnParts(data, [cell], year));

/** What a wonder among `cells` brings to the held hexes beside them once `cells` join the territory: {more (the
 *  territory with `cells`), gained: Map wonder name → the held hexes that take its entorno and had no wonder's}. */
function spill(game, cells) {
  const { data, held } = game, more = new Set([...held.keys(), ...cells]), gained = new Map();
  if (!cells.some((c) => data.wondersAt.has(c))) return { more, gained };
  const beside = new Set();
  for (const c of cells) {
    for (let d = 0; d < 6; d++) {
      const j = data.grid.neighbour(c, d);
      if (j >= 0 && held.has(j)) beside.add(j);
    }
  }
  const wonderOf = (h, j) => entornoOf(data, h, j).find((x) => x.kind === "wonder");
  for (const j of beside) {
    const now = wonderOf(more, j);
    if (now && !wonderOf(held, j)) (gained.get(now.name) || gained.set(now.name, []).get(now.name)).push(j);
  }
  return { more, gained };
}

/** What the entorno gains each turn when `cells` (a border hex, or a site's ring) join the territory: their own
 *  entorno and the entorno a wonder among them brings to the held hexes beside them (unrounded ‱). */
export function entornoGain(game, cells) {
  const { more, gained } = spill(game, cells);
  const beside = [...gained.values()].flat();
  return entornoPoints(game.data, more, cells) + (ENTORNO_PCT / 100) * beside.reduce((s, j) => s + hexYieldPoints(game.data, j), 0);
}

/** What `cell` would add to the score each turn of the year being played if it joined the territory: its points and
 *  the entorno it gains (entornoGain), what a border pick is worth. */
export const hexGain = (game, cell) => hexPoints(game.data, cell, playYear(game)) + entornoGain(game, [cell]);

/** The score: {total (rounded once), cities: [{name, parts: {part: sum over the turns}, total}], parts: {part: sum}}. */
export function score(game) {
  const cities = game.cities.map((c) => ({ name: c.name, parts: Object.fromEntries(PARTS.map((p) => [p, 0])), total: 0 }));
  const parts = Object.fromEntries(PARTS.map((p) => [p, 0]));
  for (const turn of game.points) {
    turn.forEach((pp, k) => {
      for (const p of PARTS) {
        cities[k].parts[p] += pp[p];
        parts[p] += pp[p];
      }
      cities[k].total += turnPoints(pp);
    });
  }
  return { total: Math.round(PARTS.reduce((s, p) => s + parts[p], 0)), cities, parts };
}

/** Every hex the player holds. */
export const territory = (game) => new Set(game.held.keys());

/** The wonders inside `cells` (a Set), each once, in wonders.json's order. */
export function wondersIn(data, cells) {
  const out = new Set();
  for (const c of cells) for (const wd of data.wondersAt.get(c) || []) out.add(wd);
  return [...out];
}

/** The Heritage victory (E380): {won, classes: the CLASSES reached, in their order}. */
export function heritageVictory(data, cells) {
  const got = new Set(wondersIn(data, cells).map((wd) => wd.rule));
  const classes = CLASSES.filter((c) => got.has(c));
  return { won: classes.length >= VICTORY_CLASSES, classes };
}

// --- the game code (A131) ---------------------------------------------------------------------------------------------

export const cellCode = (cell) => cell.toString(36).padStart(CELL_DIGITS, "0");

/** The game's code: P2-<id>-<d<day>|l>-<turn 1>.<turn 2>…, the empty turns at the end left out; a turn is its foundings
 *  and picks, or one exploration `x<cell>`. A game not over writes its turns up to the one being played. */
export function encode(game) {
  const head = `${VERSION}-${game.data.id}-${game.mode === "daily" ? `d${game.day}` : "l"}`;
  const turns = game.moves.slice(0, game.over ? TURNS : game.turn + 1).map((m) => m.join(""));
  while (turns.length && !turns.at(-1)) turns.pop();
  return turns.length ? `${head}-${turns.join(".")}` : head;
}

const CODE = /^([A-Za-z0-9]+)-([0-9a-z]+)-(d[1-9]\d*|l)(?:-([0-9a-z.]*))?$/;
const MOVE = new RegExp(`^([fabcx])([0-9a-z]{${CELL_DIGITS}})$`);

/**
 * The saved game of `mode` ({code, ended, day?} from localStorage) on this data, for day `day`: {game, warning}. A daily
 * game of another day, a missing entry or a code the rules refuse gives a new game; a code made on other data or
 * under earlier rules is played again on this data and kept, with decode's warning for the panel to say so.
 */
export function resumeGame(data, entry, mode, day) {
  if (entry?.code && (mode === "free" || entry.day === day)) {
    const r = decode(data, entry.code, { ended: entry.ended | 0 });
    if (r.game && r.game.mode === mode && (mode === "free" || r.game.day === day)) return { game: r.game, warning: r.warning };
  }
  return { game: newGame(data, mode, day), warning: null };
}

/** The free game «Jugar una partida libre» goes to: the one under way, else a new one. */
export const freeGame = (data, current) => (current?.mode === "free" && !current.over ? current : newGame(data, "free"));

/** Whether the game someone passed (`rival`: {game}) is shown beside `game`: only once `game` is over, and only for a
 *  daily game of the same day (the same community). */
export const rivalShown = (game, rival) => !!rival && rival.game !== game && game.over && game.mode === "daily"
  && rival.game.mode === "daily" && rival.game.day === game.day;

/**
 * A game from its code, every move played again through the rules: {game, warning} or {error}. `ended` is how many
 * turns were over (a shared code: all of them). error: "format" (not a code), "version" (a rules version neither
 * current nor LEGACY) or "illegal" (a move the rules refuse); warning: "rules" when the code is of LEGACY rules, else
 * "data" when it was made on other data (either way the score is today's).
 */
export function decode(data, code, { ended = TURNS } = {}) {
  const m = CODE.exec(String(code || "").trim());
  if (!m) return { error: "format" };
  if (m[1] !== VERSION && !LEGACY.includes(m[1])) return { error: "version" };
  const daily = m[3][0] === "d";
  const game = newGame(data, daily ? "daily" : "free", daily ? Number(m[3].slice(1)) : null);
  const turns = m[4] ? m[4].split(".") : [];
  if (turns.length > TURNS || turns.length > ended + 1 || ended > TURNS) return { error: "format" };
  for (let k = 0; k < Math.max(ended, turns.length); k++) {
    const seg = turns[k] || "";
    if (seg.length % (CELL_DIGITS + 1)) return { error: "format" };
    for (let p = 0; p < seg.length; p += CELL_DIGITS + 1) {
      const mv = MOVE.exec(seg.slice(p, p + CELL_DIGITS + 1));
      if (!mv || (mv[1] === "x" && m[1] === "P1")) return { error: "format" };
      if (mv[1] === "x" && seg.length > CELL_DIGITS + 1) return { error: "illegal" }; // an exploration is the whole turn
      const cell = parseInt(mv[2], 36);
      const err = mv[1] === "f" ? found(game, cell) : mv[1] === "x" ? explore(game, cell) : pick(game, LETTER.indexOf(mv[1]), cell);
      if (err) return { error: "illegal" };
    }
    if (k < ended) endTurn(game);
  }
  return { game, warning: m[1] !== VERSION ? "rules" : m[2] === data.id ? null : "data" };
}

// --- the advisors (A134) ----------------------------------------------------------------------------------------------

/** The lines of an advisor that speak of a new city: a hex, site or area line whose `place.cell` or `place.cells` lie
 *  in its territory, then a province line of its founding hex's province (`state`, world.json's index). Spain-level
 *  lines never. */
export function matchLines(lines, cells, state) {
  const inside = (l) => (l.place?.cell != null && cells.has(l.place.cell)) || (l.place?.cells || []).some((c) => cells.has(c));
  const local = lines.filter((l) => l.level !== "spain" && l.level !== "province" && inside(l));
  const province = lines.filter((l) => l.level === "province" && ((l.place?.states || []).includes(state) || inside(l)));
  return [...local, ...province];
}

// --- what the tab says ------------------------------------------------------------------------------------------------

/** The year the province GDP per inhabitant is read for in `year`, and whether it is an earlier one (the last
 *  published). */
export function goldYear(data, fips, year) {
  const row = data.part.gdp_pc[fips] || {};
  const years = Object.keys(row).map(Number).filter((y) => y <= year);
  const y = years.length ? Math.max(...years) : null;
  return { year: y, value: y == null ? null : row[String(y)], last: y != null && y < year };
}

/** The log line of an entry: the explorer's trip, or a hex joining a city. */
export function logLine(game, entry) {
  if (entry.scout) return t("game.pt.log.explore", { name: game.data.nameOf(entry.cell) });
  const name = game.cities[entry.k].name, w = entry.why;
  if (w.kind === "heritage") return t("game.pt.log.heritage", { name, n: w.n });
  if (w.kind === "castles") return t("game.pt.log.castles", { name, what: w.name });
  if (w.kind === "museums") return t("game.pt.log.museums", { name, what: w.name });
  if (w.kind === "fiestas") return t("game.pt.log.fiestas", { name, what: w.name });
  if (w.kind === "picked") return t("game.pt.log.picked", { name });
  return t(w.kind === "people" ? "game.pt.log.people" : "game.pt.log.none", { name });
}

/** City k's sentences in the year being played (the last, once the game is over): its residents, the change since it
 *  was founded (the territory it was founded with, in that year) and its province's gold. */
export function citySentences(game, k, lang) {
  const { data } = game, c = game.cities[k];
  const year = playYear(game);
  const now = territoryYields(data, c.cells, year).people;
  const was = territoryYields(data, c.cells.slice(0, c.start), yearOf(c.founded)).people; // the city as founded
  const out = [now ? t("game.pt.s.people", { name: c.name, n: approx(now, lang), year }) : t("game.pt.s.empty", { name: c.name })];
  const change = now - was;
  if (year > yearOf(c.founded)) {
    out.push(change === 0 ? t("game.pt.s.same", { year: yearOf(c.founded) })
      : t(change > 0 ? "game.pt.s.more" : "game.pt.s.fewer", { n: approx(Math.abs(change), lang), year: yearOf(c.founded) }));
  }
  const prov = data.provinceOf(c.cell), g = goldYear(data, prov?.fips, year);
  if (g.value != null) {
    out.push(t(g.last ? "game.pt.s.goldLast" : "game.pt.s.gold", { province: prov.name, n: approx(g.value, lang), year: g.year }));
  }
  return out;
}

/** The verdict at the end: the Heritage victory, or how far it was; `shared`: someone else's game, in the third
 *  person. */
export function verdict(game, shared = false) {
  const v = heritageVictory(game.data, territory(game)), say = (k) => t(`game.pt.${shared ? "shared" : "s"}.${k}`);
  if (v.won) return say(v.classes.length === CLASSES.length ? "victoryAll" : "victory");
  if (!v.classes.length) return say("noWonders");
  return say(v.classes.length === 1 ? "short1" : "short2");
}

/** What a border pick says: what hex `cell` would add each turn, its entorno included, one rounded figure. */
export function growthSentence(game, cell, lang) {
  const x = hexGain(game, cell);
  if (x < 1) return t("game.pt.s.growLess");
  return x < 2 ? t("game.pt.s.growOne") : t("game.pt.s.grow", { n: approx(x, lang) });
}

/** What the entorno of `cells` (a border hex, or a site's ring) would add each turn once they join the territory
 *  (entornoGain), one rounded figure; null when it adds nothing. */
export function entornoSentence(game, cells, lang) {
  const x = entornoGain(game, cells);
  if (!x) return null;
  if (x < 1) return t("game.pt.s.entornoLess");
  return x < 2 ? t("game.pt.s.entornoOne") : t("game.pt.s.entorno", { n: approx(x, lang) });
}

/** Why `cells` (a border hex, a site's ring, or a city's hexes) have an entorno with them in the territory, each reason
 *  once: «Junto al Ebro» (the hex game's words), «En la costa», a wonder of the player's by name, and a wonder among
 *  them that brings its entorno to held hexes beside them, with how many. */
export function entornoReasons(game, cells) {
  const { more, gained } = spill(game, cells), out = new Set();
  for (const c of cells) {
    for (const x of entornoOf(game.data, more, c)) {
      out.add(x.kind === "river" ? t("game.river.on", { river: x.name })
        : x.kind === "coast" ? t("game.pt.entorno.coast") : t("game.pt.entorno.wonder", { name: x.name }));
    }
  }
  for (const [name, js] of gained) out.add(t("game.pt.entorno.spill", { name, n: js.length }));
  return [...out];
}

/** What the preview of a site says: its residents in the year being played, or, when the explorer has not seen all of
 *  it, that only its terrain is known. */
export function previewSentence(game, cell, lang) {
  if (!siteKnown(game, cell)) return t("game.pt.s.unknownSite");
  const year = playYear(game);
  const people = territoryYields(game.data, ring(game, cell), year).people;
  return people ? t("game.pt.s.previewPeople", { n: approx(people, lang), year }) : t("game.pt.s.previewEmpty");
}

/** What sending the explorer to `cell` would show: how many hexes not known yet, at the cost of the turn. */
export function exploreSentence(game, cell) {
  const n = revealed(game.data, cell).filter((c) => !isKnown(game, c)).length;
  return t("game.pt.s.explorePreview", { n });
}

/** Every sentence of running prose the tab shows for a game (the figures in chips, tables and the «Cifras exactas y
 *  fuentes» fold apart), so the copy rules can be tested (A132): the cities' sentences, the log and the verdict
 *  (`shared`: in the third person). */
export function prose(game, lang, shared = false) {
  const out = [];
  game.cities.forEach((_, k) => out.push(...citySentences(game, k, lang)));
  for (const e of game.log) out.push(logLine(game, e));
  if (game.over) out.push(verdict(game, shared));
  return out;
}

/** The figures the entorno's rule paragraph (game.pt.rule.entorno) fills in, from the rule's own constants and the
 *  rivers of the map (E504, E506). */
export const entornoRuleVars = (data, lang) => ({
  pct: ENTORNO_PCT, most: ENTORNO.length * ENTORNO_PCT, km: ON_KM,
  rivers: new Intl.ListFormat(lang, { type: "conjunction" }).format(data.riverNames()),
});

/** A ‱ figure as a chip writes it: one decimal below ten, whole above. */
export const myriadText = (x, lang) => num(x < 10 ? Math.round(x * 10) / 10 : Math.round(x), x < 10 ? 1 : null, lang);

/** What a finished game shares: the title (with its explorations), the score, the victory, a line of parts, the `extra`
 *  lines (the mark, nota.js), the link. No place (E246). */
export function shareText(game, s, url, extra = []) {
  const v = heritageVictory(game.data, territory(game)), n = scouts(game).length;
  const title = game.mode === "daily" ? t("game.pt.share.daily", { n: game.day }) : t("game.pt.share.free");
  const head = n ? t("game.pt.share.explored", { head: title, n }) : title;
  return [head, t("game.pt.share.score", { n: s.total }) + (v.won ? ` · ${t("game.pt.victory")}` : ""),
    PARTS.map((p) => `${EMOJI[p]} ${Math.round(s.parts[p])}`).join(" "), ...extra, url].join("\n");
}

// A fiesta's name in its lens ends with its declaration in brackets, «(Autonómica · Fiesta de Interés Turístico
// Regional de …)»; a city card lists the names alone, and the lens says the rest.
const fiestaName = (name) => name.replace(/\s*\([^()]*\)$/, "");

/** What `cells` hold besides their yields: BIC, castles, museums, fiestas and denominations of origin (counted, with
 *  the names their lens has), renewable MW, the crops that lead in most of them (the lens's modelled split, with its
 *  note) and resources.json's sites. */
export function resourcesIn(data, cells) {
  // A castle or museum is one point in one hex, so the lens's counts add up; a fiesta or a denomination can cover many
  // hexes, so it is counted once by name.
  const named = (id, zones = false, name = (x) => x) => {
    const l = data.lens(id), ids = new Set();
    let n = 0;
    for (const c of cells) {
      n += data.value(id, c);
      for (const k of l?.labels?.[c] || []) ids.add(k);
    }
    return { n: zones ? ids.size : n, names: [...new Set([...ids].map((k) => name(l.names[k])))] };
  };
  const crops = data.lens("crops"), byCrop = new Map();
  for (const c of cells) {
    const v = crops?.values?.[c];
    if (v != null && crops.categories?.[v]) byCrop.set(v, (byCrop.get(v) || 0) + 1);
  }
  return {
    heritage: cells.reduce((s, c) => s + data.value("heritage", c), 0),
    castles: named("castles"), museums: named("museums"), fiestas: named("fiestas", true, fiestaName), food: named("food", true),
    mw: cells.reduce((s, c) => s + data.value("renewables_mw", c), 0),
    crops: [...byCrop].sort((a, b) => b[1] - a[1] || a[0] - b[0]).slice(0, 3).map(([v]) => crops.categories[v].name),
    cropsNote: crops?.note || null,
    items: cells.flatMap((c) => data.itemsAt.get(c) || []),
  };
}

// --- saved progress and stats ---------------------------------------------------------------------------------------

export const NO_STATS = Object.freeze({ played: 0, won: 0, lastDay: 0 });

/** The daily stats after a game of `day` ends (once per day). */
export function recordResult(stats, day, won) {
  const s = { ...NO_STATS, ...stats };
  if (s.lastDay === day) return s;
  return { played: s.played + 1, won: s.won + (won ? 1 : 0), lastDay: day };
}
