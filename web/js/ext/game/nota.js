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
 *  file, no entry, a code the rules refuse, one made on other data or rules, or a game of earlier rules (A445).
 *  `data.best` is partida_mejor.json's `best`: a community's reference is a daily game in it (A446), the free one a
 *  free game. */
export function benchmark(data, game) {
  if (game.version != null && game.version !== P.VERSION) return null;
  const key = referenceKey(game);
  let byKey = memo.get(data);
  if (!byKey) memo.set(data, (byKey = new Map()));
  if (!byKey.has(key)) {
    const code = data.best?.[key]?.code;
    let ref = null;
    try {
      const r = code ? P.decode(data, code) : null;
      if (r?.game && !r.warning && r.game.over && r.game.region === (key === FREE ? null : key)) ref = { game: r.game, total: P.score(r.game).total };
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

export const UNDER = 0.001; // below this share a rounded percentage would read as zero: «less than 0.1 %» instead

/** How a total compares with the reference: "beat" (more points), "equal" (the same points), "under" (less than
 *  UNDER of them), "s" (a share), or null without a reference or without points. Both totals are whole points. */
export function notaKind(total, bench) {
  const r = rating(total, bench);
  if (r == null || total <= 0) return null;
  if (total > bench.total) return "beat";
  if (total === bench.total) return "equal";
  return r < UNDER ? "under" : "s";
}

const cap = (s) => s[0].toUpperCase() + s.slice(1);

/** What the end of a game says about its mark, one rounded figure (A129); `shared`: someone else's game, in the third
 *  person. null without a reference or without points. */
export function notaSentence(game, bench, lang, shared = false) {
  const total = P.score(game).total, kind = notaKind(total, bench);
  if (!kind) return null;
  return t(`game.pt.nota.${shared ? `shared${cap(kind)}` : kind}`, { pct: approxPct(rating(total, bench), lang) });
}

/** The share text's line about the mark, with no place (E246); null without a reference or without points. */
export function notaShare(game, bench, lang) {
  const total = P.score(game).total, kind = notaKind(total, bench);
  if (!kind) return null;
  return cap(t(`game.pt.share.nota${kind === "s" ? "" : cap(kind)}`, { pct: approxPct(rating(total, bench), lang) }));
}

/** Whether the end of `game` must keep the reference's places to itself: it is today's community (a challenge of
 *  another day in the same 17-day round, or a game passed for today) and today's daily game is not over, so its cities
 *  and its map would tell the player where to found today (E246). Only the sentence and the exact figures show. */
export const hidesPlaces = (game, day, dailyOver) => !dailyOver && referenceKey(game) === P.dailyRegion(day);

/** The game hatched on the map beside `game`: the reference when the player asked for it and its places may show,
 *  else the game passed for the same day (`rival`, once shown), else none. */
export function hatched(data, game, { benchOn, places, rival }) {
  if (benchOn && places) {
    const ref = benchmark(data, game)?.game;
    if (ref) return ref;
  }
  return rival?.game ?? null;
}
