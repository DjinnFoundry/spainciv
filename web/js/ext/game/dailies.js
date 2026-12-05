// The day's three dailies, by their tab in the game dock: the hex ("today"), the request ("request") and the daily game
// of «Tres ciudades» ("partida"). Each keeps its stats with `lastDay`, the last day it counted (puzzle.js and
// partida.js recordResult), so which are over today is read from storage, without the puzzles' data. The end screens
// say which are left and point to them, the tabs mark the ones over (index.js), and the end's last line says how long
// until the next ones, at local midnight (dayNumber counts local days).
import { dateOfDay } from "../../day.js";
import { esc } from "../../format.js";
import { t } from "../../i18n.js";
import { guessesOf } from "./levels.js";
import { currentStreak, shareHead as hexHead } from "./puzzle.js";
import { shareHead as requestHead } from "./requests.js";

export const DAILY_TABS = Object.freeze(["today", "request", "partida"]);

/** {today, request, partida}: whether each daily of day `day` is over. `game` is the "game" entry (the hex's stats and
 *  the request's), `partida` the "partida" entry. */
export function doneToday({ game, partida }, day) {
  return { today: game?.stats?.lastDay === day, request: game?.requestStats?.lastDay === day, partida: partida?.stats?.lastDay === day };
}

/** The dailies of `tabs` (the dock's) not over yet besides `own`, in DAILY_TABS order. */
export const leftToday = (done, tabs, own) => DAILY_TABS.filter((id) => id !== own && tabs.includes(id) && !done[id]);

/** «Hoy te queda: [el encargo] [Tres ciudades]» with a button per daily left, or "" when none is. */
export function leftHtml(left) {
  if (!left.length) return "";
  const buttons = left.map((id) => `<button type="button" class="btn" data-goto="${id}">${esc(t(`game.left.${id}`))}</button>`);
  return `<p class="gm-left">${esc(t("game.left"))} ${buttons.join(" ")}</p>`;
}

/** The top-bar button's reminder for a player who has played the hex before and not today: {streak} (the wins in a
 *  row that today's win would extend, 0 for none), or null. */
export function reminder(stats, day) {
  if (!(stats?.played > 0) || stats.lastDay === day) return null;
  return { streak: currentStreak(stats, day) };
}

/** «Copiar mi día»: the day's share heads, one line per daily the diary logged for day `day` (diary.js entries), in
 *  DAILY_TABS order, then `url`; null with fewer than two. The heads name no place (E246). */
export function dayText(entries, day, url) {
  const of = (k) => entries.find((e) => e.k === k && e.day === day);
  const hex = of("hex"), req = of("req"), pt = of("pt");
  const lines = [
    hex && hexHead({ day, tries: hex.tries, won: hex.won, points: hex.points, max: guessesOf(hex.level ?? 1), mode: hex.mode, level: hex.level ?? 1 }),
    req && requestHead({ day, tries: req.tries, won: req.won }),
    pt && (pt.won ? `${t("game.pt.share.daily", { n: day })} · ${t("game.pt.victory")}` : t("game.pt.share.daily", { n: day })),
  ].filter(Boolean);
  return lines.length >= 2 ? [...lines, url].join("\n") : null;
}

/** Whole minutes from `now` (ms) to the local midnight that starts day `day + 1`; 0 once it has passed. */
export const minutesToNext = (day, now = Date.now()) => Math.max(0, Math.ceil((dateOfDay(day + 1).getTime() - now) / 6e4));

/** «Faltan 3 h 12 min para medianoche.», or, past it, that the next games are out. */
export function clockText(minutes) {
  if (minutes <= 0) return t("game.clock.now");
  const h = Math.floor(minutes / 60), m = minutes % 60;
  const time = !h ? t("game.clock.m", { m }) : m ? t("game.clock.hm", { h, m }) : t("game.clock.h", { h });
  return t("game.clock", { n: h || m, time }); // «Falta 1 h», «Faltan 2 h 5 min»
}

/** A daily's last line: `next` (its «mañana») and, given the day it plays, the time left until midnight in a span
 *  index.js refreshes every minute ([data-clock] holds the day). A panel made on its own has no day: `next` alone. */
export const nextLine = (own, next, day = null) => `<p class="muted">${esc(t(next))}${day == null ? ""
  : ` <span class="gm-clock" data-clock="${day}">${esc(clockText(minutesToNext(day)))}</span>`}</p>`;

/** Rewrites every clock under `root` (nextLine's spans) for `now`. */
export function tickClocks(root, now = Date.now()) {
  root?.querySelectorAll("[data-clock]").forEach((el) => (el.textContent = clockText(minutesToNext(Number(el.dataset.clock), now))));
}
