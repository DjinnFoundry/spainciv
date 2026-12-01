// The route lens's rules, without the DOM (ext/rutas/index.js draws them; tests/test_rutas_js.py runs them in node).
// rutas.json (pipeline/build/spain_rutas.py, docs/DATA_CONTRACTS.md) holds the driving time between the departure
// points of hexes up to `ring` hexes apart, each hop once (from < to); this module builds the hop graph both ways and
// runs Dijkstra over it: the time from one hex to every other, the route between two, the link values (#desde=,
// #hasta=), the rounding of a time, and the game's pairs and verdicts.
import { makeGrid } from "../../hex.js";

export const SCALE_MIN = 480; // the lens's colours end at 8 h (a map convention, said in the rules)
export const GAME_MIN_KM = 60; // the game's pairs are farther apart than this in a straight line
export const GAME_MAX_MIN = 720; // the game's slider: 0 to 12 h
export const GAME_STEP_MIN = 5;
export const BANDS = [[0.1, "clavado"], [0.25, "cerca"]]; // within 10 %, within 25 % (a game convention); else "lejos"
export const MAX_VIA = 8; // places named on the way

/** The hop graph of a rutas.json document (typed arrays, adjacency both ways, components). */
export function decode(doc, gridSpec) {
  const grid = makeGrid(gridSpec);
  const n = doc.cells.length, h = doc.hops.to.length;
  const index = new Map(doc.cells.map((c, k) => [c, k]));
  const from = new Int32Array(h);
  for (let i = 0, k = 0; i < n; i++) for (let c = 0; c < doc.hops.n[i]; c++) from[k++] = i;
  const deg = new Int32Array(n + 1);
  for (let k = 0; k < h; k++) {
    deg[from[k] + 1]++;
    deg[doc.hops.to[k] + 1]++;
  }
  for (let i = 0; i < n; i++) deg[i + 1] += deg[i];
  const start = deg.slice(), fill = deg.slice(0, n);
  const nb = new Int32Array(2 * h), hop = new Int32Array(2 * h);
  for (let k = 0; k < h; k++) {
    const a = from[k], b = doc.hops.to[k];
    nb[fill[a]] = b; hop[fill[a]++] = k;
    nb[fill[b]] = a; hop[fill[b]++] = k;
  }
  const comp = new Int32Array(n).fill(-1);
  for (let s = 0, id = 0; s < n; s++) {
    if (comp[s] >= 0) continue;
    const stack = [s];
    comp[s] = id;
    while (stack.length) {
      const u = stack.pop();
      for (let e = start[u]; e < start[u + 1]; e++) if (comp[nb[e]] < 0) { comp[nb[e]] = id; stack.push(nb[e]); }
    }
    id++;
  }
  const byCode = new Map();
  doc.cells.forEach((c, k) => {
    const code = doc.codes[doc.place[k]];
    if (code) byCode.set(code, c);
  });
  return {
    doc, grid, n, index, from, to: Int32Array.from(doc.hops.to), s: Int32Array.from(doc.hops.s),
    hm: Int32Array.from(doc.hops.hm), start, nb, hop, comp, byCode, term: new Set(doc.term),
    borrowed: new Map(Object.entries(doc.borrowed || {}).map(([c, b]) => [+c, b])),
  };
}

/** The departure point a hex uses: {k (its index in cells), borrowed (true when it is another hex's)}, or null. */
export function anchorOf(net, cell) {
  if (net.index.has(cell)) return { k: net.index.get(cell), borrowed: false };
  const b = net.borrowed.get(cell);
  return b == null ? null : { k: net.index.get(b), borrowed: true };
}

/** Dijkstra from cell index `src`: seconds and hectometres to every index (Infinity when no road), and the
 *  adjacency slot each was reached by (-1 for src and the unreached). */
export function dijkstra(net, src) {
  const dist = new Float64Array(net.n).fill(Infinity), hm = new Float64Array(net.n).fill(Infinity);
  const via = new Int32Array(net.n).fill(-1), done = new Uint8Array(net.n);
  const heap = new Heap();
  dist[src] = 0;
  hm[src] = 0;
  heap.push(0, src);
  while (heap.size) {
    const u = heap.pop();
    if (done[u]) continue;
    done[u] = 1;
    for (let e = net.start[u]; e < net.start[u + 1]; e++) {
      const v = net.nb[e], k = net.hop[e], d = dist[u] + net.s[k];
      if (d < dist[v]) {
        dist[v] = d;
        hm[v] = hm[u] + net.hm[k];
        via[v] = e;
        heap.push(d, v);
      }
    }
  }
  return { src, dist, hm, via };
}

