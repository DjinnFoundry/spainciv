// The chronicler, «el cronista»: with «España por descubrir» on, it picks the next expedition from the visitor's fog
// instead of the fixed order (DECISIONS E397-E400, A142). No DOM and no chance (tests/test_expedicion_js.py runs it in
// node): the same fog, lenses seen and cards dealt always give the same card.
//
//   the card: of the slot's kind (deck.pattern, as the fixed deal), not dealt yet in that kind's lap, not in the
//     previous card's province; each kind starts a new lap on its own when it runs out, as E312's queues refill
//   the order: the fog of the card's provinces (1 - explored/total of their land hexes) from most to least, then a lens
//     card whose lens was never on the map, then the card's first number in the fixed order (`firstN`), its link
//   the log: `<product>.cronista` = {v, laps: {kind: lap}, k, p, dealt: [card keys], at: {card key: fixed counter},
//     lenses: [lens ids]} in localStorage; `laps` each kind's lap (absent is 0), `p` the province of the last card it
//     dealt (-1 for none), `at` the visitor's fixed counter when each dealt card was dealt
const V = 2;

/** A card's stable name, which a rebuild of the deck does not change: `lens:<id>`, `wonder:<id>`, `novedad:<id>:<line>`. */
export function cardKey(kind, card) {
  return kind === "novedad" ? `novedad:${card.id}:${card.line ?? ""}` : `${kind}:${card.id}`;
}

