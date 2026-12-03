// The Camino de Santiago of «Adivina el hexágono», without the DOM: the pilgrimage as saved, its stamps, how far it has
// got and what the tab says. caminoPanel.js draws it; tests/test_camino_js.py runs it in node (DECISIONS A146, E407,
// E408).
//
// The route is camino.json (pipeline/build/spain_camino.py): the 33 FEAACS main stages of the Camino Francés. The rules
// are the game's conventions (E407): from the day the player sets off, each puzzle day won stamps the next stage, at
// most one stamp a day; a loss does nothing. The goal is Saint James's Day, 25 July, of the first Holy Year (a year whose
// 25 July falls on a Sunday, HOLY) that a pilgrim setting off that day can still reach: STAGES - 1 days after the start
// at the earliest. Every sentence keeps one rounded figure (approx.js); the exact ones go in the tab's «Ficha»
// (A128, A129, E408).
import { EPOCH } from "../../day.js";
import { approx } from "../../approx.js";
import { lang, t } from "../../i18n.js";

/** The Holy Year rule: «se celebra el año jubilar cada vez que el 25 de julio … coincide en domingo» (Xunta de
 *  Galicia, Turismo de Galicia: https://www.caminodesantiago.gal/es/descubre/origenes-y-evolucion/el-ano-santo-compostelano).
 *  month is 0-based, weekday 0 is Sunday (as Date's). */
export const HOLY = { month: 6, day: 25, weekday: 0 };
/** Stamps in a credencial: the route's stages (camino.json has 33; normalize() keeps no more). */
export const STAGES = 33;
const TRIPS_KEPT = 100; // finished pilgrimages remembered

const DAY_MS = 864e5;

/** The puzzle day of a calendar date (month 0-based), as day.js dayNumber() counts it. */
export const dayOf = (y, m, d) => Math.round((Date.UTC(y, m, d) - EPOCH) / DAY_MS) + 1;

/** The calendar date of a puzzle day: {y, m (0-based), d}. */
export function dateOf(day) {
  const x = new Date(EPOCH + (day - 1) * DAY_MS);
  return { y: x.getUTCFullYear(), m: x.getUTCMonth(), d: x.getUTCDate() };
}

/** Whether `y` is a Holy Year: its 25 July falls on a Sunday (HOLY). */
export const holyYear = (y) => new Date(Date.UTC(y, HOLY.month, HOLY.day)).getUTCDay() === HOLY.weekday;

/** The puzzle day of the first Holy Year's 25 July that a pilgrimage set off on puzzle day `startDay` can reach: a
 *  stamp a day from that day on puts the last one STAGES - 1 days later. */
export function goalDay(startDay) {
  for (let y = dateOf(startDay).y; ; y++) {
    const day = dayOf(y, HOLY.month, HOLY.day);
    if (day >= startDay + STAGES - 1 && holyYear(y)) return day;
  }
}

/** The first Holy Year whose 25 July comes after puzzle `day` (an arrival too late for its goal). */
export function nextHolyYear(day) {
  let y = dateOf(day).y;
  while (!holyYear(y) || dayOf(y, HOLY.month, HOLY.day) <= day) y++;
  return y;
}

const isDay = (d) => Number.isInteger(d) && d > 0;

/** The pilgrimage as saved, cleaned: {start: day | null, stamps: [day…], end: day | null, trips: [{start, end}]}.
 *  `start` is the first puzzle day that can stamp it; stamps are whole days from `start` on, sorted, without repeats, at
 *  most STAGES; `end` is the 33rd stamp's day. Anything else (null, a string, a tampered entry) is dropped. */
export function normalize(state) {
  const s = state && typeof state === "object" && !Array.isArray(state) ? state : {};
  const start = isDay(s.start) ? s.start : null;
  const stamps = start == null || !Array.isArray(s.stamps) ? []
    : [...new Set(s.stamps.filter((d) => isDay(d) && d >= start))].sort((a, b) => a - b).slice(0, STAGES);
  const trips = (Array.isArray(s.trips) ? s.trips : [])
    .filter((x) => x && isDay(x.start) && isDay(x.end) && x.end >= x.start)
    .map((x) => ({ start: x.start, end: x.end })).slice(-TRIPS_KEPT);
  return { start, stamps, end: stamps.length === STAGES ? stamps[STAGES - 1] : null, trips };
}

/** A pilgrimage set off and not finished. */
export const walking = (state) => state.start != null && state.end == null;

/** The first day that can stamp a pilgrimage set off on puzzle `day`, whose puzzle is `puzzle` ({won, over}; over and
 *  not won is a loss): that day while it is still to play, or won without having stamped a stage of the pilgrimage
 *  before (one win, one stage); otherwise the next day. */
export const firstDay = (state, day, { won = false, over = won } = {}) =>
  !over || (won && !state.stamps.includes(day)) ? day : day + 1;

/** Set off on puzzle `day` (`puzzle` as firstDay()'s): a win that day stamps stage 1 at once; a pilgrimage that starts
 *  the next day cannot take that day's win on a later reopening. A finished pilgrimage goes to `trips`; one on the way
 *  is kept as it is, unless `giveUp` (it can no longer arrive in time, as sentences() says): then it is dropped and
 *  not counted. */
export function begin(state, day, puzzle = {}, giveUp = false) {
  const s = normalize(state);
  if (walking(s) && !giveUp) return s;
  const trips = s.end != null ? [...s.trips, { start: s.start, end: s.end }].slice(-TRIPS_KEPT) : s.trips;
  const next = normalize({ start: firstDay(s, day, puzzle), stamps: [], trips });
  return puzzle.won ? stamp(next, day) : next;
}