/** A binary min-heap of (key, value) on growable typed arrays. */
class Heap {
  constructor() {
    this.keys = new Float64Array(1024);
    this.vals = new Int32Array(1024);
    this.size = 0;
  }
  push(key, val) {
    if (this.size === this.keys.length) {
      const k = new Float64Array(this.size * 2), v = new Int32Array(this.size * 2);
      k.set(this.keys); v.set(this.vals);
      this.keys = k; this.vals = v;
    }
    let i = this.size++;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (this.keys[p] <= key) break;
      this.keys[i] = this.keys[p]; this.vals[i] = this.vals[p];
      i = p;
    }
    this.keys[i] = key; this.vals[i] = val;
  }
  pop() {
    const top = this.vals[0], key = this.keys[--this.size], val = this.vals[this.size];
    let i = 0;
    for (;;) {
      let c = 2 * i + 1;
      if (c >= this.size) break;
      if (c + 1 < this.size && this.keys[c + 1] < this.keys[c]) c++;
      if (this.keys[c] >= key) break;
      this.keys[i] = this.keys[c]; this.vals[i] = this.vals[c];
      i = c;
    }
    this.keys[i] = key; this.vals[i] = val;
    return top;
  }
}

/** The hexes a hop crosses, from cells[a] to cells[b] (a and b its two ends, either way round). */
export function hopCells(net, k, a) {
  const chain = [net.doc.cells[net.from[k]]];
  for (const d of net.doc.hops.via[k]) chain.push(net.grid.neighbour(chain[chain.length - 1], +d));
  return net.from[k] === a ? chain : chain.reverse();
}

/** The hops (adjacency slots) of the path to index t of a dijkstra() result, in order from its source. */
function slots(net, res, t) {
  const out = [];
  for (let v = t; v !== res.src; v = otherEnd(net, res.via[v])) out.push(res.via[v]);
  return out.reverse();
}
// Slot e leads to nb[e]; the index it leaves from is the other end of its hop.
const otherEnd = (net, e) => {
  const k = net.hop[e];
  return net.from[k] === net.nb[e] ? net.to[k] : net.from[k];
};

/** A place of rutas.json split into its name and province: "Calatayud (Zaragoza)" → {name: "Calatayud", province:
 *  "Zaragoza"}; a municipality named as its province ("Madrid") has province null. */
export function splitPlace(place) {
  const m = /^(.*) \(([^()]+)\)$/.exec(place);
  return m ? { name: m[1], province: m[2] } : { name: place, province: null };
}

/** A place's name as the panel says it: a hex without a municipal capital goes through term({name, province, place})
 *  («término de …»), the others as rutas.json has them. */
export const placeName = (net, k, term) => {
  const place = net.doc.places[net.doc.place[k]];
  return net.term.has(k) ? term({ ...splitPlace(place), place }) : place;
};

/**
 * The route between two hexes: {same} when they share a departure point (or two points in one place, or 0 s apart;
 * sameCell when they are one hex),
 * {unreachable} when no road joins them (a sea between), else {s, m, chain (hexes from A's departure point to B's),
 * refs (the two with most km), via (place indices on the way, at most MAX_VIA: viaStops), a, b (the indices of the
 * departure points), borrowedA, borrowedB}.
 */
export function route(net, cellA, cellB, res = null) {
  const A = anchorOf(net, cellA), B = anchorOf(net, cellB);
  if (!A || !B) return null;
  const base = { a: A.k, b: B.k, borrowedA: A.borrowed, borrowedB: B.borrowed };
  const at = net.doc.at, onePlace = at && at[2 * A.k] === at[2 * B.k] && at[2 * A.k + 1] === at[2 * B.k + 1];
  if (cellA === cellB || A.k === B.k || onePlace) {
    return { ...base, same: true, sameCell: cellA === cellB };
  }
  const r = res && res.src === A.k ? res : dijkstra(net, A.k);
  if (!Number.isFinite(r.dist[B.k])) return { ...base, unreachable: true };
  if (r.dist[B.k] === 0) return { ...base, same: true, sameCell: false };
  const chain = [net.doc.cells[A.k]], km = new Map(), stops = [];
  let here = A.k;
  for (const e of slots(net, r, B.k)) {
    const k = net.hop[e];
    chain.push(...hopCells(net, k, here).slice(1));
    const ref = net.doc.hops.ref[k];
    if (ref) km.set(ref, (km.get(ref) || 0) + net.hm[k]);
    here = net.nb[e];
    if (here !== B.k) stops.push(here);
  }
  const refs = [...km].sort((x, y) => y[1] - x[1] || x[0] - y[0]).slice(0, 2).map(([ref]) => net.doc.refs[ref]);
  return { ...base, s: r.dist[B.k], m: r.hm[B.k] * 100, chain, refs, via: viaStops(net, stops, A.k, B.k) };
}

/** The places named on the way, at most MAX_VIA, in order: the departure points with a municipal capital first (a
 *  «término de» fills in only when there are fewer of those), and never a place named as the one before it or as
 *  either end (two hexes can be in one municipality). */
