// The ways to play «Adivina el hexágono» that wins unlock, without the DOM (ext/game/index.js wires them; tests run
// them in node). The wins each mode asks for are a rule of the game (DECISIONS E245). A mode changes how the day's
// game is played or painted, never which hex it is or what its clues say: nothing here reaches dayNumber, dailyCell,
// buildClues or the seed. Every win counts, in any mode, in one set of stats (`stats.won`, puzzle.js recordResult).
//
//   normal  always: a wrong guess opens the next clue, more can be bought
//   flat    "Sin relieve": the land in one flat colour while the game is on (flatMap.js)
//   one     "Una pista": the whole game with clue 1 only
import { CLUES } from "./puzzle.js";

export const MODES = Object.freeze([
  { id: "normal", wins: 0 },
  { id: "flat", wins: 7 },
  { id: "one", wins: 30 },
]);

const won = (stats) => Math.max(0, stats?.won | 0);

/** The ids of the modes `stats` has unlocked, in MODES order. */
export const unlocked = (stats) => MODES.filter((m) => won(stats) >= m.wins).map((m) => m.id);

/** The next mode still locked: {id, wins, left}, or null when all are unlocked. */
export function nextLock(stats) {
  const m = MODES.find((x) => won(stats) < x.wins);
  return m ? { id: m.id, wins: m.wins, left: m.wins - won(stats) } : null;
}

/** `id` when it is a mode `stats` has unlocked, else "normal" (an unknown, tampered or locked value). */
export const validMode = (id, stats) => (unlocked(stats).includes(id) ? id : "normal");

/** The mode can still be chosen: the game is not over, no guess yet and no clue bought. */
export const canChoose = (game, over) => !over && game.guesses.length === 0 && game.clues <= 1;

/** The clues shown after a guess: a miss opens the next one in Normal and Sin relieve; Una pista stays on 1. */
export function cluesAfterGuess(mode, clues, guesses, won) {
  if (mode === "one") return 1;
  return won ? clues : Math.min(CLUES.length, Math.max(clues, guesses + 1));
}

/** Can another clue be bought? Never in Una pista. */
export const canBuyClue = (mode, clues) => mode !== "one" && clues < CLUES.length;

/** The mode the win of `day` unlocked (its wins equal stats.won and that day was the last win), or null. */
export function justUnlocked(stats, day) {
  if (!stats || stats.lastWin !== day) return null;
  return MODES.find((m) => m.wins > 0 && m.wins === won(stats))?.id ?? null;
}
