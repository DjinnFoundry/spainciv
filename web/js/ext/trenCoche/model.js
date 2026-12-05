// «¿Tren o coche?» without the DOM (ext/trenCoche/index.js draws the lens, ext/rutas/index.js the train row and the
// game; tests/test_tren_coche_js.py runs this in node). tren_coche.json (pipeline/build/spain_tren_coche.py,
// docs/DATA_CONTRACTS.md) holds the train figures; the car comes from rutas.json's model (../rutas/model.js), so a
// car time here is always the one the route panel shows. Nothing is routed by train in the browser.
import { retrying } from "../../app/data.js";
import { t } from "../../i18n.js";
import { formatDuration } from "../../ui/lenses.js";
import { GAME_MIN_KM, anchorOf, dijkstra, roundMinutes, route } from "../rutas/model.js";

export const FILE = "tren_coche";
export const MADRID_CODE = "28079";
const cache = new WeakMap(); // app → {file: promise}

/** A data file for this app through `decode`, fetched once; null on failure. A failure (app.loadData's null, a
 *  rejection, a file `decode` turns down) is forgotten, so a retry fetches again. tren_coche.json and ida_vuelta.json
 *  (./idaVuelta.js) load through it. */
export function loadOnce(app, file, decode) {
  if (!cache.has(app)) cache.set(app, new Map());
  const files = cache.get(app);
  if (!files.has(file)) files.set(file, retrying(() => app.loadData(file).then(decode)));
  return files.get(file)().catch(() => null).then((got) => got ?? null);
}

/** tren_coche.json for this app, decoded (loadOnce). */
export const load = (app) => loadOnce(app, FILE, decode);

/** The file with its lookups: area by hex, pair by (area, area), the hexes whose best station is Madrid's, a station
 *  written as an index or a name. */
export function decode(doc) {
  if (!doc?.lens?.values || !doc.areas) return null;
  const areaByCell = new Map(doc.areas.map((a, k) => [a.cell, k]));
  const pairs = new Map(doc.pairs.a.map((a, k) => [`${a}|${doc.pairs.b[k]}`, k]));
  const b = doc.borrowed, borrowed = new Map(b.cells.map((c, k) => [c, [b.places[k], b.term[k]]]));
  const near = { to: new Set(doc.near_to), from: new Set(doc.near_from) };
  return { doc, areaByCell, pairs, borrowed, near, madridArea: doc.areas.findIndex((a) => a.cell === doc.madrid) };
}

/** A station of the file (an index into `stations`, or the name of a stop that is no shown station). */
export const stationName = (td, ref) => (typeof ref === "number" ? td.doc.stations[ref] : ref);

/** The lens's category from a train time (minutes) and a car time (seconds), as pipeline/build/spain_tren_coche.py's
 *  category(): both rounded as the map shows them, then their difference in the bands tie_min and wide_min; 6 when
 *  the hex's best station is Madrid's (`near`). */
export function category(td, trainMin, carS, near = false) {
  if (carS == null) return null;
  if (near) return 6;
  if (trainMin == null) return 5;
  const p = td.doc.params, d = roundMinutes(carS) - roundMinutes(trainMin * 60);
  if (Math.abs(d) < p.tie_min) return 2;
  const wide = Math.abs(d) > p.wide_min;
  return d > 0 ? (wide ? 0 : 1) : (wide ? 4 : 3);
}

/** Who gets there first: "train", "car" or "tie" (less than tie_min apart), on the figures the map shows. */
export function verdict(td, trainMin, carS) {
  const d = roundMinutes(carS) - roundMinutes(trainMin * 60);
  return Math.abs(d) < td.doc.params.tie_min ? "tie" : d > 0 ? "train" : "car";
}

/** A journey row of madrid_to / madrid_from as an object. */
const madridJourney = (td, row) => (row ? { min: row[0], dep: row[1], arr: row[2], changes: row[3],
  madrid: stationName(td, row[4]), legs: row[5] } : null);

