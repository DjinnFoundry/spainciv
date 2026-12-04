// «¿De qué década?», without the DOM (ext/nombres/index.js draws it; tests/test_nombres_js.py runs it in node;
// DECISIONS A249, E550): five names of one sex and the period of birth they share among the eleven of INE's table. Three
// names show at the start and each miss shows one more; three guesses. A miss says only how far it is (one period off or
// further), never which way: with the direction, three guesses find any period by bisection without reading a name.
//
// Everyone gets the same round on the same (local) day: the day number (day.js) walks a shuffled order of the 22
// (period, sex) pairs, a new order every 22 days, and takes five of the pair's fifteen candidates (nombres_decadas.json
// `quiz`, the build's score: the name's ‰ in the period ÷ its highest ‰ in another period, a lower bound), shown from the
// least to the most characteristic. «Otra» plays a round of its own that does not count. The day's round and the
// counts are kept in localStorage under `<product>.decada` (gameStore.js), and nothing breaks without storage.
import { shuffled, recordResult, NO_STATS, currentStreak } from "../game/puzzle.js";

export const NAMES = 5; // names a round has
export const START = 3; // names on screen before the first guess
export const GUESSES = 3; // guesses a round allows
export const SEED = 1930; // the order of the pairs and of the names: a fixed seed, the same in every browser
export const SQUARES = Object.freeze({ right: "🟩", near: "🟨", far: "🟥" }); // our convention: a period off is near
export const STORE = "decada";

/** The (period, sex) pairs, in the file's period order: ["pre1930-m", "pre1930-f", …]. */
export const pairs = (doc) => doc.periods.flatMap((p) => ["m", "f"].map((s) => `${p.id}-${s}`));

/** A round from its pair and a seed: {key, period, sex, names: [5 names, least characteristic first]}. */
export function makeRound(doc, key, seed) {
  const cands = doc.quiz[key];
  const pick = shuffled(cands.map((_, k) => k), seed).slice(0, NAMES).sort((a, b) => cands[a][1] - cands[b][1] || a - b);
  const [period, sex] = key.split("-");
  return { key, period, sex, names: pick.map((k) => doc.names[cands[k][0]]) };
}

/** The round of puzzle `day`. */
export function daily(doc, day) {
  const all = pairs(doc);
  const cycle = Math.floor((day - 1) / all.length);
  const order = shuffled(all, SEED + cycle);
  const key = order[(((day - 1) % all.length) + all.length) % all.length];
  return { ...makeRound(doc, key, SEED * 7 + day), day };
}

/** A free round («Otra») from any seed: not a day's, never counted. */
export function free(doc, seed) {
  const all = pairs(doc);
  return { ...makeRound(doc, all[Math.abs(seed) % all.length], seed), day: null };
}

const indexOf = (doc, id) => doc.periods.findIndex((p) => p.id === id);

/** What a guess says: "right", "near" (one period off) or "far" (further), with no direction. */
export function feedback(doc, round, guess) {
  const d = Math.abs(indexOf(doc, round.period) - indexOf(doc, guess));
  return d === 0 ? "right" : d === 1 ? "near" : "far";
}

/** A guess's square: its feedback as the share text draws it. */
export const square = (doc, round, guess) => SQUARES[feedback(doc, round, guess)];

/** Where a round stands after `guesses` (period ids): {won, over, shown (names on screen), left (guesses left), last
 *  (the last feedback)}. */
export function standing(doc, round, guesses) {
  const won = guesses.some((g) => g === round.period);
  const over = won || guesses.length >= GUESSES;
  return { won, over, shown: over ? NAMES : Math.min(NAMES, START + guesses.length), left: over ? 0 : GUESSES - guesses.length,
           last: guesses.length ? feedback(doc, round, guesses.at(-1)) : null };
}

/** A guess added to a round's guesses, unless the round is over or the period was already tried or is unknown. */
export function guess(doc, round, guesses, id) {
  if (standing(doc, round, guesses).over || guesses.includes(id) || indexOf(doc, id) < 0) return guesses;
  return [...guesses, id];
}

/** The share text: "{title} · 🟥🟨🟩 3/3" with the title given in the page's language ("spainciv · ¿De qué década? n.º
 *  12"); a lost round reads X/3. */
export function shareText(doc, round, guesses, title) {
  const s = standing(doc, round, guesses);
  return `${title} · ${guesses.map((g) => square(doc, round, g)).join("")} ${s.won ? guesses.length : "X"}/${GUESSES}`;
}

// --- what is kept --------------------------------------------------------------------------------------------------

/** The stored record, made safe: {today: {day, key, guesses} | null, stats}. */
export function normalize(saved, doc) {
  const s = saved && typeof saved === "object" ? saved : {};
  const t = s.today;
  const ok = t && Number.isInteger(t.day) && typeof t.key === "string" && doc.quiz[t.key] && Array.isArray(t.guesses);
  const ids = new Set(doc.periods.map((p) => p.id));
  return {
    today: ok ? { day: t.day, key: t.key, guesses: [...new Set(t.guesses.filter((g) => ids.has(g)))].slice(0, GUESSES) } : null,
    stats: { ...NO_STATS, ...(s.stats && typeof s.stats === "object" ? s.stats : {}) },
  };
}

/** Today's guesses, when the record is of today's round. */
export const todaysGuesses = (record, round) =>
  record.today?.day === round.day && record.today.key === round.key ? record.today.guesses : [];

/** The record after a guess on today's round: the guesses kept, and the stats once the round is over (once). */
export function afterGuess(doc, record, round, guesses) {
  const out = { today: { day: round.day, key: round.key, guesses }, stats: record.stats };
  const s = standing(doc, round, guesses);
  if (s.over) out.stats = recordResult(record.stats, round.day, s.won);
  return out;
}

export { currentStreak };
