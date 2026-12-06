// The best «Tres ciudades» game the search finds in a community (or in all of Spain, for the free game), the reference
// a finished game is compared with (nota.js; DECISIONS A208, E508). It only plays games through partida.js, the same
// rules the tab plays, so it copies none of them: pipeline/build/spain_partida_mejor.py runs it in node and keeps each
// community's game code in partida_mejor.json. A community's games are daily games of its first day (P.regionDay), so
// they grow inside it as the daily game does (A446, E725); the free game's are free games.
//
// A heuristic, not an optimum: all three cities are founded in turn 1 (a later founding always scores less, E373); each
// turn every city takes the border hex a chooser names; the founding hexes come from the best single-city games, the
// best triple of them whose territories never meet, the best triples among the top ones, a sequential pick and a local
// search around the best so far; then, for the vocations (E765), the triples among the best single-city games of each
// vocation, grown so that the cities keep different ones. The best game wins on unrounded points, then on the lower code.
import * as P from "./partida.js";

export const TOP = 15; // every triple among this many of the best single-city games
export const SEQ_POOL = 200; // the sequential pick tries this many of the best single-city games for cities 2 and 3
export const ROUNDS = 20; // the local search stops after this many rounds that improve
export const PER_VOCATION = 6; // the vocations' triples try this many of the best single-city games of each vocation
const EPS = 1e-9;

const landNeighbours = (data, c) => {
  const out = [];
  for (let d = 0; d < 6; d++) {
    const j = data.grid.neighbour(c, d);
    if (data.isLand(j)) out.push(j);
  }
  return out;
};

// The border hex of city k that a chooser takes in `year`, skipping those in `taken` (another city's this turn); on a
// tie the lower cell, as frontier() lists them in cell order. -1 when there is none.
function bestBy(game, k, taken, value) {
  let best = -1, bv = -Infinity;
  for (const c of P.frontier(game, k)) {
    if (taken.has(c)) continue;
    const v = value(c);
    if (v > bv) [best, bv] = [c, v];
  }
  return best;
}

/** Chooser: the border hex with the most points this turn, entorno and the change in the city's oficios included (the
 *  figure the map writes on the border, P.hexGain). `year` is the turn's, which hexGain reads from the game. */
export const mostPoints = (game, k, taken) => bestBy(game, k, taken, (c) => P.hexGain(game, c, k));

/** Chooser: the border hex c with the most L·hp(c) + (L−1)·max hp(j), L the turns left, hp the points with entorno
 *  and the city's oficios (P.hexGain for city k, each hex measured on the city as it is now) and j a land neighbour of
 *  c that a city may take (P.canTake: not held and, in a fenced daily game, in its community), not on the border and
 *  not taken this turn: what c scores until the end, plus the best hex it opens. */
export function lookahead(game, k, taken) {
  const { data } = game, left = P.TURNS - game.turn, border = new Set(P.frontier(game, k));
  return bestBy(game, k, taken, (c) => {
    let open = 0;
    for (const j of landNeighbours(data, c)) {
      if (P.canTake(game, j) && !border.has(j) && !taken.has(j)) open = Math.max(open, P.hexGain(game, j, k));
    }
    return left * P.hexGain(game, c, k) + (left - 1) * open;
  });
}

/** How many different vocations the cities would have with hex `c` in city k (E765). */
function distinctWith(game, k, c) {
  const list = game.cities.map((city, j) => P.vocationOf(game.data, j === k ? [...city.cells, c] : city.cells, game.region));
  return new Set(list.filter(Boolean)).size;
}

/** Chooser: lookahead among the border hexes that leave the cities with the most different vocations (E765), so a
 *  city never grows out of a vocation the plan needs for a hex worth a little more this turn. */
export function vocational(game, k, taken) {
  const border = P.frontier(game, k).filter((c) => !taken.has(c));
  if (!border.length) return -1;
  const kinds = new Map(border.map((c) => [c, distinctWith(game, k, c)])), most = Math.max(...kinds.values());
  const out = new Set(border.filter((c) => kinds.get(c) < most));
  return lookahead(game, k, new Set([...taken, ...out]));
}

export const CHOOSERS = Object.freeze({ mostPoints, lookahead });

/** Play `game` to its end, every city taking at each turn's end the hex `choose(game, k, taken, year)` names (a city
 *  whose chooser names none takes its default). Returns the game. */
export function autoplay(game, choose) {
  while (!game.over) {
    const year = P.playYear(game), taken = new Set();
    game.cities.forEach((_, k) => {
      const c = choose(game, k, taken, year);
      if (c >= 0 && !P.pick(game, k, c)) taken.add(c);
    });
    P.endTurn(game);
  }
  return game;
}

/** The unrounded points of a game: what the search compares. */
export function rawPoints(game) {
  const { parts } = P.score(game);
  return P.PARTS.reduce((s, p) => s + parts[p], 0);
}

/** A game of community `region` (a daily game of P.regionDay; null: a free game) with cities founded on `founders` in
 *  turn 1, in that order, played by `choose`: {game, raw}, or null when a founding is refused (a hex another city
 *  already holds). */
export function play(data, founders, choose, region = null) {
  const game = region == null ? P.newGame(data, "free") : P.newGame(data, "daily", P.regionDay(region));
  for (const c of founders) if (P.found(game, c)) return null;
  autoplay(game, choose);
  return { game, raw: rawPoints(game) };
}

