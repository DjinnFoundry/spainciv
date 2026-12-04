// The diary's week as a 1200 × 630 card for «Descargar imagen» (DECISIONS A141), in the family of the game's other
// cards (card.js) and without a map: a row per puzzle day with its date, a hexagon for the hex of the day (green, the
// colour of a win's band, an outline with X for a loss, an empty outline for a day not played), a square for the
// request (green or red), a triangle for the daily «Tres ciudades» (green with the Heritage victory, an outline
// without it), a flag per expedition (five at most, then «+n») and, from two days back, the day's place or
// the province it added to the album. Today's and yesterday's rows name no place (E246); the rows come from
// diaryPanel.js cardRows.
import { SANS, SERIF, fit } from "../../app/share.js";
import { t } from "../../i18n.js";
import { HIT_KM, LOST, SQUARE_COLOR } from "./puzzle.js";
import { CARD_H, CARD_W, DIM_GOLD, GOLD, cardSite, frameCard, hexagon, newCard } from "./card.js";

const WON = SQUARE_COLOR["🟩"], MISSED = SQUARE_COLOR["🟥"];
const TEXT = "#f3e6c4", SOFT = "#b9ab88", FAINT = "rgba(201,164,92,.45)";
const MAX_FLAGS = 5;
const X0 = 60, RIGHT = CARD_W - 60;
const COL = { hex: 300, req: 350, pt: 390, flags: 428, text: 590 };
const ROW0 = 196, STEP = 50;

function flag(ctx, x, y) {
  ctx.fillStyle = GOLD;
  ctx.fillRect(x, y - 12, 2, 24);
  ctx.beginPath();
  ctx.moveTo(x + 2, y - 12);
  ctx.lineTo(x + 16, y - 7);
  ctx.lineTo(x + 2, y - 2);
  ctx.closePath();
  ctx.fill();
}

// The request's mark: a square, so it is never taken for the hex's green hexagon.
function reqGlyph(ctx, x, y, r, won) {
  ctx.fillStyle = won ? WON : MISSED;
  ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
}

// The daily «Tres ciudades»'s mark: a triangle, so it is taken for neither the hexagon nor the square.
function ptGlyph(ctx, x, y, r, won) {
  ctx.beginPath();
  ctx.moveTo(x, y - r);
  ctx.lineTo(x + r, y + r * 0.8);
  ctx.lineTo(x - r, y + r * 0.8);
  ctx.closePath();
  if (won) {
    ctx.fillStyle = WON;
    ctx.fill();
    return;
  }
  ctx.lineWidth = 2;
  ctx.strokeStyle = GOLD;
  ctx.stroke();
}

function hexGlyph(ctx, x, y, r, hex) {
  hexagon(ctx, x, y, r);
  if (hex?.won) {
    ctx.fillStyle = WON;
    ctx.fill();
    return;
  }
  ctx.lineWidth = 2;
  ctx.strokeStyle = FAINT;
  ctx.stroke();
  if (!hex) return;
  ctx.fillStyle = TEXT;
  ctx.font = `bold ${Math.round(r * 1.1)}px ${SERIF}`;
  ctx.textAlign = "center";
  ctx.fillText(LOST, x, y + 1);
  ctx.textAlign = "left";
}

/** The card for rows [{date, today, hex: {won}|null, req: {won}|null, pt: {won}|null, xp, text}], oldest first. */
export function diaryCard(rows) {
  const { cv, ctx } = newCard();
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = SOFT;
  ctx.font = `italic 26px ${SERIF}`;
  ctx.fillText(fit(ctx, t("game.diary.title"), RIGHT - X0), X0, 82);
  ctx.fillStyle = GOLD;
  ctx.font = `40px ${SERIF}`;
  ctx.fillText(fit(ctx, t("game.diary.card.week", { from: rows[0].date, to: rows.at(-1).date }), RIGHT - X0), X0, 132);
  ctx.fillStyle = DIM_GOLD;
  ctx.fillRect(X0, 152, RIGHT - X0, 2);

  ctx.textBaseline = "middle";
  rows.forEach((r, k) => {
    const y = ROW0 + k * STEP;
    ctx.fillStyle = r.today ? GOLD : TEXT;
    ctx.font = `${r.today ? "bold " : ""}22px ${SERIF}`;
    ctx.fillText(fit(ctx, r.date, COL.hex - 30 - X0), X0, y);
    hexGlyph(ctx, COL.hex, y, 18, r.hex);
    if (r.req) reqGlyph(ctx, COL.req, y, 11, r.req.won);
    if (r.pt) ptGlyph(ctx, COL.pt, y, 12, r.pt.won);
    for (let f = 0; f < Math.min(r.xp, MAX_FLAGS); f++) flag(ctx, COL.flags + f * 22, y);
    if (r.xp > MAX_FLAGS) {
      ctx.fillStyle = GOLD;
      ctx.font = `16px ${SANS}`;
      ctx.fillText(`+${r.xp - MAX_FLAGS}`, COL.flags + MAX_FLAGS * 22, y);
    }
    const quiet = r.today || r.yesterday; // no place on these rows (E246): their word is set apart
    ctx.fillStyle = quiet ? SOFT : TEXT;
    ctx.font = `${quiet ? "italic " : ""}21px ${SERIF}`;
    ctx.fillText(fit(ctx, r.text, RIGHT - COL.text), COL.text, y);
  });

  // What each glyph means; a win's colour is the first band of the game's distances, and its label gives that band's
  // distance (a convention of the game).
  const legend = [
    [
      [(x, y) => hexGlyph(ctx, x, y, 10, { won: true }), t("game.diary.card.won", { km: t("game.km", { n: HIT_KM }) })],
      [(x, y) => hexGlyph(ctx, x, y, 10, { won: false }), t("game.diary.card.lost")],
      [(x, y) => hexGlyph(ctx, x, y, 10, null), t("game.diary.card.unplayed")],
      [(x, y) => flag(ctx, x - 6, y), t("game.diary.card.xp")],
    ],
    [
      [(x, y) => reqGlyph(ctx, x, y, 7, true), t("game.diary.card.reqWon")],
      [(x, y) => reqGlyph(ctx, x, y, 7, false), t("game.diary.card.reqLost")],
      [(x, y) => ptGlyph(ctx, x, y, 8, true), t("game.diary.card.ptWon")],
      [(x, y) => ptGlyph(ctx, x, y, 8, false), t("game.diary.card.ptPlayed")],
    ],
  ];
  // Two lines under the rows; on each, every entry as wide as its label, the space left shared out between them
  // (labels differ a lot in length).
  const GLYPH = 26, room = RIGHT - X0;
  ctx.font = `16px ${SANS}`;
  legend.forEach((line, n) => {
    const ly = ROW0 + 6 * STEP + 44 + n * 30;
    const widths = line.map(([, label]) => GLYPH + ctx.measureText(label).width);
    const used = widths.reduce((a, b) => a + b, 0);
    const gap = Math.max(12, (room - used) / (line.length - 1)), scale = Math.min(1, (room - gap * (line.length - 1)) / used);
    let x = X0;
    line.forEach(([glyph, label], k) => {
      const width = widths[k] * scale;
      glyph(x + 10, ly);
      ctx.fillStyle = "#d8cba8";
      ctx.font = `16px ${SANS}`;
      ctx.fillText(fit(ctx, label, width - GLYPH), x + GLYPH, ly + 1);
      x += width + gap;
    });
  });

  ctx.textBaseline = "alphabetic";
  cardSite(ctx, X0, CARD_H - 22, RIGHT - X0);
  frameCard(ctx);
  return cv;
}
