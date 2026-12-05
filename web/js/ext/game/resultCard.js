// The day's result as a 1200 × 630 card for «Descargar imagen»: the puzzle number, «Reto» for an earlier day played
// again, the mode, the level above 1 (with its own frame, DECISIONS E733), the best distance in a
// large hexagon, a hexagon per guess in its square's colour, the points, tries and clues, what each colour means (and
// that those distances are a rule of the game) and the site. It takes no hex and draws no map, so the picture cannot give today's answer away to anyone yet to play
// (DECISIONS E246).
import { SANS, SERIF, fit } from "../../app/share.js";
import { int } from "../../format.js";
import { t } from "../../i18n.js";
import { BANDS, CLUES, LOST, SQUARES, SQUARE_COLOR, score, square } from "./puzzle.js";
import { guessesOf } from "./levels.js";
import { CARD_H, CARD_W, DIM_GOLD, GOLD, cardSite, frameCard, hexagon, levelFrame, newCard } from "./card.js";

const INK = "#14100a";
const EMPTY = "rgba(201,164,92,.45)"; // a try not used

/** The card for a finished game: {day, kms (one per guess), won, clues (shown), mode, level (levels.js), reto}. */
export function resultCard({ day, kms, won, clues, mode = "normal", level = 1, reto = false }) {
  const { cv, ctx } = newCard();
  const max = guessesOf(level);
  const best = Math.min(...kms);

  // The best distance in a large gold hexagon, left.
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
  ctx.font = `bold ${won ? 78 : 140}px ${SERIF}`;
  ctx.fillText(fit(ctx, won ? t("game.km", { n: int(best) }) : LOST, 1.5 * hr), hx, hy);

  // The title, the number and the mode, right.
  const x = 580, right = CARD_W - 48, width = right - x;
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = "#b9ab88";
  ctx.font = `italic 26px ${SERIF}`;
  ctx.fillText(fit(ctx, t("game.title"), width), x, 110);
  ctx.fillStyle = GOLD;
  ctx.font = `44px ${SERIF}`;
  const number = t("game.day", { n: day });
  const label = [number, ...(reto ? [t("game.reto.label")] : []), ...(mode === "normal" ? [] : [t(`game.mode.${mode}`)]),
    ...(level > 1 ? [t("game.level.name", { n: level })] : [])];
  ctx.fillText(fit(ctx, label.join(" · "), width), x, 166);
  ctx.fillStyle = DIM_GOLD;
  ctx.fillRect(x, 190, width, 2);

  // A hexagon per try: the guess's square colour, or an outline for a try not used.
  const r = 34, step = 84;
  for (let k = 0; k < max; k++) {
    hexagon(ctx, x + r + k * step, 262, r);
    if (k < kms.length) {
      ctx.fillStyle = SQUARE_COLOR[square(kms[k])];
      ctx.fill();
    } else {
      ctx.lineWidth = 2;
      ctx.strokeStyle = EMPTY;
      ctx.stroke();
    }
  }

  ctx.fillStyle = "#f3e6c4";
  ctx.font = `26px ${SERIF}`;
  ctx.fillText(fit(ctx, t("game.card.result", { points: t("game.points", { n: score({ kms, won, clues }) }), tries: kms.length,
    max, clues, cluesMax: CLUES.length }), width), x, 364);

  // What each colour means.
  ctx.font = `18px ${SANS}`;
  ctx.textBaseline = "middle";
  const labels = [...BANDS.map((b) => `≤ ${t("game.km", { n: b })}`), `> ${t("game.km", { n: BANDS[BANDS.length - 1] })}`];
  const col = width / SQUARES.length;
  SQUARES.forEach((sq, k) => {
    const cx = x + k * col;
    hexagon(ctx, cx + 11, 436, 11);
    ctx.fillStyle = SQUARE_COLOR[sq];
    ctx.fill();
    ctx.fillStyle = "#d8cba8";
    ctx.fillText(fit(ctx, labels[k], col - 34), cx + 28, 437);
  });
  ctx.fillStyle = "#b9ab88";
  ctx.font = `italic 17px ${SANS}`;
  ctx.fillText(fit(ctx, t("game.card.rule"), width), x, 472); // the bands are a game convention, also off the site

  ctx.textBaseline = "alphabetic";
  cardSite(ctx, x, CARD_H - 60, width);
  frameCard(ctx);
  if (level > 1) levelFrame(ctx);
  return cv;
}