/** The hexes a city may be founded on: the community's land (`region`, an INE code), or all land when null. */
export const candidates = (data, region) => data.cells.filter((c) => region == null || data.regionOf(c) === region);

/** One single-city game of community `region` (null: free) per candidate hex: [{cell, raw, cells (its territory, a
 *  Set)}], the most points first (then the lower cell). */
export function soloGames(data, cells, choose, region = null) {
  return cells.map((cell) => {
    const r = play(data, [cell], choose, region);
    return { cell, raw: r.raw, cells: P.territory(r.game) };
  }).sort((a, b) => b.raw - a.raw || a.cell - b.cell);
}

const apart = (a, b) => {
  for (const c of a.cells) if (b.cells.has(c)) return false;
  return true;
};

/** The three single-city games whose territories share no hex and add up to the most (branch and bound over `solo`,
 *  sorted as soloGames sorts it): {cells: [three founding hexes], sum} or null. */
export function bestDisjoint(solo) {
  let best = null;
  const n = solo.length;
  for (let i = 0; i < n; i++) {
    if (best && 3 * solo[i].raw <= best.sum) break;
    for (let j = i + 1; j < n; j++) {
      if (best && solo[i].raw + 2 * solo[j].raw <= best.sum) break;
      if (!apart(solo[i], solo[j])) continue;
      for (let k = j + 1; k < n; k++) {
        const sum = solo[i].raw + solo[j].raw + solo[k].raw;
        if (best && sum <= best.sum) break;
        if (apart(solo[i], solo[k]) && apart(solo[j], solo[k])) {
          best = { cells: [solo[i].cell, solo[j].cell, solo[k].cell], sum };
          break;
        }
      }
    }
  }
  return best;
}

/** The best game the search finds with the cities founded in community `region` (null: anywhere on land, the free
 *  game's reference): {code, total, game}. */
export function bestGame(data, region = null) {
  const cells = candidates(data, region), inside = new Set(cells);
  let best = null;
  const consider = (r) => {
    if (!r) return;
    if (!best || r.raw > best.raw + EPS || (Math.abs(r.raw - best.raw) <= EPS && P.encode(r.game) < P.encode(best.game))) best = r;
  };
  // Every triple among `sites`, played by `choose`.
  const triples = (sites, choose) => {
    for (let i = 0; i < sites.length; i++) {
      for (let j = i + 1; j < sites.length; j++) for (let k = j + 1; k < sites.length; k++) consider(play(data, [sites[i], sites[j], sites[k]], choose, region));
    }
  };
  // Local search from the best so far: each founding hex moved to a neighbour in the community, in four orders.
  const climb = (choose) => {
    if (!best) return;
    let founders = best.game.cities.map((c) => c.cell), cur = play(data, founders, choose, region);
    for (let round = 0, improved = true; improved && round < ROUNDS; round++) {
      improved = false;
      for (let m = 0; m < P.CITIES; m++) {
        for (const j of landNeighbours(data, founders[m])) {
          if (!inside.has(j)) continue;
          const f = [...founders];
          f[m] = j;
          for (const order of [f, [f[1], f[0], f[2]], [f[2], f[1], f[0]], [f[0], f[2], f[1]]]) {
            const r = play(data, order, choose, region);
            if (r && (!cur || r.raw > cur.raw + EPS)) {
              [cur, founders, improved] = [r, order, true];
              consider(r);
            }
          }
        }
      }
    }
  };
  let solo = [];
  for (const choose of Object.values(CHOOSERS)) {
    solo = soloGames(data, cells, choose, region);
    const disjoint = bestDisjoint(solo);
    if (disjoint) consider(play(data, disjoint.cells, choose, region));
    // Sequential: city 1 the best on its own, then each next one the best with the ones before (none when every
    // pick is refused).
    const seq = solo.length ? [solo[0].cell] : [];
    for (let m = 1; seq.length === m && m < P.CITIES; m++) {
      let pickBest = null;
      for (const x of solo.slice(0, SEQ_POOL)) {
        const r = play(data, [...seq, x.cell], choose, region);
        if (r && (!pickBest || r.raw > pickBest.r.raw)) pickBest = { cell: x.cell, r };
      }
      if (!pickBest) break;
      seq.push(pickBest.cell);
      if (m === P.CITIES - 1) consider(pickBest.r);
    }
    triples(solo.slice(0, TOP).map((x) => x.cell), choose);
    climb(choose);
  }
  // The vocations (E765): the best single-city games of each vocation, every triple among them grown by the chooser
  // that keeps the cities' vocations apart, and a local search from the best so far with it. The triples above
  // come from the best sites, which tend to share a vocation.
  if (best?.game.rules.vocation && !data.scenario) {
    const n = new Map(), sites = [];
    for (const x of solo) {
      const v = P.vocationOf(data, [...x.cells], region);
      if (!v || (n.get(v) || 0) >= PER_VOCATION) continue;
      n.set(v, (n.get(v) || 0) + 1);
      sites.push(x.cell);
    }
    triples(sites, vocational);
    climb(vocational);
  }
  if (!best) throw new Error(`mejor.js: no reference for ${region == null ? "the free game" : `region ${region}`}: no three cities fit`);
  return { code: P.encode(best.game), total: P.score(best.game).total, game: best.game };
}
