// What the player has to come back for, without the DOM (DECISIONS A450-A453, E730-E733): the days played in a row and
// this week, read from the diary's dated entries (diary.js days()); the level-2 streaks, from the diary's hex entries;
// the rows of «Tu España», the summary at the top of the Diario; and an earlier day played again as a «reto»
// (#juego=d<N>). Nothing here is stored: everything is worked out from what the game, the diary, the album, the Camino
// and «España por descubrir» already keep. diaryPanel.js and index.js draw it; tests/test_game_goals_js.py runs it in
// node.
import { WEEK } from "./diary.js";
import { STAGES } from "./camino.js";
import { LEVELS } from "./levels.js";

/** The diary items that count as a day played: a daily game over (the hex, or the album's win for it, the request,
 *  the daily «Tres ciudades»). An expedition is not a daily game, and a reto is never logged. */
const PLAYED = new Set(["hex", "album", "req", "pt"]);
/** The items that say the day's hex was played. */
const HEX = new Set(["hex", "album"]);

const daysWith = (list, kinds) => list.filter((d) => d.items.some((x) => kinds.has(x.k))).map((d) => d.day).sort((a, b) => a - b);

/** The days with a daily game over, oldest first, from days()'s list. */
export const playedDays = (list) => daysWith(list, PLAYED);

/** The days played in a row up to `today`: the run that ends today, or yesterday while today is still unplayed (as
 *  puzzle.js currentStreak lapses only once a day passes). `played`: playedDays(). */
export function playStreak(played, today) {
  const set = new Set(played);
  let n = 0;
  for (let d = set.has(today) ? today : today - 1; set.has(d); d--) n++;
  return n;
}

/** How many of the WEEK days up to `today` were played. */
export const weekCount = (played, today) => played.filter((d) => d > today - WEEK && d <= today).length;

/** The days of the last WEEK before `today` (from day 1) whose hex was not played: the ones a reto can still bring
 *  back, newest first. */
export function missedDays(list, today) {
  const hex = new Set(daysWith(list, HEX)), out = [];
  for (let d = today - 1; d > today - WEEK && d >= 1; d--) if (!hex.has(d)) out.push(d);
  return out;
}

/** The level whose streak «Tu España» and the end of a game count: the first one above level 1. */
export const TOP_LEVEL = LEVELS[1].id;

/** The streaks of hex games won on `level` or above, from the diary's entries (an entry without a level is level 1):
 *  {best, at} where `at` is the run that ends on day `day` (0 when `day` is not such a win). */
export function levelStreaks(entries, day, level = TOP_LEVEL) {
  const won = entries.filter((e) => e.k === "hex" && e.won && (e.level ?? 1) >= level).map((e) => e.day).sort((a, b) => a - b);
  let best = 0, run = 0, at = 0;
  won.forEach((d, i) => {
    run = i && won[i - 1] === d - 1 ? run + 1 : 1;
    best = Math.max(best, run);
    if (d === day) at = run;
  });
  return { best, at };
}

/**
 * The rows of «Tu España», in order, each {id, n, total?} (the panel words them; a row without its data is left out):
 * provinces and communities of the album (`view`, album.js albumView, or null), the Camino's stage (`camino`, camino.js
 * normalize()d, once set off; null where the site has none), the share of land explored (`explored`, explore's
 * shownShare {x, d}, or null where the map has no fog), the days played, in a row and this week, the best streak of
 * wins (`stats`) and the best on the top level.
 */
export function yourSpain({ view = null, list, entries, stats = null, camino = null, explored = null, today }) {
  const played = playedDays(list), top = levelStreaks(entries, today).best;
  return [
    ...(view ? [{ id: "provinces", n: view.got, total: view.total }, { id: "communities", n: view.complete, total: view.communitiesTotal }] : []),
    ...(camino?.start != null ? [{ id: "camino", n: camino.stamps.length, total: STAGES }] : []),
    ...(explored ? [{ id: "explored", n: explored.x, d: explored.d }] : []),
    { id: "played", n: played.length },
    { id: "run", n: playStreak(played, today) },
    { id: "week", n: weekCount(played, today), total: WEEK },
    { id: "best", n: Math.max(0, stats?.best | 0) },
    ...(top ? [{ id: "top", n: top }] : []),
  ];
}

// --- the reto ---------------------------------------------------------------------------------------------------

/** The #juego value of puzzle day `day`: what a game's share link carries, and what opens it again as a reto. */
export const dayValue = (day) => `d${day}`;

/** The day a #juego value asks for as a reto: a puzzle day before `today` (day 1 on), else null (today's own, a later
 *  one from a clock ahead of this one, or no day at all: today's game opens). */
export function retoDay(value, today) {
  const m = /^d([1-9]\d{0,5})$/.exec(value ?? "");
  const day = m ? Number(m[1]) : 0;
  return day && day < today ? day : null;
}