/** The pilgrimage with puzzle `day` won: the next stage stamped, once a day, from the start day on, at most STAGES. */
export function stamp(state, day) {
  const s = normalize(state);
  if (!walking(s) || !isDay(day) || day < s.start || s.stamps.includes(day)) return s;
  return normalize({ ...s, stamps: [...s.stamps, day] });
}

const round2 = (x) => Math.round(x * 100) / 100;

/** How far it has got: {stage (stamped so far), next (the stage to walk, or null), kmLeft (the FEAACS km of the
 *  stages still to walk, never the hex chain's), done}. */
export function progress(doc, state) {
  const stage = Math.min(state.stamps.length, doc.stages.length);
  return {
    stage,
    next: doc.stages[stage] ?? null,
    kmLeft: round2(doc.stages.slice(stage).reduce((n, s) => n + s.km, 0)),
    done: state.end != null,
  };
}

/** Arrived on or before the goal day (by default the goal of the pilgrimage's start). */
export const onTime = (state, goal = goalDay(state.start)) => state.end != null && state.end <= goal;

const km = (x) => approx(x, lang());

/** Days to spare on puzzle day `today`: the days left to win, up to the goal day, less the stages still to walk.
 *  Today counts only while it can still stamp (`playable`: its puzzle not yet over; a win today has stamped already or
 *  cannot stamp, a loss cannot). Negative when even a win every day arrives too late. */
export function slack(doc, state, today, playable) {
  const p = progress(doc, state);
  const days = goalDay(state.start) - today + (playable ? 1 : 0);
  return days - (doc.stages.length - p.stage);
}

/** Days to spare under which the tab says how many are left; with more, the deadline does not yet change a thing. */
export const SLACK_SHOWN = 30;

/** The tab's sentences for the pilgrimage on puzzle day `today`, whose puzzle is `puzzle` ({won, over}, as
 *  firstDay()'s; each sentence held to the game's copy rules, E408): {intro: [..] (before setting off), next (also
 *  before), kmLeft, daysLeft, slack (only under SLACK_SHOWN days to spare), giveUp, arrived, verdict, how: [..]}; null
 *  where it does not apply. `giveUp`, for a pilgrimage that cannot arrive even winning every day left, names the goal of
 *  one set off today instead. */
export function sentences(doc, state, today, puzzle = {}) {
  const p = progress(doc, state), playable = !(puzzle.over ?? puzzle.won);
  const goal = goalDay(state.start ?? firstDay(state, today, puzzle)), year = dateOf(goal).y;
  const out = {
    intro: [t("game.camino.intro.rule"),
      t("game.camino.intro.count", { n: doc.stages.length, from: doc.stages[0].from, to: doc.stages.at(-1).to }),
      t("game.camino.intro.goal", { year })],
    how: [t("game.camino.how.rule"), t("game.camino.how.day"), t("game.camino.how.source"), t("game.camino.how.holy")],
    next: null, kmLeft: null, daysLeft: null, slack: null, giveUp: null, arrived: null, verdict: null,
  };
  if (p.next) out.next = t("game.camino.next", { from: p.next.from, to: p.next.to, km: km(p.next.km) });
  if (state.start == null) return out;
  if (p.next) {
    out.kmLeft = t("game.camino.kmLeft", { km: km(p.kmLeft) });
    const days = goal - today, spare = slack(doc, state, today, playable);
    out.daysLeft = days > 0 ? t("game.camino.daysLeft", { n: days, fig: approx(days, lang()) })
      : days === 0 ? t("game.camino.today") : t("game.camino.past", { year });
    if (days >= 0 && spare < SLACK_SHOWN) {
      out.slack = spare < 0 ? t("game.camino.slack.late", { year })
        : spare === 0 ? t("game.camino.slack.none") : t("game.camino.slack", { n: spare, fig: approx(spare, lang()) });
    }
    if (spare < 0) out.giveUp = t("game.camino.giveUp", { year: dateOf(goalDay(firstDay(state, today, puzzle))).y });
  } else {
    out.arrived = t("game.camino.arrived", { to: doc.stages.at(-1).to });
    out.verdict = onTime(state, goal) ? t("game.camino.onTime", { year })
      : t("game.camino.late", { year, next: nextHolyYear(state.end) });
  }
  return out;
}

/** After a win on puzzle `day` that stamped a stage: «Sello nuevo en la credencial: Hontanas, etapa 13.»; null when
 *  that day stamped nothing. */
export function stampNews(doc, state, day) {
  const k = state.stamps.indexOf(day);
  return k < 0 ? null : t("game.camino.news", { to: doc.stages[k].to, n: k + 1 });
}

/** What the credencial shares: the stages walked, a square per stage (🟨 stamped, ⬜ not) in rows of eleven, where it
 *  goes next or when it arrived, and the game's link. */
export function shareText(doc, state, url) {
  const p = progress(doc, state), n = doc.stages.length;
  const squares = doc.stages.map((_, k) => (k < p.stage ? "🟨" : "⬜"));
  const rows = [];
  for (let k = 0; k < n; k += 11) rows.push(squares.slice(k, k + 11).join(""));
  const last = p.done
    ? t(onTime(state) ? "game.camino.share.onTime" : "game.camino.share.late", { to: doc.stages.at(-1).to, year: dateOf(goalDay(state.start)).y })
    : state.start == null ? null : t("game.camino.share.next", { to: p.next.to });
  return [t("game.camino.share.head", { route: doc.route.name, game: t("game.title"), n: p.stage, total: n }), ...rows, last, url]
    .filter((x) => x != null).join("\n");
}
