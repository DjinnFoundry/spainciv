// The chronicler, «el cronista»: with «España por descubrir» on, it picks the next expedition from the visitor's fog
// instead of the fixed order (DECISIONS E397-E400, A142). No DOM and no chance (tests/test_expedicion_js.py runs it in
// node): the same fog, lenses seen and cards dealt always give the same card.
//
//   the card: of the slot's kind (deck.pattern, as the fixed deal), not dealt yet, not in the previous card's province;
//   the order: the province's fog (1 - explored/total of its land hexes) from most to least, then a lens card whose lens
//   was never on the map, then the card's first number in the fixed order (`firstN`), which is its number and its link
//   the log: `<product>.cronista` = {v, r, k, dealt: [card keys], lenses: [lens ids]} in localStorage; `r` the round,
//   one up each time every card has been dealt and the deal starts again
const V = 1;

/** A card's stable name, which a rebuild of the deck does not change: `lens:<id>`, `wonder:<id>`, `novedad:<id>:<line>`. */
export function cardKey(kind, card) {
  return kind === "novedad" ? `novedad:${card.id}:${card.line ?? ""}` : `${kind}:${card.id}`;
}

const firsts = new WeakMap();
/** Every distinct card of the deck by key: {n (its first place in the fixed order, from 1), kind, card, key}. */
export function firstPositions(deck) {
  let out = firsts.get(deck);
  if (out) return out;
  out = new Map();
  deck.order.forEach(([k, i], at) => {
    const kind = deck.kinds[k], card = deck.piles[kind][i], key = cardKey(kind, card);
    if (!out.has(key)) out.set(key, { n: at + 1, kind, card, key });
  });
  firsts.set(deck, out);
  return out;
}

/** The key of expedition n of the fixed order. */
const keyAt = (deck, n) => {
  const [k, i] = deck.order[(n - 1) % deck.order.length];
  return cardKey(deck.kinds[k], deck.piles[deck.kinds[k]][i]);
};

/**
 * The chronicler's next card: {n, kind, card, key, round, why: {prov, fog, untouched, max, newLens}}.
 * `state`: fog ([{explored, total}] per province, as `owners()` of ext/explore), owner (world.json's), lenses (ids seen),
 * dealt (keys dealt by the chronicler this round), sent (the fixed counter: its cards count as dealt in round 0 only),
 * round, prev (the previous card's province, -1 for none), k (the chronicler's expeditions so far, which picks the
 * slot), spoils(entry) (true for a card that gives today's game away). `round` is true when every card had been dealt
 * and this one starts the deal again.
 */
export function pick(deck, { fog, owner, lenses = [], dealt = [], sent = 0, round = 0, prev = -1, k = 0, spoils = () => false }) {
  const all = [...firstPositions(deck).values()];
  const seen = new Set(lenses);
  const gone = new Set(dealt);
  // The fixed order's cards this visitor saw in its current lap (it wraps round like the fixed deal).
  if (!round) for (let n = 1; n <= sent % deck.order.length; n++) gone.add(keyAt(deck, n));
  const fogOf = (p) => (fog[p]?.total ? 1 - fog[p].explored / fog[p].total : 0);
  const provOf = (e) => owner[e.card.cell] ?? -1;
  const slot = deck.pattern[k % deck.pattern.length];

  const choose = (skip, avoid) => {
    const open = all.filter((e) => !skip.has(e.key) && (avoid < 0 || provOf(e) !== avoid));
    const mine = open.filter((e) => e.kind === slot);
    return mine.length ? mine : open.length ? open : null;
  };
  let again = false;
  const pool = choose(gone, prev) ?? choose(gone, -1) ?? ((again = true), choose(new Set(), prev) ?? choose(new Set(), -1));

  const fresh = (e) => e.kind === "lens" && !seen.has(e.card.lens);
  const ranked = pool.map((e) => ({ e, fog: fogOf(provOf(e)), fresh: fresh(e) }))
    .sort((a, b) => b.fog - a.fog || b.fresh - a.fresh || a.e.n - b.e.n);
  const best = (ranked.find((x) => !spoils(x.e)) ?? ranked[0]).e;

  const prov = provOf(best), f = fogOf(prov);
  let most = 0;
  for (let p = 0; p < fog.length; p++) most = Math.max(most, fogOf(p));
  return { ...best, round: again,
    why: { prov, fog: f, untouched: prov >= 0 && fog[prov]?.explored === 0, max: f >= most, newLens: fresh(best) } };
}

/** The i18n key of the chronicler's line: a province not set foot in, the foggiest one, one still under fog, or none
 *  left. A second sentence (`expedicion.cronista.lens`) follows when `why.newLens`. */
export function whyKey(why) {
  if (why.untouched) return "expedicion.cronista.new";
  if (!(why.fog > 0)) return "expedicion.cronista.plain";
  return why.max ? "expedicion.cronista.most" : "expedicion.cronista.other";
}

const EMPTY = () => ({ v: V, r: 0, k: 0, dealt: [], lenses: [] });
const nat = (x) => Number.isSafeInteger(x) && x >= 0;
const strings = (a) => Array.isArray(a) && a.every((s) => typeof s === "string");

/** The chronicler's log stored under `key`; an empty one when there is none, storage is blocked, or what is there is
 *  unreadable or of another version. */
export function readLog(storage, key) {
  try {
    const x = JSON.parse(storage?.getItem(key) || "null");
    if (x?.v === V && nat(x.r) && nat(x.k) && strings(x.dealt) && strings(x.lenses)) {
      return { v: V, r: x.r, k: x.k, dealt: [...x.dealt], lenses: [...x.lenses] };
    }
  } catch { /* blocked or unreadable */ }
  return EMPTY();
}

/** Two logs as one: the later round's cards (both rounds' when they are the same), the larger count, every lens. */
export function mergeLog(a, b) {
  const dealt = a.r === b.r ? [...new Set([...a.dealt, ...b.dealt])] : (a.r > b.r ? a : b).dealt;
  return { v: V, r: Math.max(a.r, b.r), k: Math.max(a.k, b.k), dealt: [...dealt], lenses: [...new Set([...a.lenses, ...b.lenses])] };
}

/** Store `log` merged with what another tab stored, and return the merged log (kept in memory when storage refuses). */
export function writeLog(storage, key, log) {
  const out = mergeLog(log, readLog(storage, key));
  try {
    storage.setItem(key, JSON.stringify(out));
  } catch { /* the log lasts the page */ }
  return out;
}