export function viaStops(net, stops, a, b) {
  const name = (k) => net.doc.place[k]; // a término and the capital of its municipality share their place
  const ends = new Set([name(a), name(b)]);
  const named = stops.filter((k) => !ends.has(name(k)));
  const caps = named.filter((k) => !net.term.has(k));
  let pick = caps;
  if (caps.length < MAX_VIA) {
    const fill = new Set(spread(named.filter((k) => net.term.has(k)), MAX_VIA - caps.length));
    pick = named.filter((k) => !net.term.has(k) || fill.has(k));
  }
  const out = [];
  for (const k of spread(pick, MAX_VIA)) if (!out.length || name(out[out.length - 1]) !== name(k)) out.push(k);
  return out;
}

/** At most `max` items of a list, evenly spread, its order kept. */
export function spread(list, max) {
  if (list.length <= max) return list;
  return Array.from({ length: max }, (_, i) => list[Math.round(((i + 0.5) * list.length) / max - 0.5)]);
}

/** The minutes shown for a time in seconds: whole minutes under an hour, rounded to 5 from an hour up. */
export function roundMinutes(seconds) {
  const m = seconds / 60;
  return m < 59.5 ? Math.round(m) : Math.round(m / 5) * 5;
}

/** The lens values from a dijkstra() result: rounded minutes for each hex with its own departure point and a road
 *  from the start, null elsewhere (a hex with no road, a hex across the sea). Always a fresh array. */
export function lensValues(net, res, size) {
  const out = new Array(size).fill(null);
  for (let k = 0; k < net.n; k++) if (Number.isFinite(res.dist[k])) out[net.doc.cells[k]] = roundMinutes(res.dist[k]);
  return out;
}

/** Why a land hex has no value: "noroad" (no road of its own) or "ferry" (no road from the start), else null. */
export function nullReason(net, res, cell) {
  if (!net.index.has(cell)) return net.borrowed.has(cell) ? "noroad" : null;
  return Number.isFinite(res.dist[net.index.get(cell)]) ? null : "ferry";
}

/** A link's value for a hex: the INE code of the municipality whose capital is its departure point, else "h<cell>". */
export function formatEnd(net, cell) {
  if (cell == null) return null;
  const k = net.index.get(cell);
  const code = k == null ? "" : net.doc.codes[net.doc.place[k]];
  return code ? code : `h${cell}`;
}

/** The hex a link's value names (an INE code with a departure point, or h<cell> of a hex that has or borrows one),
 *  else null. */
export function parseEnd(net, v) {
  if (typeof v !== "string") return null;
  if (/^\d{5}$/.test(v)) return net.byCode.get(v) ?? null;
  const m = /^h(\d+)$/.exec(v);
  return m && anchorOf(net, +m[1]) ? +m[1] : null;
}

/** Two of `cities` ({id, cell, x, y}) for the game, drawn with rng(): both with a departure point of their own
 *  municipality (the link value of its hex is the city's INE code: Blanes's hex leaves from Lloret de Mar, so it does
 *  not play), more than GAME_MIN_KM
 *  apart in a straight line (map km) and joined by road in at most GAME_MAX_MIN, the slider's end. The draw picks a
 *  place in the list of such pairs and takes the first from there that is within the time. null when none qualifies. */
export function gamePair(net, cities, rng = Math.random) {
  const ok = cities.filter((c) => anchorOf(net, c.cell) && (c.id == null || formatEnd(net, c.cell) === c.id));
  const pairs = [];
  for (let i = 0; i < ok.length; i++) {
    for (let j = 0; j < ok.length; j++) {
      const a = ok[i], b = ok[j];
      if (i === j || Math.hypot(a.x - b.x, a.y - b.y) <= GAME_MIN_KM) continue;
      const ka = anchorOf(net, a.cell).k, kb = anchorOf(net, b.cell).k;
      if (ka !== kb && net.comp[ka] === net.comp[kb]) pairs.push([a, b, ka, kb]);
    }
  }
  const start = Math.floor(rng() * pairs.length), runs = new Map();
  for (let n = 0; n < pairs.length; n++) {
    const [a, b, ka, kb] = pairs[(start + n) % pairs.length];
    if (!runs.has(ka)) runs.set(ka, dijkstra(net, ka));
    if (roundMinutes(runs.get(ka).dist[kb]) <= GAME_MAX_MIN) return [a, b];
  }
  return null;
}

/** A guess against the answer, both in minutes: {err (guess − answer), pct (|err| ÷ answer), band}. */
export function rate(guess, answer) {
  const err = guess - answer, pct = answer > 0 ? Math.abs(err) / answer : err === 0 ? 0 : Infinity;
  return { err, pct, band: (BANDS.find(([limit]) => pct <= limit) || [null, "lejos"])[1] };
}
