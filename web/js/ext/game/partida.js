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
// wonder of the player's beside it (a game rule, E504; worked out here from world.json, never written into a yield), and
// its oficios: OFICIOS_PCT % more of a yield for each trade the city is above Spain in (a game rule, E659; oficios.js).
// In the daily game the three cities go in the community of the day, drawn from the 17 with the hex
// game's day number, generator and seed (puzzle.js); in the free game anywhere on land.
//
// What the tab's figures may show is what the player knows (E500): the territory, its frontier, what the explorer saw,
// and everything once the game is over. Elsewhere a hex shows only its terrain. Sending the explorer uses up the turn,
// except before the first city is founded (E729).
//
// P4 (A445, A447, E725-E729): in the daily game the cities never grow out of the community of the day (E379's
// one-line rule); the residents part is the square root of the residents' ‱, so where people live stops deciding the game; the Heritage
// victory asks for as many classes as the community has, three at most; the advisors measure totals; and in 1900 each
// hex scores its growth from the first census to the last. A code of earlier rules is played again under its own (RULES).
//
// P5 (A481, E762): diminishing returns. A hex's yields count less past DIMINISH.at, and a hex beside another of the
// player's cities counts DIMINISH.near of its yields, entorno and oficios; what they take away is the part `diminish`.
// The census figures never change: like the entorno, the rule is a part of its own.
//
// P6 (A485, E765): vocations. At the end each city has a vocation, the yield its territory holds the largest share of,
// out of the day's community's total (Spain's in the free game); three cities of three vocations add VOCATION.three of
// the points, two different ones VOCATION.two (the part `vocation`). No hex adds it the turn it is taken: it depends on
// how the three cities stand at the end.
//
// Only moves travel in a game code, so the score is always worked out again here, on the data the browser has.
//
// «Que gobierne un consejero» (A212, E512-E515): each of the five advisors tied to the score plays by one measure
// (STYLES). The player can hand the rest of a game to one, and a finished game is set beside the five advisors' own
// games of the same day.
//
// A scenario (A352, A353) is the same game on other data: partida_1900.json names it (`scenario`) and gives its turns'
// years. «Tres ciudades en 1900» plays the ten censuses from 1900 to 1991 and scores only the residents (SCENARIOS):
// there are no municipal figures of jobs or R&D for 1900, and today's heritage would be an anachronism. No hand-over,
// no advisors' games, no Heritage victory; its goal, a game convention, is to grow more than Spain (objective).
import { t } from "../../i18n.js";
import { approx, approxPct, deMillions, num, numberWords } from "../../approx.js";
import { landCells } from "../../hex.js";
import { terrainOf as worldTerrain } from "../../world.js";
import { dailyCell, shuffled } from "./puzzle.js";
import { ON_KM, RIVER_KM, riverReach, touchesSea } from "./shore.js";
import { ADVISORS, CITIES, matchLines } from "./partidaBase.js";
import * as O from "./oficios.js";

export const VERSION = "P6"; // the code's format and rules (A131, A200, A205, A351, A445, A481, A485)
// Earlier rules, each code played again under its own (RULES); P1 has no explorer, so it refuses an `x` move, and it is
// played and saved again as P2, the oldest rules kept (P1's had no entorno either).
export const LEGACY = Object.freeze(["P1", "P2", "P3", "P4", "P5"]);
const AS = Object.freeze({ P1: "P2" }); // the rules a LEGACY code without its own is played under
// What each version of the rules does (A445). P2 is the rules before the oficios (E659). P4: fenced, the daily game's growth stays in the community of the day (E725); rootPeople, the residents
// part is a square root (E726); regionVictory, the Heritage victory asks for min(3, the community's classes) (E727);
// totals, the advisors measure totals (E728); freeScout, the explorer costs no turn before the first city (E729);
// gain1900, a hex of 1900 scores its growth to the last census (A447). P5: saturate, diminishing returns (E762): a
// hex's yields count less past DIMINISH.at and a hex beside another city's territory counts DIMINISH.near. P6:
// vocation, the cities' different vocations add a share of the points at the end (E765).
const P2_RULES = Object.freeze({ oficios: false, fenced: false, rootPeople: false, regionVictory: false, totals: false, freeScout: false, gain1900: false, saturate: false, vocation: false });
const P4_RULES = Object.freeze({ ...P2_RULES, oficios: true, fenced: true, rootPeople: true, regionVictory: true, totals: true, freeScout: true, gain1900: true });
export const RULES = Object.freeze({
  P2: P2_RULES,
  P3: Object.freeze({ ...P2_RULES, oficios: true }),
  P4: P4_RULES,
  P5: Object.freeze({ ...P4_RULES, saturate: true }),
  P6: Object.freeze({ ...P4_RULES, saturate: true, vocation: true }),
});
const CURRENT = RULES[VERSION];
export const REACH = 2; // the explorer goes this many steps from the territory at most (E500)
export const TURNS = 10;
export const FIRST_YEAR = 2016;
export { CITIES }; // partidaBase.js
export const YIELDS = Object.freeze(["food", "production", "science", "culture"]);
// The entorno (E504, a game rule): each of these next to a hex adds ENTORNO_PCT % of its yields, apart from them.
export const ENTORNO_PCT = 10;
export const ENTORNO = Object.freeze(["river", "coast", "wonder"]);
// What a turn scores; `diminish`, what the diminishing returns of P5 take away (E762), 0 or below and 0 before P5.
const TURN_PARTS = Object.freeze([...YIELDS, "people", "entorno", "oficios", "diminish"]);
// What a game scores: its turns' parts and `vocation`, what the cities' vocations add at the end (E765), 0 before P6.
export const PARTS = Object.freeze([...TURN_PARTS, "vocation"]);
// Every part a turn can have: today's and the 1900 scenario's growth (A447), 0 wherever it does not score.
const ALL_TURN_PARTS = Object.freeze([...TURN_PARTS, "growth"]);
// Every part of a score.
const ALL_PARTS = Object.freeze([...ALL_TURN_PARTS, "vocation"]);
// The vocations of P6 (E765, a game rule): the share of a finished game's points that three cities of three different
// vocations add, and two different ones.
export const VOCATION = Object.freeze({ three: 0.2, two: 0.03 });
// The diminishing returns of P5 (E762, a game rule): a hex's Food, Production, Science and Culture, added up in ‱, count
// in full up to `at` and past it as at·(x/at)^power (with these, 5·√x: 100 counts 50 and 400 counts 100); a hex next to
// another of the player's cities counts `near` of its yields, entorno and oficios.
export const DIMINISH = Object.freeze({ at: 25, power: 0.5, near: 0.5 });
export const PATRIMONIO = Object.freeze(["heritage", "museums", "castles", "fiestas"]);
// City 1, 2, 3 on the map and the card; none is the highlight's gold (#ffe08a) that outlines the day's community.
export const COLORS = Object.freeze(["#b98cff", "#5ec2e6", "#e2766c"]);
export const EMOJI = Object.freeze({ food: "🌾", production: "⚙️", science: "🔬", culture: "🎭", people: "👥", entorno: "🏞️", oficios: "🧰", diminish: "📉", growth: "📈", vocation: "🧩" }); // as nation.json's yields
export const CLASSES = Object.freeze(["world_heritage", "national_park", "great_university", "cathedral"]);
export const VICTORY_CLASSES = 3; // the Heritage victory: wonders of this many of the CLASSES (E380, a convention), at most (E727)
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
// The advisors tied to the score (A134), in the `g` move's order (A212): partidaBase.js.
export { ADVISORS };
// What a scenario changes (A353): the parts that score and the measure of the default growth, under `rules`: since
// P4 a hex of 1900 scores its growth (A447), before it its residents of each census.
export const SCENARIOS = Object.freeze({ 1900: Object.freeze({ parts: Object.freeze(["growth"]), growth: "growth" }) });
const SCENARIOS_P3 = Object.freeze({ 1900: Object.freeze({ parts: Object.freeze(["people"]), growth: "people" }) });
/** The scenario of the game's data ({parts, growth}) under `rules`, or null for the game of today's data. */
export const scenarioOf = (data, rules = CURRENT) => (data?.scenario ? (rules.gain1900 ? SCENARIOS : SCENARIOS_P3)[data.scenario] : null);
/** The parts that score on `data` under `rules`. */
export const partsOf = (data, rules = CURRENT) => scenarioOf(data, rules)?.parts || (rules.vocation ? PARTS : rules.saturate ? TURN_PARTS : PARTS_P4);
const PARTS_P4 = Object.freeze(TURN_PARTS.filter((p) => p !== "diminish"));
const sumOf = (cells, f) => cells.reduce((s, c) => s + f(c), 0);
// The measured part of a yield of `cells`: the part E374 estimates for municipalities under 500 residents follows the
// province, not the place, and would only add noise to an advisor's measure (E512).
const measured = (data, cells, key) => sumOf(cells, (c) => (data.yieldOf(key, c) || 0) - (data.modelledOf(key, c) || 0));
// The same per resident of the census year: the advisors' measure before P4.
const perResident = (data, cells, key) => {
  const people = sumOf(cells, (c) => data.popOf(c, data.part.census_year));
  return people ? measured(data, cells, key) / people : 0;
};
/** What hex `c` of a scenario gained from its first census to its last, in ‱ of Spain's residents of each (A447). */
export function growthOf(data, c) {
  const [first, last] = [data.part.years[0], data.part.years.at(-1)];
  return perMyriad(data.popOf(c, last), data.spainPop(last)) - perMyriad(data.popOf(c, first), data.spainPop(first));
}
// What each advisor wants in a list of hexes in `year` (E512, E728). Territorio, Economía and Conocimiento count their
// score part (E374), its measured part: Food, Production and Science. Población counts the year's residents. Cultura
// counts the patrimonio of E377, which is not its score part (section R) but the default growth rule, so a city left
// alone grows Cultura's way. `growth` is no advisor: the 1900 scenario's default growth (A447).
export const STYLES = Object.freeze({
  land: (data, cells) => measured(data, cells, "food"),
  economy: (data, cells) => measured(data, cells, "production"),
  knowledge: (data, cells) => measured(data, cells, "science"),
  culture: (data, cells) => sumOf(cells, data.patrimonio),
  people: (data, cells, year) => sumOf(cells, (c) => data.popOf(c, year)),
  growth: (data, cells) => sumOf(cells, (c) => growthOf(data, c)),
});
// Before P4, Territorio, Economía and Conocimiento looked for where their part weighs most among the residents.
const PER_RESIDENT = Object.freeze({
  land: (data, cells) => perResident(data, cells, "food"),
  economy: (data, cells) => perResident(data, cells, "production"),
  knowledge: (data, cells) => perResident(data, cells, "science"),
});
/** Advisor `style`'s measure under `rules` (STYLES, or PER_RESIDENT before P4). */
export const measureOf = (style, rules = CURRENT) => (!rules.totals && PER_RESIDENT[style]) || STYLES[style];