/** The kind of a card key. */
export const kindOf = (key) => key.slice(0, key.indexOf(":"));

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
 * The chronicler's next card: {n, kind, card, key, refill, why: {provs, fog, untouched, max, newLens}}.
 * `state`: fog ([{explored, total}] per province, as `owners()` of ext/explore), owner (world.json's), provs(entry) (the
 * provinces of the card's place, most hexes first; by default the province of its hex), lenses (ids seen), dealt (keys
 * dealt by the chronicler in each kind's current lap), sent (the fixed counter: its cards count as dealt while their
 * kind is in lap 0), laps, prev (the previous card's province, -1 for none), k (the chronicler's expeditions so far,
 * which picks the slot), spoils(entry) (true for a card that gives today's game away). `refill` is true when this card
 * starts a new lap of its kind: every card of the kind had been dealt, or what was left was all in `prev`.
 */
export function pick(deck, { fog, owner, provs = null, lenses = [], dealt = [], sent = 0, laps = {}, prev = -1, k = 0,
                             spoils = () => false }) {
  const all = [...firstPositions(deck).values()];
  const seen = new Set(lenses);
  const gone = new Set(dealt);
  // The fixed order's cards this visitor saw in its current lap (it wraps round like the fixed deal).
  for (let n = 1; n <= sent % deck.order.length; n++) {
    const key = keyAt(deck, n);
    if (!laps[kindOf(key)]) gone.add(key);
  }
  const provOf = (e) => owner[e.card.cell] ?? -1; // E312's province, which the next card avoids
  const placeOf = provs ?? ((e) => [provOf(e)].filter((p) => p >= 0));
  const fogOf = (ps) => {
    let explored = 0, total = 0;
    for (const p of ps.length ? ps : fog.keys()) {
      explored += fog[p]?.explored ?? 0;
      total += fog[p]?.total ?? 0;
    }
    return { fog: total ? 1 - explored / total : 0, untouched: total > 0 && explored === 0 };
  };

  const slot = deck.pattern[k % deck.pattern.length];
  const kind = [slot, ...deck.pattern].find((x) => all.some((e) => e.kind === x)); // another only when the deck has none
  const pile = all.filter((e) => e.kind === kind);
  const away = (es) => (prev < 0 ? es : es.filter((e) => provOf(e) !== prev));
  let refill = false;
  let pool = away(pile.filter((e) => !gone.has(e.key)));
  if (!pool.length) {
    refill = true;
    pool = away(pile);
  }
  if (!pool.length) pool = pile; // the whole kind is in one province

  const fresh = (e) => e.kind === "lens" && !seen.has(e.card.lens);
  const ranked = pool.map((e) => {
    const ps = placeOf(e);
    return { e, ps, ...fogOf(ps), fresh: fresh(e) };
  }).sort((a, b) => b.fog - a.fog || b.fresh - a.fresh || a.e.n - b.e.n);
  const best = ranked.find((x) => !spoils(x.e)) ?? ranked[0];

  let most = 0;
  for (let p = 0; p < fog.length; p++) most = Math.max(most, fogOf([p]).fog);
  return { ...best.e, refill,
    why: { provs: best.ps, fog: best.fog, untouched: best.untouched, max: best.fog >= most, newLens: best.fresh } };
}

/** The i18n key of the chronicler's reason: the card's provinces still untouched by the fog, the foggiest, or with
 *  some fog left; null when they have none, since then the fog was not the reason. A second sentence
 *  (`expedicion.cronista.lens`) may follow when `why.newLens`. */
export function whyKey(why) {
  if (why.untouched) return "expedicion.cronista.new";
  if (!(why.fog > 0)) return null;
  return why.max ? "expedicion.cronista.most" : "expedicion.cronista.other";
}

/** The chronicler's cards that the fixed order skips: those of a kind whose current lap still has cards to deal, so a
 *  visitor who turns the fog off does not see them again; a finished lap's cards come back, as in the fixed deal. */
export function dealtNow(deck, log) {
  const left = new Map();
  for (const e of firstPositions(deck).values()) left.set(e.kind, (left.get(e.kind) ?? 0) + 1);
  const dealt = [...new Set(log.dealt)];
  for (const key of dealt) left.set(kindOf(key), (left.get(kindOf(key)) ?? 0) - 1);
  return new Set(dealt.filter((key) => left.get(kindOf(key)) > 0));
}

/** The fixed order's skip: `(key, m)` is true when expedition m's card is one of `dealtNow` and m is in the lap of the
 *  fixed order the visitor's counter was in when the chronicler dealt it. A later lap of the fixed order deals it
 *  again, so a visitor who turns the fog off for good loses no card for more than one lap. */
export function dealtBefore(deck, log) {
  const now = dealtNow(deck, log), L = deck.order.length;
  return (key, m) => now.has(key) && Math.floor((log.at[key] ?? 0) / L) === Math.floor((m - 1) / L);
}

/** True when expedition n of a link is a card this browser's chronicler dealt in its current laps: the chronicler's
 *  hash carries the card's first place in the fixed order, so back, forward and a reload come back to that number. */
export function dealtHere(deck, log, n) {
  const key = keyAt(deck, n);
  return log.dealt.includes(key) && firstPositions(deck).get(key).n === n;
}

const EMPTY = () => ({ v: V, laps: {}, k: 0, p: -1, dealt: [], at: {}, lenses: [] });
const nat = (x) => Number.isSafeInteger(x) && x >= 0;
const strings = (a) => Array.isArray(a) && a.every((s) => typeof s === "string");
const natsOk = (x) => x && typeof x === "object" && !Array.isArray(x) && Object.values(x).every(nat);
const onlyLaps = (laps) => Object.fromEntries(Object.entries(laps).filter(([, n]) => n > 0));
/** `at` for the keys in `dealt` only, the largest of `ats` for each. */
const atOf = (dealt, ...ats) =>
  Object.fromEntries(dealt.map((key) => [key, Math.max(...ats.map((at) => at[key] ?? 0))]));

/** The chronicler's log stored under `key`; an empty one when there is none, storage is blocked, or what is there is
 *  unreadable or of another version. */
export function readLog(storage, key) {
  try {
    const x = JSON.parse(storage?.getItem(key) || "null");
    if (x?.v === V && natsOk(x.laps) && nat(x.k) && Number.isSafeInteger(x.p) && x.p >= -1 && strings(x.dealt)
        && natsOk(x.at) && strings(x.lenses)) {
      return { v: V, laps: onlyLaps(x.laps), k: x.k, p: x.p, dealt: [...x.dealt], at: atOf(x.dealt, x.at),
               lenses: [...x.lenses] };
    }
  } catch { /* blocked or unreadable */ }
  return EMPTY();
}

/** Two logs as one: for each kind, the later lap's cards (both logs' when they are on the same lap) with the larger
 *  fixed counter of each; the larger count with its province (`a`'s on a tie); every lens. */
export function mergeLog(a, b) {
  const laps = {}, dealt = [];
  const kinds = new Set([...a.dealt, ...b.dealt].map(kindOf).concat(Object.keys(a.laps), Object.keys(b.laps)));
  for (const kind of kinds) {
    const lap = Math.max(a.laps[kind] ?? 0, b.laps[kind] ?? 0);
    if (lap) laps[kind] = lap;
    for (const x of [a, b]) if ((x.laps[kind] ?? 0) === lap) dealt.push(...x.dealt.filter((key) => kindOf(key) === kind));
  }
  const keys = [...new Set(dealt)];
  return { v: V, laps, k: Math.max(a.k, b.k), p: (b.k > a.k ? b : a).p, dealt: keys, at: atOf(keys, a.at, b.at),
           lenses: [...new Set([...a.lenses, ...b.lenses])] };
}

/** Store `log` merged with what another tab stored, and return the merged log (kept in memory when storage refuses). */
export function writeLog(storage, key, log) {
  const out = mergeLog(log, readLog(storage, key));
  try {
    storage.setItem(key, JSON.stringify(out));
  } catch { /* the log lasts the page */ }
  return out;
}

/** The log after the chronicler dealt `got` (pick's result) from `province` while the visitor's fixed counter was
 *  `sent`: a new lap of its kind drops that kind's cards of the lap before. */
export function afterDeal(log, got, province, sent = 0) {
  const laps = got.refill ? { ...log.laps, [got.kind]: (log.laps[got.kind] ?? 0) + 1 } : log.laps;
  const dealt = [...(got.refill ? log.dealt.filter((key) => kindOf(key) !== got.kind) : log.dealt), got.key];
  return { ...log, laps, k: log.k + 1, p: province, dealt, at: atOf(dealt, log.at, { [got.key]: sent }) };
}
