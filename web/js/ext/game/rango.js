// The ranks of «Tres ciudades», without the DOM: a city has the rank of aldea, villa, ciudad or urbe by the Padrón
// residents of its territory that year, with the cuts of art. 26.1 of Ley 7/1985 (rangos.json), and each rank adds the
// services that paragraph lists. rangoPanel.js draws it; tests/test_rango_js.py runs it in node on Spain's data
// (DECISIONS A346-A348, E656-E658).
//
// The territory only grows, so a city's territory at any turn's end follows from its cells and the log: nothing goes
// into the game code, and a game read back from its code climbs the same ranks. Ranks score no points (A348): the
// residents already score.
import { approx } from "../../approx.js";
import { lang, t } from "../../i18n.js";
import { TURNS, frontier, playYear, ring, siteKnown, yearOf } from "./partida.js";

export const EMOJI = "🏘️";

/** The ranks' view of rangos.json. */
export function rangoData(doc) {
  return { doc, ranks: doc.ranks, cuts: doc.ranks.slice(1).map((r) => r.over) };
}

/** The rank (an index in rd.ranks) of a territory of `n` residents: how many cuts it is over. Strict, as the law's
 *  «población superior a». */
export const rankOf = (rd, n) => rd.cuts.filter((over) => n > over).length;

/** The Padrón residents of `cells` in `year` (territoryYields's `people`). */
export const peopleOf = (data, cells, year) => cells.reduce((s, c) => s + data.popOf(c, year), 0);

/** City k's territory once turn `turn` is played: the cells it was founded with and the hexes it took at the end of
 *  that turn and the ones before. */
export function cellsAt(game, k, turn) {
  const c = game.cities[k];
  return c.cells.slice(0, c.start + game.log.filter((e) => e.k === k && e.turn <= turn).length);
}

/** City k's ranks: as founded (`turn` null, the ring in its year) and once each scored turn is played:
 *  [{turn, year, people, rank}]. */
export function ladder(rd, game, k) {
  const c = game.cities[k], at = (turn, cells, year) => {
    const people = peopleOf(game.data, cells, year);
    return { turn, year, people, rank: rankOf(rd, people) };
  };
  const out = [at(null, c.cells.slice(0, c.start), yearOf(c.founded))];
  for (let turn = c.founded; turn < Math.min(game.turn, TURNS); turn++) out.push(at(turn, cellsAt(game, k, turn), yearOf(turn)));
  return out;
}

/** Every change of rank, by turn and city: [{turn, k, from, to}] (to > from: a promotion). */
export function changes(rd, game) {
  const out = [];
  game.cities.forEach((_, k) => {
    const l = ladder(rd, game, k);
    for (let i = 1; i < l.length; i++) if (l[i].rank !== l[i - 1].rank) out.push({ turn: l[i].turn, k, from: l[i - 1].rank, to: l[i].rank });
  });
  return out.sort((a, b) => a.turn - b.turn || a.k - b.k);
}

/** City k's rank now: its territory in the year being played (the city card's residents). */
export const rankNow = (rd, game, k) => rankOf(rd, peopleOf(game.data, game.cities[k].cells, playYear(game)));

/** The rank city k would have with `cell` too, in the year being played, when that is higher than its rank now; else
 *  null. */
export function promotes(rd, game, k, cell) {
  const c = game.cities[k], year = playYear(game), now = rankNow(rd, game, k);
  const next = rankOf(rd, peopleOf(game.data, [...c.cells, cell], year));
  return next > now ? next : null;
}

/** The rank a city founded on `cell` this turn would start with; null while the site is not known (E500). */
export const siteRank = (rd, game, cell) => (siteKnown(game, cell) ? rankOf(rd, peopleOf(game.data, ring(game, cell), yearOf(game.turn))) : null);

/** The residents city k lacks for the next rank now ({n, rank}), or null at the top. */
export function shortOf(rd, game, k) {
  const now = rankNow(rd, game, k);
  if (now >= rd.cuts.length) return null;
  return { n: rd.cuts[now] + 1 - peopleOf(game.data, game.cities[k].cells, playYear(game)), rank: now + 1 };
}

