// What the game's two 1200 × 630 cards share (the album's, albumPanel.js albumCard, and the day's result,
// resultCard.js): the size, the background, the gold frame (and the level's, levelFrame), the site's address and a
// hexagon for the glyphs.
import { SERIF, fit, siteLabel } from "../../app/share.js";

export const CARD_W = 1200;
export const CARD_H = 630;
export const GOLD = "#ecd08e";
export const DIM_GOLD = "#c9a45c";

/** A blank card: {cv, ctx}, painted with the background. */
export function newCard() {
  const cv = document.createElement("canvas");
  cv.width = CARD_W;
  cv.height = CARD_H;
  const ctx = cv.getContext("2d");
  const bg = ctx.createLinearGradient(0, 0, 0, CARD_H);
  bg.addColorStop(0, "#1a2a3c");
  bg.addColorStop(1, "#0f1822");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, CARD_W, CARD_H);
  return { cv, ctx };
}

/** The site's address at (x, y), at most `maxW` wide. */
export function cardSite(ctx, x, y, maxW) {
  ctx.fillStyle = DIM_GOLD;
  ctx.font = `bold 20px ${SERIF}`;
  ctx.fillText(fit(ctx, siteLabel(), maxW), x, y);
}

/** The gold frame round the card. */
export function frameCard(ctx) {
  ctx.strokeStyle = "rgba(201,164,92,.85)";
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, CARD_W - 2, CARD_H - 2);
}

/** The frame of a game played above level 1, its reward (resultCard.js, DECISIONS E733): a second, heavier gold rule
 *  inside the card's frame and a gold hexagon at each corner. */
export function levelFrame(ctx) {
  const inset = 14, r = 12;
  ctx.strokeStyle = GOLD;
  ctx.lineWidth = 4;
  ctx.strokeRect(inset, inset, CARD_W - 2 * inset, CARD_H - 2 * inset);
  for (const [x, y] of [[inset, inset], [CARD_W - inset, inset], [inset, CARD_H - inset], [CARD_W - inset, CARD_H - inset]]) {
    hexagon(ctx, x, y, r);
    ctx.fillStyle = GOLD;
    ctx.fill();
  }
}

/** A pointy-top hexagon of radius `r` centred on (x, y), as the current path. */
export function hexagon(ctx, x, y, r) {
  ctx.beginPath();
  for (let k = 0; k < 6; k++) {
    const a = Math.PI / 6 + (k * Math.PI) / 3;
    ctx[k ? "lineTo" : "moveTo"](x + r * Math.cos(a), y + r * Math.sin(a));
  }
  ctx.closePath();
}