/**
 * The train figure «De A a B» shows (DECISIONS E414), in this order:
 *   1. B is Madrid's hex: the lens «Horas a Madrid en tren» at A (train_to), unless A's best station is Madrid's;
 *   2. A is Madrid's hex: Madrid → B by the mirror rule (train_from), unless B's best station is Madrid's;
 *   3. A and B are the hexes of two other urban areas with a station: the pair table;
 *   4. else none.
 * → {kind: "to" | "from" | "pair", min (with the way to or from the station), station (A's or B's), journey: {min,
 *    dep, arr, changes, legs, madrid?, alight?}} or {none: "scope" | "noStation" | "near" | "noPair"}.
 */
export function trainFor(td, cellA, cellB) {
  const d = td.doc;
  if (cellB === d.madrid || cellA === d.madrid) {
    const to = cellB === d.madrid, cell = to ? cellA : cellB;
    const min = (to ? d.train_to : d.train_from)[cell], k = (to ? d.to_station : d.from_station)[cell];
    if (min == null) return { kind: to ? "to" : "from", none: "noStation" };
    if (td.near[to ? "to" : "from"].has(cell)) return { kind: to ? "to" : "from", none: "near" };
    return { kind: to ? "to" : "from", min, station: d.stations[k],
             journey: madridJourney(td, (to ? d.madrid_to : d.madrid_from)[k]) };
  }
  const a = td.areaByCell.get(cellA), b = td.areaByCell.get(cellB);
  if (a == null || b == null || a === b) return { none: "scope" };
  const k = td.pairs.get(`${a}|${b}`);
  if (k == null) return { kind: "pair", none: "noPair" };
  const p = d.pairs;
  return { kind: "pair", min: p.min[k], station: stationName(td, p.board[k]),
           journey: { min: clockMin(p.arr[k]) - clockMin(p.dep[k]), dep: p.dep[k], arr: p.arr[k],
                      changes: p.changes[k], legs: p.legs[k], alight: stationName(td, p.alight[k]) } };
}

/** "17:05" (or past midnight, "25:10") → minutes of the service day. */
export const clockMin = (s) => {
  const [h, m] = s.split(":").map(Number);
  return h * 60 + m;
};

/** The legs of a journey with their stations as names, without a walk to a station of the name the last leg arrived
 *  at (a Cercanías stop and the main station often share it). */
export function shownLegs(td, legs) {
  const out = [];
  for (const [label, a, b] of legs) {
    const to = stationName(td, b);
    if (label == null && out.length && out.at(-1)[2] === to) continue;
    out.push([label, stationName(td, a), to]);
  }
  return out;
}

/** The hex's tooltip lines: both times side by side and the station the train counts from (or why there is no train
 *  to compare), and where the car leaves from when the hex borrows a departure point. [] without a value. */
export function tipLines(td, cell, term) {
  const d = td.doc, car = d.car[cell];
  if (car == null) return [];
  const near = td.near.to.has(cell), train = near ? null : d.train_to[cell], out = [];
  out.push(train == null ? t("trenCoche.tip.carOnly", { car: formatDuration(roundMinutes(car)) })
    : t("trenCoche.tip.both", { train: formatDuration(roundMinutes(train * 60)), car: formatDuration(roundMinutes(car)) }));
  if (near) out.push(t("trenCoche.tip.near", { name: d.stations[d.to_station[cell]] }));
  if (train != null) out.push(t("trenCoche.tip.station", { name: d.stations[d.to_station[cell]] }));
  const b = td.borrowed.get(cell);
  if (b) out.push(t(b[1] ? "trenCoche.tip.borrowed.term" : "trenCoche.tip.borrowed", { place: b[1] ? term(b[0]) : b[0] }));
  return out;
}

