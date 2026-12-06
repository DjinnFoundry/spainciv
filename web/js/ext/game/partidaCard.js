// A finished «Tres ciudades» game as a 1200 × 630 card (card.js) for «Descargar imagen»: the title and the day's
// community, the score in a large hexagon, the Heritage victory, the points of each part, the mark against the best
// game the search found (A209) and the site. A free game also draws Spain's land with its territories. A daily card
// names the day's community, the same for every player that day, but draws no map and names no city, so it cannot show
// anyone yet to play where the points are (DECISIONS E246, A133). A scenario's card (A353) names it in the title, says
// whether its goal was met in place of the victory and leaves out the breakdown of its one scoring part.
import { country } from "../../app/country.js";
import { SANS, SERIF, fit } from "../../app/share.js";
import { int } from "../../format.js";
import { t } from "../../i18n.js";
import { landBox } from "./albumPanel.js";
import { CARD_H, CARD_W, DIM_GOLD, GOLD, cardSite, frameCard, hexagon, newCard } from "./card.js";
import { COLORS, EMOJI, heritageVictory, objective, partsOf } from "./partida.js";

const SEA = "#0d2a47";
const LAND = "rgb(78,74,62)";
const INK = "#14100a";

// Spain's land at k px per map km with the land box's corner at (x0, y0), the territories in their cities' colours.
function paintMap(ctx, game, w, k, x0, y0) {
  const { grid, raw } = w, box = landBox(w);
  const X = (x) => x0 + (x - box.x) * k, Y = (y) => y0 + (y - box.y) * k;
  const cw = grid.W * k + 0.6, ch = grid.H * k + 0.6;
  for (let i = 0; i < grid.size; i++) {
    if (raw.owner[i] < 0) continue;
    const city = game.held.get(i);
    ctx.fillStyle = city == null ? LAND : COLORS[city];
    ctx.fillRect(X(grid.cx(i) - grid.W / 2), Y(grid.cy(i) - grid.H / 2), cw, ch);
  }
}

// The sizes the card's line of parts may take (fitSize).
export const PARTS_SIZE = Object.freeze({ max: 22, step: 1, min: 13 });

/** Sets on `ctx` the largest font(px) from `max` down by `step` (no smaller than `min`) at which `text` is at most
 *  `maxW` wide, and returns its size; at `min` the text may still be wider (fit() then cuts it). */
export function fitSize(ctx, text, maxW, font, { max = 110, step = 6, min = 40 } = {}) {
  let px = max;
  ctx.font = font(px);
  while (ctx.measureText(text).width > maxW && px - step >= min) ctx.font = font((px -= step));
  return px;
}

/** The card of a finished game, with its score s (partida.js score), the day's community's name and the line of its
 *  mark (nota.js notaShare; none without a reference). */
export function partidaCard(game, s, w, region = "", nota = "") {
  const { cv, ctx } = newCard();
  const v = heritageVictory(game), sc = game.data.scenario;
  const free = game.mode !== "daily";

  if (free) {
    const mapW = 560, pad = 28, box = landBox(w), mapH = CARD_H - 2 * pad - 24;
    const kx = Math.min((mapW - 2 * pad) / box.w, mapH / box.h);
    ctx.fillStyle = SEA;
    ctx.fillRect(pad, pad, mapW - 2 * pad, CARD_H - 2 * pad);
    paintMap(ctx, game, w, kx, pad + (mapW - 2 * pad - box.w * kx) / 2, pad + (mapH - box.h * kx) / 2);
    // The licence notice the boundaries must carry, under the map (as the album's card).
    const notice = (country().notices || []).join(" · ");
    if (notice) {
      ctx.font = `12px ${SANS}`;
      ctx.fillStyle = "#d8cba8";
      ctx.textBaseline = "middle";
      ctx.fillText(fit(ctx, notice, mapW - 2 * pad - 16), pad + 8, CARD_H - pad - 12);
    }
  } else {
    const hx = 300, hy = CARD_H / 2, hr = 200;
    hexagon(ctx, hx, hy, hr);
    ctx.fillStyle = DIM_GOLD;
    ctx.fill();
    ctx.lineWidth = 6;
    ctx.strokeStyle = GOLD;
    ctx.stroke();
    ctx.fillStyle = INK;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    // The score whole: five digits do not fit the hexagon at 110 px, so the size comes down until they do.
    fitSize(ctx, int(s.total), 1.5 * hr, (px) => `bold ${px}px ${SERIF}`);
    ctx.fillText(fit(ctx, int(s.total), 1.5 * hr), hx, hy - 10);
    ctx.font = `30px ${SERIF}`;
    ctx.fillText(fit(ctx, t("game.pt.points"), 1.5 * hr), hx, hy + 70);
  }

  const x = free ? 590 : 580, right = CARD_W - 48, width = right - x;
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = "#b9ab88";
  ctx.font = `italic 26px ${SERIF}`;
  ctx.fillText(fit(ctx, sc ? t("game.pt.name1900") : t("game.pt.name"), width), x, 110);
  ctx.fillStyle = GOLD;
  ctx.font = `40px ${SERIF}`;
  const head = free ? t("game.pt.mode.free") : t("game.pt.cardDaily", { n: game.day, region });
  ctx.fillText(fit(ctx, head, width), x, 162);
  ctx.fillStyle = DIM_GOLD;
  ctx.fillRect(x, 186, width, 2);

  ctx.fillStyle = "#f3e6c4";
  if (free) {
    ctx.font = `bold 64px ${SERIF}`;
    ctx.fillText(fit(ctx, `${int(s.total)} ${t("game.pt.points")}`, width), x, 268);
  }
  ctx.font = `26px ${SERIF}`;
  const y0 = free ? 330 : 260;
  const headline = sc ? t(objective(game).grew ? "game.pt.goal" : "game.pt.noGoal") : t(v.won ? "game.pt.victory" : "game.pt.noVictory");
  ctx.fillText(fit(ctx, headline, width), x, y0);
  ctx.font = `17px ${SANS}`;
  ctx.fillStyle = "#d8cba8";
  ctx.fillText(fit(ctx, v.classes.map((c) => t(`game.pt.class.${c}`)).join(" · "), width), x, y0 + 38); // the classes reached
  const parts = partsOf(game.data, game.rules);
  if (parts.length > 1) { // a scenario's one part is the score itself
    // Nine parts do not fit the column at 22 px: the size comes down until they do, so none is cut off.
    const line = parts.map((p) => `${EMOJI[p]} ${int(Math.round(s.parts[p]))}`).join("  ");
    fitSize(ctx, line, width, (px) => `${px}px ${SANS}`, PARTS_SIZE);
    ctx.fillStyle = "#f3e6c4";
    ctx.fillText(fit(ctx, line, width), x, y0 + 96);
  }
  ctx.font = `italic 16px ${SANS}`;
  ctx.fillStyle = "#b9ab88";
  ctx.fillText(fit(ctx, t(sc ? "game.pt.cardRule1900" : "game.pt.cardRule"), width), x, y0 + 132);
  if (nota) {
    ctx.font = `22px ${SERIF}`;
    ctx.fillStyle = GOLD;
    ctx.fillText(fit(ctx, nota, width), x, y0 + 180);
  }

  cardSite(ctx, x, CARD_H - 60, width);
  frameCard(ctx);
  return cv;
}
