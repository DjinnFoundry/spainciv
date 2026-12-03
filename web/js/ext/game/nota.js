// The mark of a finished «Tres ciudades» game, without the DOM: its points as a share of the best game the search found
// in the same community (in all of Spain for a free game), from partida_mejor.json (DECISIONS A209, E509, E510). The
// reference is a game code, played again here through partida.js, so it is never compared on other data or rules: a
// code that fails or was made on other data gives no reference and the panel shows no mark.
import { approxPct } from "../../approx.js";
import { t } from "../../i18n.js";
import * as P from "./partida.js";

export const FREE = "free"; // partida_mejor.json's key for the free game: all of Spain

/** The reference a game is compared with: the day's community for a daily game or a challenge, all of Spain for a free
 *  one. */
export const referenceKey = (game) => game.region ?? FREE;

const memo = new WeakMap(); // data → Map(key → {game, total} | null)

/** The reference of `game` ({game, total}: the best game the search found, played again on this data) or null: no
 *  file, no entry, a code the rules refuse, or one made on other data. `data.best` is partida_mejor.json's `best`. */
export function benchmark(data, game) {
  const key = referenceKey(game);
  let byKey = memo.get(data);
  if (!byKey) memo.set(data, (byKey = new Map()));
  if (!byKey.has(key)) {
    const code = data.best?.[key]?.code;
    let ref = null;
    try {
      const r = code ? P.decode(data, code) : null;
      if (r?.game && !r.warning && r.game.over && r.game.mode === "free") ref = { game: r.game, total: P.score(r.game).total };
    } catch (err) {
      console.warn(err);
    }
    byKey.set(key, ref);
  }
  return byKey.get(key);
}

/** A game's points as a share of the reference's, both rounded as the score table shows them (E509); null without a
 *  reference. */
export const rating = (total, bench) => (bench?.total > 0 ? total / bench.total : null);

/** What the end of a game says about its mark, one rounded figure (A129); `shared`: someone else's game, in the third
 *  person. From 1 on it says the game beats the reference. null without a reference or without points. */
export function notaSentence(game, bench, lang, shared = false) {
  const total = P.score(game).total, r = rating(total, bench);
  if (r == null || total <= 0) return null;
  const key = (k) => `game.pt.nota.${shared ? `shared${k[0].toUpperCase()}${k.slice(1)}` : k}`;
  return r >= 1 ? t(key("beat")) : t(key("s"), { pct: approxPct(r, lang) });
}

/** The share text's line about the mark, with no place (E246); null without a reference or without points. */
export function notaShare(game, bench, lang) {
  const total = P.score(game).total, r = rating(total, bench);
  if (r == null || total <= 0) return null;
  const line = r >= 1 ? t("game.pt.share.notaBeat") : t("game.pt.share.nota", { pct: approxPct(r, lang) });
  return line[0].toUpperCase() + line.slice(1);
}