/** The sentence of a verdict: no figure, or the tie's band (A128, A129). */
export const verdictText = (td, who) => t(`trenCoche.verdict.${who}`, { tie: td.doc.params.tie_min });

/** Why trainFor gives no train figure ({none, kind}), in one sentence. */
export const reasonText = (td, tr) => t(`trenCoche.none.${tr.none === "noStation" ? `noStation.${tr.kind}` : tr.none}`,
  { n: td.doc.areas.length - 1, km: td.doc.params.access_km });

/**
 * A pair for the game «¿Tren o coche?», drawn with rng(): two of `cities` ({id, name, cell, x, y}) that are urban areas
 * of the file, more than GAME_MIN_KM apart in a straight line, joined by road, with a train between them, and one of
 * the two ahead by at least params.game_margin of the slower time (shown figures). Every such pair is equally likely:
 * the draw picks ordered pairs at random until one qualifies, never `prev` (the last pair's k) when another can come
 * up. → {k, a, b, train (trainFor), carS, route, winner} or null.
 */
export function gamePair(td, net, cities, rng = Math.random, prev = null) {
  const n = td.doc.pairs.a.length, tries = 40 * n;
  for (let s = 0; s < tries; s++) {
    const k = Math.floor(rng() * n);
    const g = k === prev ? null : gameAt(td, net, cities, k);
    if (g) return g;
  }
  // A run of bad luck (or a fixed rng): every pair in turn, the first that qualifies.
  for (let k = 0; k < n; k++) {
    const g = k === prev ? null : gameAt(td, net, cities, k);
    if (g) return g;
  }
  return prev == null ? null : gameAt(td, net, cities, prev);
}

// Kept across draws: the cities by hex (per list) and each departure point's Dijkstra (per road model).
const byCellOf = new WeakMap(), runsOf = new WeakMap();
const memo = (map, key, make) => (map.has(key) ? map.get(key) : (map.set(key, make()), map.get(key)));

/** Pair k of the file as a game pair when it qualifies (gamePair's rule), else null. */
function gameAt(td, net, cities, k) {
  const p = td.doc.pairs, byCell = memo(byCellOf, cities, () => new Map(cities.map((c) => [c.cell, c])));
  const a = byCell.get(td.doc.areas[p.a[k]].cell), b = byCell.get(td.doc.areas[p.b[k]].cell);
  if (!a || !b || Math.hypot(a.x - b.x, a.y - b.y) <= GAME_MIN_KM) return null;
  const A = anchorOf(net, a.cell);
  if (!A) return null;
  const runs = memo(runsOf, net, () => new Map());
  if (!runs.has(A.k)) runs.set(A.k, dijkstra(net, A.k));
  const r = route(net, a.cell, b.cell, runs.get(A.k));
  if (!r || r.same || r.unreachable) return null;
  const winner = ahead(td, p.min[k], r.s);
  return winner ? { k, a, b, train: trainFor(td, a.cell, b.cell), carS: r.s, route: r, winner } : null;
}

/** "train" or "car" when one beats the other by game_margin of the slower time or more, else null. */
export function ahead(td, trainMin, carS) {
  const tm = roundMinutes(trainMin * 60), cm = roundMinutes(carS), slow = Math.max(tm, cm);
  if (slow <= 0 || slow - Math.min(tm, cm) < td.doc.params.game_margin * slow) return null;
  return tm < cm ? "train" : "car";
}

/** The game's answer: {right, winner}. */
export const rate = (choice, winner) => ({ right: choice === winner, winner });

// The game's sentences: one figure at most each (A128, A129); the times go in rows of their own.
export const questionText = (a, b) => t("trenCoche.game.question", { a, b });
export const revealText = (g) => t(`trenCoche.game.${g.right ? "right" : "wrong"}.${g.winner}`);
export const tallyText = (tally) => [t("trenCoche.game.tally.played", { n: tally.n }),
  t("trenCoche.game.tally.right", { n: tally.right })].join(" ");