// --- what the ranks say -----------------------------------------------------------------------------------------------

const list = (names) => new Intl.ListFormat(lang(), { type: "conjunction" }).format(names);
const nameOf = (rd, i) => rd.ranks[i].name;
// The services ranks (from, to] open, as one list.
const opened = (rd, from, to) => list(rd.ranks.slice(from + 1, to + 1).flatMap((r) => r.services.map((s) => s.name)));

/** The card's line: the rank now and the services its paragraph lists, which above the first rank add to those of the
 *  ranks below («además», says the law). */
export function cityLine(rd, game, k) {
  const i = rankNow(rd, game, k), r = rd.ranks[i];
  return t(i ? "game.rg.cityAdds" : "game.rg.city", { rank: r.name, list: list(r.services.map((s) => s.name)) });
}

/** The card's sentence on city k's last change of rank, while the log may have scrolled it away; null without any. */
export function changeSentence(rd, game, k) {
  const c = changes(rd, game).filter((x) => x.k === k).at(-1);
  return c ? t(c.to > c.from ? "game.rg.wentUp" : "game.rg.wentDown", { rank: nameOf(rd, c.to), year: yearOf(c.turn) }) : null;
}

/** The card's sentence: how many residents city k lacks for the next rank, one rounded figure; null at the top. */
export function citySentence(rd, game, k) {
  const s = shortOf(rd, game, k);
  if (!s) return null;
  const vars = { name: game.cities[k].name, rank: nameOf(rd, s.rank) };
  return s.n === 1 ? t("game.rg.shortOne", vars) : t("game.rg.short", { ...vars, n: approx(s.n, lang()) });
}

/** A border hex's line when it carries city k over a cut; else null. */
export function growLine(rd, game, k, cell) {
  const to = promotes(rd, game, k, cell);
  return to == null ? null : t("game.rg.grow", { city: game.cities[k].name, rank: nameOf(rd, to) });
}

/** The map tooltip's addition on that hex, where the pointer is: the rank it brings and that it scores nothing; else
 *  null. */
export function tipLine(rd, game, k, cell) {
  const to = promotes(rd, game, k, cell);
  return to == null ? null : t("game.rg.tip", { rank: nameOf(rd, to) });
}

/** A known site's line: the rank a city founded there would start with; null while it is not known. */
export function siteLine(rd, game, cell) {
  const r = siteRank(rd, game, cell);
  return r == null ? null : t("game.rg.site", { rank: nameOf(rd, r) });
}

/** The log's lines: one per change of rank, [{turn, text}]. A promotion names the services the law now asks for; a
 *  demotion, those it no longer asks for. */
export function logLines(rd, game) {
  return changes(rd, game).map(({ turn, k, from, to }) => {
    const vars = { name: game.cities[k].name, rank: nameOf(rd, to) };
    return { turn, text: to > from ? t("game.rg.up", { ...vars, list: opened(rd, from, to) })
      : t("game.rg.down", { ...vars, list: opened(rd, to, from) }) };
  });
}

/** The rules paragraph: its head and rangos.json's notes. */
export const rules = (rd) => [t("game.rg.rules"), rd.doc.notes.rule, rd.doc.notes.titles];

/** Every sentence of running prose the ranks show for a game (A132's copy rules): the cards' lines and sentences, the
 *  border's lines and tooltips, and the log's. The rules go in a fold (A129). */
export function prose(rd, game) {
  const out = [];
  game.cities.forEach((_, k) => out.push(cityLine(rd, game, k), changeSentence(rd, game, k), citySentence(rd, game, k)));
  if (!game.over) game.cities.forEach((_, k) => out.push(...frontier(game, k).flatMap((c) => [growLine(rd, game, k, c), tipLine(rd, game, k, c)])));
  return [...out, ...logLines(rd, game).map((l) => l.text)].filter(Boolean);
}

/** The share text's line: how many promotions, no place in it (E246); null without any. */
export function shareLine(rd, game) {
  const n = changes(rd, game).filter((c) => c.to > c.from).length;
  return n ? `${EMOJI} ${t(n === 1 ? "game.rg.share1" : "game.rg.share", { n })}` : null;
}