/** The community of puzzle `day`: the same day number, generator and seed as «Adivina el hexágono», over REGIONS. */
export const dailyRegion = (day) => dailyCell(REGIONS, day, ORDER);
/** The first day whose community is `region` (1 to 17): the day a reference game of that community is coded with. */
export const regionDay = (region) => ORDER.indexOf(region) + 1;

/** The year of `turn`: the Padrón's 2016 + turn, or a scenario's own (`data`: its census of that turn). */
export const yearOf = (turn, data = null) => (data?.scenario ? data.part.years[turn] : FIRST_YEAR + turn);
/** The year being played: the turn's, or the last once the game is over. */
export const playYear = (game) => yearOf(Math.min(game.turn, TURNS - 1), game.data);

/**
 * The game's view of the data. part: partida.json (or partida_1900.json), a row per land hex (`cells`, hex.js
 * landCells; DECISIONS A467); people: habitantes.json's people; lenses: Map id → lens (the patrimonio lenses and those
 * the city card names); wonders: wonders.json's list; resources: resources.json; states: states.json (the province's
 * fips and community per world state); nation: nation.json's yields.
 */
export function partidaData({ w, part, people, lenses, wonders = [], resources = null, states, nation }) {
  const { grid, raw } = w;
  const cells = landCells(raw.owner);
  const idx = new Int32Array(grid.size).fill(-1);
  cells.forEach((c, k) => (idx[c] = k));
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
  const scenario = part.scenario ?? null;
  const regionOf = (c) => states[raw.owner[c]]?.community?.code ?? null;
  const classes = new Map(); // community → the CLASSES of its wonders (a wonder of many hexes, in it if one of them is)
  const totals = new Map(); // community → its total of each yield
  const view = {
    w, grid, part, cells, people, nation: nation || {}, lens, wondersAt, itemsAt, types, id: part.id, scenario,
    wonderRank: (wd) => rank.get(wd),
    isLand,
    /** The river of the map whose line passes within ON_KM of the hex's centre, by name, or null. */
    riverAt,
    /** Every river some land hex is by (riverAt), in alphabetical order. */
    riverNames: () => (rivers ||= [...new Set(cells.map(riverAt).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"))),
    /** Whether the hex has the sea beside it. */
    coastAt: (c) => touchesSea(grid, w.water, c),
    index: (c) => idx[c],
    // A scenario has no yields: 0 (not null, which says «no Science figure»).
    yieldOf: (key, c) => (part.yields ? part.yields[key][idx[c]] : 0),
    modelledOf: (key, c) => (part.modelled ? part.modelled[key][idx[c]] : 0),
    /** The hex's employed residents in trade `group` (oficios.js GROUPS), 0 on a file without trades. */
    oficiosOf: (group, c) => part.oficios?.[group]?.[idx[c]] ?? 0,
    /** The estimated part of the hex's workers with a stated occupation (E660). */
    oficiosModelledOf: (c) => part.oficios?.modelled?.[idx[c]] ?? 0,
    // Today's game reads its last year from habitantes.json; a scenario has every year in its file.
    popOf: (c, year) => (!scenario && year === part.years.at(-1) ? people[c] || 0 : part.pop[String(year)]?.[idx[c]] ?? 0),
    spainPop: (year) => part.spain_pop[String(year)],
    patrimonio: (c) => PATRIMONIO.reduce((s, id) => s + value(id, c), 0),
    value,
    nameOf,
    // A city founded on the hex of one of the map's cities takes its name (Granada's hex is in Vegas del Genil).
    cityNameOf: (c) => w.cityByCell?.get(c)?.name || nameOf(c),
    stateOf: (c) => raw.owner[c],
    provinceOf: (c) => states[raw.owner[c]],
    regionOf,
    /** Community `region`'s total of each of YIELDS, or Spain's (nation.json's) without one. */
    yieldsIn(region) {
      if (region == null) return view.nation;
      if (!totals.has(region)) {
        const sum = Object.fromEntries(YIELDS.map((k) => [k, 0]));
        for (const c of cells) if (regionOf(c) === region) for (const k of YIELDS) sum[k] += view.yieldOf(k, c) || 0;
        totals.set(region, sum);
      }
      return totals.get(region);
    },
    /** The CLASSES of the wonders on community `region`'s land, in their order. */
    classesIn(region) {
      if (!classes.has(region)) {
        const got = new Set();
        for (const c of cells) if (regionOf(c) === region) for (const wd of wondersAt.get(c) || []) got.add(wd.rule);
        classes.set(region, CLASSES.filter((x) => got.has(x)));
      }
      return classes.get(region);
    },
  };
  // The same data with each hex's yields scaled down to what they count for under saturate rules (saturated, E762); the
  // scale of a hex never changes, as its yields do not.
  let scale = null;
  const scaleOf = (c) => {
    if (!scale) {
      scale = new Float64Array(cells.length);
      cells.forEach((x, k) => {
        const y = YIELDS.reduce((s, key) => s + perMyriad(view.yieldOf(key, x) || 0, view.nation[key]), 0);
        scale[k] = y > 0 ? saturated(y) / y : 1;
      });
    }
    return idx[c] >= 0 ? scale[idx[c]] : 1;
  };
  const scaled = (v, c) => (v == null ? v : v * scaleOf(c)); // a missing figure stays missing (no Science)
  const sized = { ...view, yieldOf: (key, c) => scaled(view.yieldOf(key, c), c), modelledOf: (key, c) => scaled(view.modelledOf(key, c), c) };
  return Object.assign(view, { sized, scaleOf });
}

// --- the state of a game ------------------------------------------------------------------------------------------

/** A new game: mode "daily" (with its day, and the day's community) or "free", under the rules of `version` (A445). */
export function newGame(data, mode = "free", day = null, version = VERSION) {
  return {
    data, mode, day: mode === "daily" ? day : null, region: mode === "daily" ? dailyRegion(day) : null,
    version, rules: RULES[version],
    turn: 0, cities: [], held: new Map(), picks: [], moves: Array.from({ length: TURNS }, () => []),
    log: [], points: [], over: false, seen: new Set(), // seen: the hexes the explorer revealed
    trades: [], // per turn played, each city's trades above Spain (oficios.js), for the log
    governor: null, governedAt: null,
  };
}

/** Whether a city may take hex `c`: land no own city holds and, in a daily game under fenced rules, in the community
 *  of the day (E725). */
export const canTake = (game, c) => game.data.isLand(c) && !game.held.has(c)
  && !(game.rules.fenced && game.region != null && game.data.regionOf(c) !== game.region);

/** The cell and its neighbours a city may take (canTake): a new city's territory (radius 1, 7 hexes at most). */
export function ring(game, cell) {
  const out = [cell];
  for (let d = 0; d < 6; d++) {
    const j = game.data.grid.neighbour(cell, d);
    if (canTake(game, j)) out.push(j);
  }
  return out;
}

/** The hexes next to city k's territory that it may take (canTake), in cell order. */
export function frontier(game, k) {
  const out = new Set();
  for (const c of game.cities[k]?.cells || []) {
    for (let d = 0; d < 6; d++) {
      const j = game.data.grid.neighbour(c, d);
      if (canTake(game, j)) out.add(j);
    }
  }
  return [...out].sort((a, b) => a - b);
}

// The cell of `cells` whose key ([measure, residents], or null to skip it) is highest, the lower cell on a tie; -1 when
// none is left.
function bestBy(cells, key) {
  let best = -1, bk = null;
  for (const c of cells) {
    const ck = key(c);
    if (!ck) continue;
    if (best < 0 || ck[0] > bk[0] || (ck[0] === bk[0] && (ck[1] > bk[1] || (ck[1] === bk[1] && c < best)))) [best, bk] = [c, ck];
  }
  return best;
}

/** The hex city k takes by advisor `style`'s measure: the most of it, then the most residents in the turn's year, then
 *  the lower cell (E377, E512). -1 when the city is enclosed. */
export function advisorPick(game, k, style, taken = new Set()) {
  const { data } = game, year = playYear(game), m = measureOf(style, game.rules);
  return bestBy(frontier(game, k), (c) => (taken.has(c) ? null : [m(data, [c], year), data.popOf(c, year)]));
}

/** The measure a city grows by when the player picks none: Cultura's, the most patrimonio (E377); in a scenario its own
 *  under `rules` (1900: the most growth to the last census, A447; before P4 the most residents of the turn's, A353). */
export const defaultStyle = (data, rules = CURRENT) => scenarioOf(data, rules)?.growth || "culture";

/** The hex a city takes when the player picks none (defaultStyle). */
export const defaultPick = (game, k, taken = new Set()) => advisorPick(game, k, defaultStyle(game.data, game.rules), taken);

/** Where advisor `style` founds now (E513): the legal hex, in `region` (null: anywhere), whose new territory has the
 *  most of its measure, then the most residents in the turn's year, then the lower cell. Only the part of the new
 *  territory inside `region` is measured, so a site on the border is not chosen for its neighbour's hexes. -1 when
 *  none is left. */
export function advisorSite(game, style, region) {
  const { data } = game, year = playYear(game), m = measureOf(style, game.rules);
  return bestBy(data.cells, (c) => {
    if ((region != null && data.regionOf(c) !== region) || foundError(game, c)) return null;
    const cells = ring(game, c).filter((x) => region == null || data.regionOf(x) === region);
    return [m(data, cells, year), sumOf(cells, (x) => data.popOf(x, year))];
  });
}

/** Why a hex can be a city's founding hex now (null when it can). */
export function foundError(game, cell) {
  const { data } = game;
  if (game.over) return "over";
  if (turnSpent(game)) return "explored";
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
  settle(game, cell);
  game.moves[game.turn].push(`f${cellCode(cell)}`);
  return null;
}

const ORDINALS = ["", " II", " III"]; // CITIES at most

// The hex's name, or with the first ordinal no city of the game has taken: «Madrid», «Madrid II».
function freeName(game, base) {
  const taken = new Set(game.cities.map((c) => c.name));
  return ORDINALS.map((o) => base + o).find((n) => !taken.has(n));
}

// A legal founding without its move: the player's (found) or a governing advisor's, which decode works out again.
function settle(game, cell) {
  const cells = ring(game, cell), k = game.cities.length;
  game.cities.push({ cell, name: freeName(game, game.data.cityNameOf(cell)), founded: game.turn, cells, start: cells.length });
  for (const c of cells) game.held.set(c, k);
  game.picks.forEach((p, j) => {
    if (p != null && game.held.has(p)) dropPick(game, j);
  });
}

function dropPick(game, k) {
  game.picks[k] = null;
  game.moves[game.turn] = game.moves[game.turn].filter((m) => m[0] !== LETTER[k]);
}

/** City k takes `cell` at the end of this turn instead of its default; picking the same hex again drops the pick. */
export function pick(game, k, cell) {
  if (game.over) return "over";
  if (turnSpent(game)) return "explored";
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
    g.cell = advisorPick(game, g.k, game.governor ?? defaultStyle(game.data, game.rules), taken);
    if (g.cell >= 0) taken.add(g.cell);
  }
  return out;
}

// --- what the player knows and the explorer (E500) -------------------------------------------------------------------

/** The explorer's trips, in order: the log entries {turn, cell, scout: true, free?: true (before the first city, E729)}. */
export const scouts = (game) => game.log.filter((e) => e.scout);
/** Whether the explorer went out this turn. */
export const exploredThisTurn = (game) => game.log.some((e) => e.scout && e.turn === game.turn);
/** Whether the explorer used up this turn: it went out, and not for free before the first city (E729). */
export const turnSpent = (game) => game.log.some((e) => e.scout && e.turn === game.turn && !e.free);
/** Whether the explorer would go out for free now: before the first city, under freeScout rules (E729). */
export const scoutFree = (game) => game.rules.freeScout && !game.cities.length;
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

/** Where the explorer can go, in cell order: the land hexes at most REACH steps from the territory that are not known,
 *  inside the community of the day when the cities cannot grow out of it (E725). Before the first city, every hex
 *  where it could be founded (the community of the day, or all of Spain). */
export function reach(game) {
  const { data } = game, inside = (c) => game.mode !== "daily" || data.regionOf(c) === game.region;
  if (!game.cities.length) return data.cells.filter((c) => inside(c) && !isKnown(game, c));
  const fenced = game.rules.fenced;
  return [...withinReach(data, game.held.keys())].filter((c) => data.isLand(c) && (!fenced || inside(c)) && !isKnown(game, c))
    .sort((a, b) => a - b);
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
  if (game.turn === TURNS - 1 && !scoutFree(game)) return "last"; // nothing seen could still be used
  if (game.moves[game.turn].some((m) => m[0] === "f")) return "foundedThisTurn";
  if (!exploredThisTurn(game)) return null;
  return turnSpent(game) ? "explored" : "scouted"; // once a turn, free or not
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

/** The hexes the explorer saw near city k, beyond its frontier: seen, a city may take them (canTake: not held, and in
 *  the community of the day when fenced, E725), not on k's frontier and at most REACH steps from k's territory, in cell
 *  order. With k selected they carry their points, fainter (E502). */
export function seenBeyond(game, k) {
  const cells = game.cities[k]?.cells;
  if (!cells || !game.seen.size) return [];
  const front = new Set(frontier(game, k)), near = withinReach(game.data, cells);
  return [...game.seen].filter((c) => near.has(c) && canTake(game, c) && !front.has(c)).sort((a, b) => a - b);
}

/** Send the explorer to `cell`: it reveals the hex and its land neighbours and uses up the turn, so this turn's border
 *  picks are dropped and the cities grow by their default rule; before the first city it costs nothing under freeScout
 *  rules, and a city can still be founded that turn (E729). → error key or null. */
export function explore(game, cell) {
  const err = exploreError(game, cell);
  if (err) return err;
  game.picks.forEach((p, k) => p != null && dropPick(game, k));
  for (const c of revealed(game.data, cell)) game.seen.add(c);
  game.log.push({ turn: game.turn, cell, scout: true, ...(scoutFree(game) ? { free: true } : {}) });
  game.moves[game.turn].push(`x${cellCode(cell)}`);
  return null;
}

/** A hex's terrain, as the map's tooltip names it: {name: CORINE cover · ETOPO1 relief ("" when neither), elev (m)}. */
export const terrainOf = (data, cell) => worldTerrain(data.w, cell);

/** Why `cell` joined a city, for its log line: a castle, museum or fiesta by name, else its BIC; failing those, the
 *  player's pick, else its residents in `year` (the default's tie-break), else nothing. In 1900 under `rules` with the
 *  growth (A447), the default's own measure: "growth", or "leastLoss" when the hex lost share (every one left did). */
export function reason(data, cell, year, picked = false, rules = CURRENT) {
  for (const id of data.scenario ? [] : NAMED) { // today's heritage says nothing of a scenario's year
    const l = data.lens(id), ks = l?.labels?.[cell];
    if (ks?.length) return { kind: id, name: l.names[ks[0]] };
  }
  const bic = data.scenario ? 0 : data.value("heritage", cell);
  if (bic) return { kind: "heritage", n: bic };
  if (picked) return { kind: "picked" };
  if (defaultStyle(data, rules) === "growth") return { kind: growthOf(data, cell) > 0 ? "growth" : "leastLoss" };
  return { kind: data.popOf(cell, year) ? "people" : "none" };
}

/** «Fin del turno»: every city grows by its hex, the turn scores with its year's residents, the next turn starts. */
export function endTurn(game) {
  if (game.over) return "over";
  const year = yearOf(game.turn, game.data);
  for (const { k, cell, picked } of growth(game)) {
    if (cell < 0) continue;
    game.cities[k].cells.push(cell);
    game.held.set(cell, k);
    const by = picked ? null : game.governor;
    game.log.push({ turn: game.turn, k, cell, picked, why: reason(game.data, cell, year, picked, game.rules), ...(by ? { by } : {}) });
  }
  game.points.push(game.cities.map((c) => turnParts(game.data, c.cells, year, game.held, game.rules)));
  game.trades.push(game.cities.map((c) => (game.rules.oficios ? O.oficiosBonuses(game.data, c.cells) : [])));
  game.picks = [];
  game.turn++;
  if (game.turn >= TURNS) game.over = true;
  return null;
}

// --- handing the game to an advisor (E514) ------------------------------------------------------------------------

/** Why the game cannot be handed to an advisor now (null when it can): "governed", "over" or "noCity" (the player
 *  founds first, so the hand-over follows one decision of theirs). */
export function governError(game) {
  if (game.data.scenario) return "scenario"; // the advisors measure today's yields (A353)
  if (game.governor) return "governed";
  if (game.over) return "over";
  if (turnSpent(game)) return "explored"; // the explorer used up the turn: nobody founds or picks in it
  if (!game.cities.length) return "noCity";
  return null;
}

// Advisor `style` plays the rest: founds the missing cities in `region` and plays every turn left, at once.
function play(game, style, region) {
  game.governor = style;
  game.governedAt = game.turn;
  while (game.cities.length < CITIES) {
    const c = advisorSite(game, style, region);
    if (c < 0) break;
    settle(game, c);
  }
  while (!game.over) endTurn(game);
}

/** «Que gobierne un consejero»: advisor `style` plays the rest of the game for good, in the game's community (the
 *  daily one, or the free game's first city's). The move is `g` + the style's index in ADVISORS; the advisor's
 *  foundings are worked out again from it. → error key or null. */
export function govern(game, style) {
  const err = governError(game) || (ADVISORS.includes(style) ? null : "style");
  if (err) return err;
  game.moves[game.turn].push(`g${cellCode(ADVISORS.indexOf(style))}`);
  play(game, style, game.region ?? game.data.regionOf(game.cities[0].cell));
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

/** The residents part of `cells` in `year`: their ‱ of Spain's residents or, under rootPeople rules, its square root
 *  (E726: a city ten times as populous scores a little over three times as much for its residents). 0 in a scenario
 *  that scores the growth (A447). */
export function peoplePart(data, cells, year, rules = CURRENT) {
  if (data.scenario && rules.gain1900) return 0;
  const x = perMyriad(sumOf(cells, (c) => data.popOf(c, year)), data.spainPop(year));
  return rules.rootPeople ? Math.sqrt(x) : x;
}

/** How city k's residents part changes each turn of the year being played when `cells` join it (without k: theirs
 *  alone). The square root of E726 makes a hex worth less to a bigger city. */
export function peopleGain(game, k, cells) {
  const { data, rules } = game, year = playYear(game), own = k == null ? [] : game.cities[k]?.cells || [];
  if (!rules.rootPeople || !own.length) return peoplePart(data, cells, year, rules); // a sum: the hexes' own
  return peoplePart(data, [...own, ...cells], year, rules) - peoplePart(data, own, year, rules);
}

/** Why hex `c` has an entorno (E504), given the player's territory `held` (a Map or Set of cells): [{kind, name?}] in
 *  ENTORNO's order. river: a river of the map within ON_KM; coast: the sea beside it; wonder: a hex of `held`, `c` or
 *  one of its neighbours, holds a wonder (the first of wonders.json's order is named). */
export function entornoOf(data, held, c) {
  if (data.scenario) return []; // the entorno adds to yields a scenario does not score (A353)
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

/** One city's points in one turn under `rules`, by part (unrounded ‱ of Spain's; the residents' as peoplePart). The
 *  entorno needs the player's territory `held` (every city's hexes), and the oficios a whole city (E659): without
 *  `held`, `cells` are hexes, not a city, and both are 0. The growth is the 1900 scenario's (A447). */
export function turnParts(data, cells, year, held = null, rules = CURRENT) {
  const y = territoryYields(data, cells, year);
  const out = Object.fromEntries(YIELDS.map((k) => [k, data.scenario ? 0 : perMyriad(y[k], data.nation[k])]));
  out.people = peoplePart(data, cells, year, rules);
  out.entorno = held ? entornoPoints(data, held, cells) : 0;
  out.oficios = held && rules.oficios ? O.oficiosPoints(data, cells) : 0;
  out.growth = data.scenario && rules.gain1900 ? STYLES.growth(data, cells) : 0;
  out.diminish = rules.saturate && !data.scenario
    ? sizedPoints(crowded(data.sized, held), cells, year, held, rules) - YIELDS.reduce((s, k) => s + out[k], out.entorno + out.oficios) : 0;
  return out;
}

// The saturated view with the yields of each hex next to another city's territory (held: cell → city) times
// DIMINISH.near; without a territory (hexes, not a city), the saturated view itself.
function crowded(sized, held) {
  if (!held?.get) return sized;
  const seen = new Map();
  const near = (c) => {
    let f = seen.get(c);
    if (f === undefined) {
      const k = held.get(c);
      f = 1;
      for (let d = 0; d < 6 && f === 1; d++) {
        const j = sized.grid.neighbour(c, d), o = j >= 0 ? held.get(j) : undefined;
        if (o !== undefined && o !== k) f = DIMINISH.near;
      }
      seen.set(c, f);
    }
    return f;
  };
  return Object.assign(Object.create(sized), { yieldOf: (key, c) => { const v = sized.yieldOf(key, c); return v == null ? v : v * near(c); },
    modelledOf: (key, c) => sized.modelledOf(key, c) * near(c) });
}

// The yields, entorno and oficios of `cells` on a view of the data (`data`, or its saturated `sized`).
function sizedPoints(data, cells, year, held, rules) {
  const y = territoryYields(data, cells, year);
  return YIELDS.reduce((s, k) => s + perMyriad(y[k], data.nation[k]), 0)
    + (held ? entornoPoints(data, held, cells) : 0) + (held && rules.oficios ? O.oficiosPoints(data, cells) : 0);
}

/** How many of a city's `cells` (with the territory `held`) the diminishing returns reach: {over: past DIMINISH.at,
 *  near: beside another city's territory}. */
export function diminishCounts(data, held, cells) {
  const over = cells.filter((c) => data.scaleOf(c) < 1).length;
  const near = cells.filter((c) => [0, 1, 2, 3, 4, 5].some((d) => {
    const j = data.grid.neighbour(c, d);
    return j >= 0 && held.has(j) && held.get(j) !== held.get(c);
  })).length;
  return { over, near, at: DIMINISH.at };
}

/** What a hex's yields `x` (its ‱ of the four, added up) count for under saturate rules: past DIMINISH.at,
 *  at·(x/at)^power, so a hex with four times the jobs scores twice as much. */
export const saturated = (x) => (x > DIMINISH.at ? DIMINISH.at * (x / DIMINISH.at) ** DIMINISH.power : x);

/** What a turn adds for every city: the sum of its parts. */
export const turnPoints = (parts) => ALL_TURN_PARTS.reduce((s, p) => s + (parts[p] || 0), 0);

/** What one hex's data add to a city's score each turn in `year` under `rules`, its entorno and oficios apart and its
 *  residents as if alone (unrounded). */
export const hexPoints = (data, cell, year, rules = CURRENT) => turnPoints(turnParts(data, [cell], year, null, rules));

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

// A city's oficios tally (oficios.js), kept while its hexes stay the same: a city only grows (endTurn pushes onto its
// cells), so the array and its length say which city it is. The choosers (mejor.js) ask for it many times a turn, and
// a border hex then costs its own hexes only.
const tallies = new WeakMap(); // cells → {n, tally}
function cityTally(data, own) {
  let kept = tallies.get(own);
  if (kept?.n !== own.length) tallies.set(own, (kept = { n: own.length, tally: O.oficiosTally(data, own) }));
  return kept.tally;
}

/** How city k's oficios part changes each turn when `cells` (not its own) join it (unrounded ‱, below zero when it
 *  drops a trade); 0 without a city. */
export function oficiosGain(game, k, cells) {
  const own = game.cities[k]?.cells;
  if (!own || !game.rules.oficios) return 0;
  const base = cityTally(game.data, own);
  return O.tallyPoints(game.data, O.addTally(base, O.oficiosTally(game.data, cells))) - O.tallyPoints(game.data, base);
}

/** What `cell` would add to the score each turn of the year being played if it joined city k: its points, the change
 *  in k's residents part (peopleGain), the entorno it gains (entornoGain) and the change in k's oficios (oficiosGain),
 *  what a border pick is worth. Without k, the hex alone (no city's oficios). Under saturate rules, the change in
 *  every city's points (change), the diminishing returns included (E762); without k, the hex as a city of its own. */
export function hexGain(game, cell, k = null) {
  if (game.rules.saturate) return change(game, k, [cell]);
  const year = playYear(game), alone = turnParts(game.data, [cell], year, null, game.rules);
  return turnPoints({ ...alone, people: peopleGain(game, k, [cell]) }) + entornoGain(game, [cell]) + (k == null ? 0 : oficiosGain(game, k, [cell]));
}

/** What founding a city on `cell` would add to the score each turn of the year being played (change). */
export const siteGain = (game, cell) => change(game, null, ring(game, cell));

/** The diminishing returns (E762) in what `cells` add each turn when they join city k (null: as a new city), the
 *  part the panel shows beside their yields, residents, entorno and oficios: 0 before P5, else below 0. */
export function diminishGain(game, k, cells) {
  if (!game.rules.saturate) return 0;
  const { data } = game, year = playYear(game), city = game.cities[k] ? k : null;
  const y = territoryYields(data, cells, year), yields = YIELDS.reduce((s, key) => s + perMyriad(y[key], data.nation[key]), 0);
  const oficios = city == null ? O.oficiosPoints(data, cells) : oficiosGain(game, k, cells);
  return change(game, k, cells) - yields - peopleGain(game, city, cells) - entornoGain(game, cells) - oficios;
}

// How the turn's points of every city change when `cells` join city k (null: when they found a new city): k's, and
// those of the cities whose hexes gain a wonder's entorno from them.
function change(game, k, cells) {
  const { data, rules, held } = game, year = playYear(game), city = game.cities[k] ? k : game.cities.length;
  const added = new Set(cells); // the territory with `cells` in it, without copying it
  const more = { has: (c) => added.has(c) || held.has(c), get: (c) => (added.has(c) ? city : held.get(c)), size: held.size + added.size };
  const touched = new Set();
  for (const c of cells) {
    for (let d = 0; d < 6; d++) {
      const j = data.grid.neighbour(c, d);
      if (j >= 0 && held.has(j)) touched.add(held.get(j));
    }
  }
  let out = city === k ? 0 : turnPoints(turnParts(data, cells, year, more, rules));
  if (city === k) touched.add(k);
  for (const j of touched) {
    const own = game.cities[j].cells;
    out += turnPoints(turnParts(data, j === k ? [...own, ...cells] : own, year, more, rules)) - cityTurn(game, j, year);
  }
  return out;
}

// A city's points this turn, kept while the territory and the year stay the same (the choosers ask many times a turn).
const turnsKept = new WeakMap(); // cells → {key, points}
function cityTurn(game, j, year) {
  const own = game.cities[j].cells, key = `${own.length}|${game.held.size}|${year}`;
  let kept = turnsKept.get(own);
  if (kept?.key !== key) turnsKept.set(own, (kept = { key, points: turnPoints(turnParts(game.data, own, year, game.held, game.rules)) }));
  return kept.points;
}

/** The vocation of a territory (E765): the yield, of YIELDS, its hexes hold the largest share of, of community
 *  `region`'s total (the daily game's) or of Spain's (null: the free game's); the first of YIELDS on a tie, null when
 *  they have none. Measured inside the community, every community has places of several vocations: against Spain's
 *  totals the Balearic Islands would all be Culture and Murcia all Food. */
export function vocationOf(data, cells, region = null) {
  const y = territoryYields(data, cells, data.part.census_year), all = data.yieldsIn(region);
  let best = null, top = 0;
  for (const k of YIELDS) {
    const v = perMyriad(y[k], all[k]);
    if (v > top) [best, top] = [k, v];
  }
  return best;
}

/** The vocations of the game's cities as they are now (E765): {list: a vocation per city, distinct: how many
 *  different ones, pct: the share of the points they add (VOCATION; three need CITIES cities), points: that share of
 *  `base` points}; null under rules without vocations and in a scenario. */
export function vocations(game, base = 0) {
  if (!game.rules.vocation || game.data.scenario) return null;
  const list = game.cities.map((c) => vocationOf(game.data, c.cells, game.region)), distinct = new Set(list.filter(Boolean)).size;
  const pct = distinct >= CITIES ? VOCATION.three : distinct === 2 ? VOCATION.two : 0;
  return { list, distinct, pct, points: pct * base };
}

/** The vocation city k would have with `cells` joined to it (a border hex), or a new city's on `cells` (a site's
 *  ring) without k: what the panel says of a hex before it is taken. */
export const vocationWith = (game, cells, k = null) => vocationOf(game.data, [...(game.cities[k]?.cells || []), ...cells], game.region);

const pctText = (x, lang) => num(Math.round(100 * x), null, lang);
/** What the cities' vocations add (E765), in one line: while the game is on, what they would add if it ended as it
 *  is, with the points so far; once over, what they added. `v`: score().vocation. */
export function vocationSentence(game, v, lang) {
  const kind = v.distinct >= CITIES ? "three" : v.distinct === 2 ? "two" : "one";
  const vars = { pct: pctText(v.pct, lang), two: pctText(VOCATION.two, lang), three: pctText(VOCATION.three, lang), n: num(Math.round(v.points), null, lang) };
  if (game.over) return t(`game.pt.voc.end.${kind}`, vars);
  return [t(`game.pt.voc.${kind}`, vars), Math.round(v.points) > 0 && t("game.pt.voc.now", vars)].filter(Boolean).join(" ");
}

/** The score: {total (rounded once), cities: [{name, parts: {part: sum over the turns}, total}], parts: {part: sum},
 *  vocation (vocations(), with `points` what the cities as they are now would add to the points so far)}. The part
 *  `vocation` scores when the game is over: until then it is 0 and `vocation.points` is a forecast. It belongs to no
 *  city, so the cities' totals leave it out. */
export function score(game) {
  const cities = game.cities.map((c) => ({ name: c.name, parts: Object.fromEntries(ALL_PARTS.map((p) => [p, 0])), total: 0 }));
  const parts = Object.fromEntries(ALL_PARTS.map((p) => [p, 0]));
  for (const turn of game.points) {
    turn.forEach((pp, k) => {
      for (const p of ALL_TURN_PARTS) {
        cities[k].parts[p] += pp[p];
        parts[p] += pp[p];
      }
      cities[k].total += turnPoints(pp);
    });
  }
  const vocation = vocations(game, turnPoints(parts));
  if (vocation && game.over) parts.vocation = vocation.points;
  return { total: Math.round(ALL_PARTS.reduce((s, p) => s + parts[p], 0)), cities, parts, vocation };
}

/** Every hex the player holds. */
export const territory = (game) => new Set(game.held.keys());

/** The wonders inside `cells` (a Set), each once, in wonders.json's order. */
export function wondersIn(data, cells) {
  const out = new Set();
  for (const c of cells) for (const wd of data.wondersAt.get(c) || []) out.add(wd);
  return [...out];
}

/** How many CLASSES the Heritage victory of `game` asks for: VICTORY_CLASSES or, in a daily game under regionVictory
 *  rules, as many as the community of the day has if fewer (E727). */
export const victoryNeed = (game) => (game.rules.regionVictory && game.region != null
  ? Math.min(VICTORY_CLASSES, game.data.classesIn(game.region).length) : VICTORY_CLASSES);

/** The Heritage victory of `game` (E380, E727): {won, classes: the CLASSES its territory reached, in their order, need
 *  (victoryNeed)}. */
export function heritageVictory(game) {
  const need = victoryNeed(game);
  if (game.data.scenario) return { won: false, classes: [], need }; // off in a scenario (A353)
  const got = new Set(wondersIn(game.data, territory(game)).map((wd) => wd.rule));
  const classes = CLASSES.filter((c) => got.has(c));
  return { won: classes.length >= need, classes, need };
}

// --- the game code (A131) ---------------------------------------------------------------------------------------------

export const cellCode = (cell) => cell.toString(36).padStart(CELL_DIGITS, "0");

/** The game's code: P6-<id>-<d<day>|l>-<turn 1>.<turn 2>…, the empty turns at the end left out; a turn is its foundings
 *  and picks, or one exploration `x<cell>` (before the first city, under freeScout rules, the exploration first and
 *  then the turn's foundings, E729). A game not over writes its turns up to the one being played, under its version. */
export function encode(game) {
  const head = `${game.version}-${game.data.id}-${game.mode === "daily" ? `d${game.day}` : "l"}`;
  const turns = game.moves.slice(0, game.over ? TURNS : game.turn + 1).map((m) => m.join(""));
  while (turns.length && !turns.at(-1)) turns.pop();
  return turns.length ? `${head}-${turns.join(".")}` : head;
}

const CODE = /^([A-Za-z0-9]+)-([0-9a-z]+)-(d[1-9]\d*|l)(?:-([0-9a-z.]*))?$/;
const MOVE = new RegExp(`^([fabcxg])([0-9a-z]{${CELL_DIGITS}})$`);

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

/** The id of the data a game code was made on (its second field), or null for what is not a code. */
export const codeDataId = (code) => CODE.exec(String(code || "").trim())?.[2] ?? null;

/**
 * A game from its code, every move played again through the rules of its version (RULES): {game, warning} or {error}.
 * `ended` is how many turns were over (a shared code: all of them). error: "format" (not a code), "version" (a rules
 * version neither current nor LEGACY) or "illegal" (a move the rules refuse); warning: "rules" when the code is of
 * LEGACY rules (its score is theirs), else "data" when it was made on other data (its score is on today's data).
 */
export function decode(data, code, { ended = TURNS } = {}) {
  const m = CODE.exec(String(code || "").trim());
  if (!m) return { error: "format" };
  if (m[1] !== VERSION && !LEGACY.includes(m[1])) return { error: "version" };
  // A scenario's code is played only on the data it was made on: another id may be today's game (A353).
  if (data.scenario && m[2] !== data.id) return { error: "scenarioData" };
  const daily = m[3][0] === "d";
  const game = newGame(data, daily ? "daily" : "free", daily ? Number(m[3].slice(1)) : null, AS[m[1]] || m[1]);
  const turns = m[4] ? m[4].split(".") : [];
  if (turns.length > TURNS || turns.length > ended + 1 || ended > TURNS) return { error: "format" };
  for (let k = 0; k < Math.max(ended, turns.length) && !game.governor; k++) {
    const seg = turns[k] || "";
    if (seg.length % (CELL_DIGITS + 1)) return { error: "format" };
    for (let p = 0; p < seg.length; p += CELL_DIGITS + 1) {
      const mv = MOVE.exec(seg.slice(p, p + CELL_DIGITS + 1));
      if (!mv || ("xg".includes(mv[1]) && m[1] === "P1")) return { error: "format" }; // P1 had no explorer nor governor
      if (game.governor) return { error: "illegal" }; // the hand-over is the last move
      // An exploration is the whole turn, or opens it when it is free (E729).
      if (mv[1] === "x" && seg.length > CELL_DIGITS + 1 && !(p === 0 && scoutFree(game))) return { error: "illegal" };
      const cell = parseInt(mv[2], 36);
      const err = mv[1] === "f" ? found(game, cell) : mv[1] === "x" ? explore(game, cell)
        : mv[1] === "g" ? govern(game, ADVISORS[cell]) : pick(game, LETTER.indexOf(mv[1]), cell);
      if (err) return { error: "illegal" };
    }
    if (game.governor && turns.slice(k + 1).some(Boolean)) return { error: "illegal" };
    if (k < ended && !game.over) endTurn(game);
  }
  return { game, warning: m[1] !== VERSION ? "rules" : m[2] === data.id ? null : "data" };
}

// --- the advisors (A134) ----------------------------------------------------------------------------------------------

export { matchLines }; // partidaBase.js

/** The advisors' lines on `cities` (in founding order; each one's territory as founded): for each city and each advisor
 *  of `docs` ([{key, doc}], a doc null when it did not load), its first line about the city's place that it has not
 *  said about an earlier city. `stateOf`: a cell's world state. [{k (the city's index), key, doc, line}] */
export function foundingVoices(docs, cities, stateOf) {
  const used = new Set(), out = [];
  cities.forEach((c, k) => {
    const cells = new Set(c.cells.slice(0, c.start));
    for (const { key, doc } of docs) {
      const line = doc?.lines && matchLines(doc.lines, cells, stateOf(c.cell)).find((l) => !used.has(`${key}|${l.id}`));
      if (!line) continue;
      used.add(`${key}|${line.id}`);
      out.push({ k, key, doc, line });
    }
  });
  return out;
}

// --- the advisors' own games (E513) -------------------------------------------------------------------------------

const played = new WeakMap(); // a finished game → its advisors' games

/** The community the advisors play in: the daily one, else the free game's first city's (null: none founded). */
export const advisorRegion = (game) => game.region ?? (game.cities[0] ? game.data.regionOf(game.cities[0].cell) : null);

/** Each advisor's own game of a finished `game`: the same mode and day, all three cities founded in turn 1 in the
 *  game's community, every turn played its way. [{key, game, score, victory}], [] while the game is under way or
 *  when a free game founded nothing. */
export function advisorGames(game) {
  if (!game.over || game.data.scenario) return [];
  if (!played.has(game)) {
    const region = advisorRegion(game);
    played.set(game, region == null ? [] : ADVISORS.map((key) => {
      const a = newGame(game.data, game.mode, game.day, game.version); // the same rules as the game they are set beside
      play(a, key, region);
      return { key, game: a, score: score(a), victory: heritageVictory(a).won };
    }));
  }
  return played.get(game);
}

/** The game drawn hatched beside a finished one (A213): advisor `key`'s when it is toggled on, else the passed `rival`'s
 *  ({game} or null), else none. */
export const ghostGame = (games, key, rival) => games.find((a) => a.key === key)?.game || rival?.game || null;

/** How many advisors' games score less than `game`. */
export const advisorsBeaten = (game) => {
  const mine = score(game).total;
  return advisorGames(game).filter((a) => mine > a.score.total).length;
};

// The advisor's name and how it plays, one sentence each (E512, E728); before P4, the measures per resident.
const STYLE_TEXT = {
  land: () => t("game.pt.style.land"),
  economy: () => t("game.pt.style.economy"),
  knowledge: () => t("game.pt.style.knowledge"),
  culture: () => t("game.pt.style.culture"),
  people: () => t("game.pt.style.people"),
};
/** How advisor `key` plays under `rules`, in one sentence. */
export const styleSentence = (key, rules = CURRENT) => (!rules.totals && PER_RESIDENT[key] ? t(`game.pt.styleRes.${key}`) : STYLE_TEXT[key]());

/** The game set beside the advisors' games: how many it beats, then one sentence per advisor with one rounded figure
 *  (the exact totals are in the list). */
export function comparisonSentences(game, lang) {
  const games = advisorGames(game);
  if (!games.length) return [];
  const mine = score(game).total, beaten = advisorsBeaten(game);
  const out = [beaten ? t("game.pt.adv.beat", { n: beaten, x: numberWords(beaten, lang) }) : t("game.pt.adv.beatNone")];
  for (const a of games) {
    const name = t(`adv.${a.key}.name`), diff = mine - a.score.total, n = Math.abs(diff);
    if (!diff) out.push(t("game.pt.adv.tie", { name }));
    else out.push(t(diff > 0 ? "game.pt.adv.ahead" : "game.pt.adv.behind", { name, n, x: approx(n, lang) }));
  }
  return out;
}

// --- what the tab says ------------------------------------------------------------------------------------------------

/** The year the province GDP per inhabitant is read for in `year`, and whether it is an earlier one (the last
 *  published). */
export function goldYear(data, fips, year) {
  const row = data.part.gdp_pc?.[fips] || {}; // a scenario has none
  const years = Object.keys(row).map(Number).filter((y) => y <= year);
  const y = years.length ? Math.max(...years) : null;
  return { year: y, value: y == null ? null : row[String(y)], last: y != null && y < year };
}

// A hex a governing advisor took, with one rounded figure of its measure (Cultura's are told by their patrimonio, as
// the default's). null when the figure would be nothing: the line then says why the hex is worth having otherwise.
// Since P4 every measure is a count of people (E728); before it three were shares per resident (game.pt.log.govRes).
const count = (v, lang) => v >= 1 && { x: approx(v, lang) };
const GOVERNED = { land: count, economy: count, knowledge: (v, lang) => v >= 1 && { x: approx(v, lang, { feminine: true }) }, people: count };
const GOVERNED_RES = {
  land: (v, lang) => v > 0 && { x: approxPct(v, lang) },
  economy: (v, lang) => v > 0 && { x: approxPct(v, lang) },
  knowledge: (v, lang) => v > 0 && { x: approx(1000 * v, lang, { feminine: true }) },
};

/** The log line of an entry: the explorer's trip, or a hex joining a city. */
export function logLine(game, entry, lang) {
  if (entry.scout) return t("game.pt.log.explore", { name: game.data.nameOf(entry.cell) });
  const name = game.cities[entry.k].name, w = entry.why, res = !game.rules.totals && GOVERNED_RES[entry.by];
  const v = entry.by && measureOf(entry.by, game.rules)(game.data, [entry.cell], yearOf(entry.turn, game.data));
  const gov = (res || GOVERNED[entry.by])?.(v, lang);
  if (gov) return t(`game.pt.log.${res ? "govRes" : "gov"}.${entry.by}`, { name, hex: game.data.nameOf(entry.cell), ...gov });
  if (w.kind === "heritage") return t("game.pt.log.heritage", { name, n: w.n });
  if (w.kind === "castles") return t("game.pt.log.castles", { name, what: w.name });
  if (w.kind === "museums") return t("game.pt.log.museums", { name, what: w.name });
  if (w.kind === "fiestas") return t("game.pt.log.fiestas", { name, what: w.name });
  if (w.kind === "picked") return t("game.pt.log.picked", { name });
  return t(`game.pt.log.${w.kind}`, { name }); // people, growth, leastLoss or none
}

/** City k's sentences in the year being played (the last, once the game is over): its residents, the change since it
 *  was founded (the territory it was founded with, in that year) and its province's gold. */
export function citySentences(game, k, lang) {
  const { data } = game, c = game.cities[k];
  const year = playYear(game);
  const now = territoryYields(data, c.cells, year).people;
  const founded = yearOf(c.founded, data);
  // Today's game: the city as founded. A scenario's: the same hexes in the census it was founded in, so the change is
  // people, not the land taken since (its suffix "1900").
  const sc = data.scenario || "";
  const was = territoryYields(data, sc ? c.cells : c.cells.slice(0, c.start), founded).people;
  // «casi cuatro millones de habitantes»: a Madrid of today's game, or most cities of 1991.
  const out = [now ? deMillions(t("game.pt.s.people", { name: c.name, n: approx(now, lang), year })) : t("game.pt.s.empty", { name: c.name })];
  const change = now - was;
  if (year > founded) {
    out.push(change === 0 ? t(`game.pt.s.same${sc}`, { year: founded })
      : t(`game.pt.s.${change > 0 ? "more" : "fewer"}${sc}`, { n: approx(Math.abs(change), lang), year: founded }));
  }
  const prov = data.provinceOf(c.cell), g = goldYear(data, prov?.fips, year);
  if (g.value != null) {
    out.push(t(g.last ? "game.pt.s.goldLast" : "game.pt.s.gold", { province: prov.name, n: approx(g.value, lang), year: g.year }));
  }
  return out;
}

/** The verdict at the end: the Heritage victory, or how far it was; `shared`: someone else's game, in the third
 *  person. */
export function verdict(game, shared = false, lang = "es") {
  if (game.data.scenario) return objectiveSentence(game, shared, lang);
  const v = heritageVictory(game), n = v.classes.length, say = (k, vars) => t(`game.pt.${shared ? "shared" : "s"}.${k}`, vars);
  if (v.won) return n === CLASSES.length ? say("victoryAll") : say("victory", { n, x: numberWords(n, lang) });
  if (!n) return say("noWonders");
  return say(`short${n}`, { n: v.need - n, x: numberWords(v.need - n, lang) }); // what it has, and how many more it needs
}

/** What the Heritage victory of a daily game asks for in its community (E727), one sentence with the region's name. */
export function victoryNeedSentence(game, region, lang) {
  const n = game.data.classesIn(game.region).length;
  return n > VICTORY_CLASSES ? t("game.pt.rule.victoryAll", { region, x: numberWords(VICTORY_CLASSES, lang) })
    : t("game.pt.rule.victoryFew", { region, n, x: numberWords(n, lang) });
}

// --- the scenario's goal (A353) ----------------------------------------------------------------------------------

/** «Crecer más que España», a game convention: the final territory's share of Spain's residents in the last census
 *  against the same hexes' share in the first. {first, last (years), then, now (‱, unrounded), people: {then, now},
 *  grew, ratio (now ÷ then; null when the hexes had nobody)}. */
export function objective(game) {
  const { data } = game, cells = [...territory(game)], first = yearOf(0, data), last = yearOf(TURNS - 1, data);
  const people = { then: territoryYields(data, cells, first).people, now: territoryYields(data, cells, last).people };
  const then = perMyriad(people.then, data.spainPop(first)), now = perMyriad(people.now, data.spainPop(last));
  return { first, last, then, now, people, grew: now > then, ratio: then ? now / then : null };
}

/** The goal in one sentence with one rounded figure (A128, A129): the territory's share of Spain at the end as a
 *  percentage of the same hexes' share at the start («el 140 %»); `shared`: someone else's game. */
export function objectiveSentence(game, shared = false, lang = "es") {
  const o = objective(game), who = shared ? "shared" : "s";
  if (o.ratio == null) return t(`game.pt.${who}.goalNone`);
  return t(`game.pt.${who}.${o.grew ? "goalMet" : "goalMissed"}`, { x: approxPct(o.ratio, lang), last: o.last, first: o.first });
}

/** What a border pick of city k says: what hex `cell` would add each turn, its entorno and the change in the city's
 *  oficios included, one rounded figure; what it would take off when it drops a trade worth more than it brings. */
export function growthSentence(game, cell, lang, k = null) {
  const x = hexGain(game, cell, k), key = x < 0 ? "game.pt.s.shrink" : "game.pt.s.grow", v = Math.abs(x);
  if (v < 1) return t(`${key}Less`);
  return v < 2 ? t(`${key}One`) : t(key, { n: approx(v, lang) });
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
  return people ? deMillions(t("game.pt.s.previewPeople", { n: approx(people, lang), year })) : t("game.pt.s.previewEmpty");
}

/** What sending the explorer to `cell` would show: how many hexes not known yet, at the cost of the turn or, before
 *  the first city, for free (E729). */
export function exploreSentence(game, cell) {
  const n = revealed(game.data, cell).filter((c) => !isKnown(game, c)).length;
  return t(scoutFree(game) ? "game.pt.s.explorePreviewFree" : "game.pt.s.explorePreview", { n });
}

/** The trades each city gained or lost, turn by turn (E659): [{turn, k, trade, on}], a city's first turn counting
 *  every trade it starts above Spain in. */
export function oficiosEvents(game) {
  const out = [];
  game.trades.forEach((cities, turn) => cities.forEach((now, k) => {
    const was = turn ? game.trades[turn - 1][k] || [] : [];
    for (const trade of was) if (!now.includes(trade)) out.push({ turn, k, trade, on: false });
    for (const trade of now) if (!was.includes(trade)) out.push({ turn, k, trade, on: true });
  }));
  return out;
}

/** The log lines of the oficios: [{turn, text}] in turn order. */
export const oficiosLog = (game) => oficiosEvents(game).map((e) => ({ turn: e.turn, text: O.logSentence(game.cities[e.k].name, e.trade, e.on) }));

/** What the trades of a city or a site say (E659): the bar's sentence, then a line per trade above Spain. */
export const oficiosSentences = (data, cells, lang) => [O.mixSentence(data, cells, lang), ...O.bonusLines(data, cells)].filter(Boolean);

/** Every sentence of running prose the tab shows for a game (the figures in chips, tables and the «Cifras exactas y
 *  fuentes» fold apart), so the copy rules can be tested (A132): the cities' sentences and trades, the log and the
 *  verdict (`shared`: in the third person). */
export function prose(game, lang, shared = false) {
  const out = [];
  game.cities.forEach((c, k) => out.push(...citySentences(game, k, lang), ...oficiosSentences(game.data, c.cells, lang)));
  for (const e of game.log) out.push(logLine(game, e, lang));
  for (const e of oficiosLog(game)) out.push(e.text);
  if (game.over) out.push(verdict(game, shared, lang));
  if (game.over && !shared) out.push(...comparisonSentences(game, lang));
  return out;
}

/** The figures the entorno's rule paragraph (game.pt.rule.entorno) fills in, from the rule's own constants and the
 *  rivers of the map (E504, E506). */
export const entornoRuleVars = (data, lang) => ({
  pct: ENTORNO_PCT, most: ENTORNO.length * ENTORNO_PCT, km: ON_KM,
  rivers: new Intl.ListFormat(lang, { type: "conjunction" }).format(data.riverNames()),
});

/** The figures of the vocations' paragraph in the rules (E765). */
export const vocationRuleVars = (lang) => ({ two: pctText(VOCATION.two, lang), three: pctText(VOCATION.three, lang) });

/** The figures the diminishing returns paragraph (game.pt.rule.diminish) fills in: DIMINISH.at and two hexes above
 *  it, four and sixteen times as much, with what they count for. */
export function diminishRuleVars(lang) {
  const [x1, x2] = [4, 16].map((n) => n * DIMINISH.at);
  return { at: num(DIMINISH.at, null, lang), x1: num(x1, null, lang), y1: num(Math.round(saturated(x1)), null, lang), x2: num(x2, null, lang), y2: num(Math.round(saturated(x2)), null, lang) };
}

/** A ‱ figure as a chip writes it: one decimal below ten, whole above; a loss (a border hex that drops a trade,
 *  oficiosGain) with the minus sign, as the chip writes it. */
export function myriadText(x, lang) {
  const a = Math.abs(x), r = a < 10 ? Math.round(a * 10) / 10 : Math.round(a);
  return (x < 0 && r ? "\u2212" : "") + num(r, a < 10 ? 1 : null, lang);
}

/** What a finished game shares: the title (with its explorations), the score, the victory, a line of parts, who
 *  governed, how many advisors it beat, the `extra` lines (the mark, nota.js), the link. No place (E246). */
export function shareText(game, s, url, extra = []) {
  const v = heritageVictory(game), n = scouts(game).length, sc = game.data.scenario;
  const key = `game.pt.share.${game.mode === "daily" ? "daily" : "free"}${sc ? sc : ""}`;
  const title = t(key, { n: game.day });
  const head = n ? t("game.pt.share.explored", { head: title, n }) : title;
  const gov = game.governor && t("game.pt.share.gov", { name: t(`adv.${game.governor}.name`), year: yearOf(game.governedAt, game.data) });
  const adv = advisorGames(game).length && t("game.pt.share.adv", { n: advisorsBeaten(game), max: ADVISORS.length });
  const won = v.won ? ` · ${t("game.pt.victory")}` : sc && objective(game).grew ? ` · ${t("game.pt.goal")}` : "";
  return [head, t("game.pt.share.score", { n: s.total }) + won,
    partsOf(game.data, game.rules).map((p) => `${EMOJI[p]} ${Math.round(s.parts[p])}`).join(" "), gov, adv, ...extra, url].filter(Boolean).join("\n");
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

export const NO_STATS = Object.freeze({ played: 0, won: 0, governed: 0, lastDay: 0 });

/** The daily stats after a game of `day` ends (once per day). A game handed to an advisor counts as played and
 *  governed, never as won (E514). */
export function recordResult(stats, day, won, governed = false) {
  const s = { ...NO_STATS, ...stats };
  if (s.lastDay === day) return s;
  return { played: s.played + 1, won: s.won + (won && !governed ? 1 : 0), governed: s.governed + (governed ? 1 : 0), lastDay: day };
}
