// The levels of «Adivina el hexágono», without the DOM (ext/game/index.js wires them; tests run them in node). A streak
// of straight wins (puzzle.js currentStreak) moves the player up a level, one loss or a day without a win moves them
// back to level 1. The wins each level asks for, its tries and the facts it hides are rules of the game (DECISIONS
// E650). A level changes how many tries the day's game has and what its clues show while it is on, never which hex it
// is or what clues it builds: nothing here reaches dayNumber, dailyCell, buildClues or the seed (A340).
//
//   1  every day: MAX_GUESSES tries and every line of every clue
//   2  after three straight wins: a try less, clue 2 leaves out its relief, river and language lines (E760), the map
//      is flat as in «Sin relieve» (E651) and each guess says a band of km the hex is in («entre 100 y 200 km», E764),
//      not the exact km and not which way (E720), until the game ends
import { BANDS, HIT_KM, MAX_GUESSES, currentStreak } from "./puzzle.js";

// The km limits of the bands a level-2 guess reads (E764): from the winning radius in tens up to 100 km, then in
// hundreds up to 500 km, and beyond. A rule of the game, set by simulation: with the exact km and five tries a player
// who reads only clue 1 won 97.8 % of 730 days by crossing circles; with these bands, 86.2 %, and the one who crosses
// every clue still wins every day. The share squares' limits (BANDS) are among them, so a square says nothing more.
export const KM_BANDS = Object.freeze([HIT_KM, 30, 40, 50, 60, 70, 80, 90, 100, 200, 300, 400, 500]);
if (!BANDS.every((b) => KM_BANDS.includes(b))) throw new Error("a share square would say more than a level's km band");

/** The bands in the words of the rules: `step` km wide up to `near` km, `wide` km wide up to `far` km. */
export const KM_BANDS_RULE = Object.freeze({ step: 10, near: 100, wide: 100, far: 500 });

export const LEVELS = Object.freeze([
  Object.freeze({ id: 1, streak: 0, guesses: MAX_GUESSES, hide: Object.freeze([]), flat: false, arrow: true, bands: null }),
  Object.freeze({ id: 2, streak: 3, guesses: MAX_GUESSES - 1, hide: Object.freeze(["relief", "river", "languages"]), flat: true, arrow: false, bands: KM_BANDS }),
]);

const byId = (level) => LEVELS.find((l) => l.id === level) ?? LEVELS[0];

/** `x` when it is a level's id, else null (an unknown or tampered value). */
export const validLevel = (x) => (LEVELS.some((l) => l.id === x) ? x : null);

/** The tries of `level`. */
export const guessesOf = (level) => byId(level).guesses;

/** Whether `level` plays on the flat map of «Sin relieve» while its game is on (E651). */
export const flattens = (level) => byId(level).flat;

/** Whether a guess of `level` shows the arrow towards the hex while its game is on (E720). */
export const showsArrow = (level) => byId(level).arrow;

/** The band of km a guess `km` away reads on `level` while its game is on (E764): {lo, hi} with lo < km <= hi, `hi`
 *  null beyond the last limit; null when the level shows the exact km. */
export function bandOf(level, km) {
  const edges = byId(level).bands;
  if (!edges) return null;
  const k = edges.findIndex((e) => km <= e);
  return k < 0 ? { lo: edges[edges.length - 1], hi: null } : { lo: k ? edges[k - 1] : 0, hi: edges[k] };
}

/** The fact ids `level` hides while its game is on. */
export const hiddenOf = (level) => byId(level).hide;

const levelOfStreak = (streak) => LEVELS.reduce((best, l) => (l.streak <= streak ? l.id : best), LEVELS[0].id);

/** The level of a fresh game on `day`: the highest whose streak the player has as the day starts. Only for a game not
 *  yet finished: once today's game is over, `stats.lastWin` may be today (the level is then the one frozen in it). */
export const levelFor = (stats, day) => levelOfStreak(currentStreak(stats, day));

/** Tomorrow's level, after today's game `day` is recorded (puzzle.js recordResult). */
export const nextLevel = (stats, day) => levelFor(stats, day + 1);

/** The straight wins still needed from `day` on (today's game included, when it is not over yet) to reach the next
 *  level up; 0 when there is none above. */
export function winsToNext(stats, day) {
  const streak = currentStreak(stats, day), up = LEVELS.find((l) => l.streak > streak);
  return up ? up.streak - streak : 0;
}

/** The clues as `level` shows them: without the facts it hides while the game is on (`over` false). New clue objects;
 *  `list` is left as it is. */
export function visibleClues(list, level, over) {
  const hide = hiddenOf(level);
  if (over || !hide.length) return list;
  return list.map((c) => ({ ...c, facts: c.facts.filter((f) => !hide.includes(f.id)) }));
}
