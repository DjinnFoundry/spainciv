// The levels of «Adivina el hexágono», without the DOM (ext/game/index.js wires them; tests run them in node). A streak
// of straight wins (puzzle.js currentStreak) moves the player up a level, one loss or a day without a win moves them
// back to level 1. The wins each level asks for, its tries and the facts it hides are rules of the game (DECISIONS
// E650). A level changes how many tries the day's game has and what its clues show while it is on, never which hex it
// is or what clues it builds: nothing here reaches dayNumber, dailyCell, buildClues or the seed (A340).
//
//   1  every day: MAX_GUESSES tries and every line of every clue
//   2  after three straight wins: a try less, clue 2 leaves out its relief, river and language lines (E760), the map
//      is flat as in «Sin relieve» (E651) and each guess says how far the hex is but not which way (E720) until the
//      game ends
import { MAX_GUESSES, currentStreak } from "./puzzle.js";

export const LEVELS = Object.freeze([
  Object.freeze({ id: 1, streak: 0, guesses: MAX_GUESSES, hide: Object.freeze([]), flat: false, arrow: true }),
  Object.freeze({ id: 2, streak: 3, guesses: MAX_GUESSES - 1, hide: Object.freeze(["relief", "river", "languages"]), flat: true, arrow: false }),
]);

const byId = (level) => LEVELS.find((l) => l.id === level) ?? LEVELS[0];

/** `x` when it is a level's id, else null (an unknown or tampered value). */
export const validLevel = (x) => (LEVELS.some((l) => l.id === x) ? x : null);

/** The tries of `level`. */
export const guessesOf = (level) => byId(level).guesses;

/** Whether `level` plays on the flat map of «Sin relieve» while its game is on (E651). */
export const flattens = (level) => byId(level).flat;

/** Whether a guess of `level` shows the arrow towards the hex while its game is on (E720); the km always show. */
export const showsArrow = (level) => byId(level).arrow;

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
