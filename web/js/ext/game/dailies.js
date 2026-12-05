// The day's three dailies, by their tab in the game dock: the hex ("today"), the request ("request") and the daily game
// of «Tres ciudades» ("partida"). Each keeps its stats with `lastDay`, the last day it counted (puzzle.js and
// partida.js recordResult), so which are over today is read from storage, without the puzzles' data. The end screens
// say which are left and point to them, and the tabs mark the ones over (index.js).
import { esc } from "../../format.js";
import { t } from "../../i18n.js";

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

/** A daily's last line without the dock's footer (a panel made on its own): only `next`. */
export const nextLine = (own, next) => `<p class="muted">${esc(t(next))}</p>`;
