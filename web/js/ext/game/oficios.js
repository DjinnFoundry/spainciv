// The trades of «Tres ciudades» / "Three cities", without the DOM (DECISIONS A349, E659, E660): what the employed
// residents of a set of hexes work at, by CNO-11 major group (INE census, 1 January 2024: partida.json `oficios`), set
// against Spain's, and the game rule on top. partida.js adds the part to the score; partidaPanel.js draws the bar.
//
// The rule (E659, a game convention): each turn, a city whose share of workers with a stated occupation in a trade is
// above Spain's adds OFICIOS_PCT % of its ‱ of the yield that trade feeds, as the part `oficios`. Three trades score:
// professionals and technicians (groups 2 and 3) feed Science, craft and machine workers (7 and 8) Production, farm and
// fishing workers (6) Food. Services and sales (5) and the rest (1, 4 and 9) are shown and score nothing. The census
// figures never change: the extra is a part of its own, like the entorno.
import { t } from "../../i18n.js";
import { approxPct, num } from "../../approx.js";

export const OFICIOS_PCT = 10;
// The five groups partida.json gives, in the order the bar draws them (spain_partida.OFICIOS).
export const GROUPS = Object.freeze(["tec", "art", "campo", "serv", "otros"]);
// The trades that score and the yield each one feeds.
export const TRADES = Object.freeze({ tec: "science", art: "production", campo: "food" });
const SCORING = Object.keys(TRADES);

/** The people of `cells` in each group, their stated total and its estimated part (E660). */
export function cityMix(data, cells) {
  const out = Object.fromEntries(GROUPS.map((g) => [g, 0]));
  let modelled = 0;
  for (const c of cells) {
    for (const g of GROUPS) out[g] += data.oficiosOf(g, c);
    modelled += data.oficiosModelledOf(c);
  }
  return { ...out, stated: GROUPS.reduce((s, g) => s + out[g], 0), modelled };
}

const spain = new WeakMap(); // partida.json → Spain's mix
/** Spain's mix: every land hex added up, which is the census of Spain (the builder rounds each group to it). */
export function spainShares(data) {
  if (!spain.has(data.part)) spain.set(data.part, cityMix(data, data.part.cells));
  return spain.get(data.part);
}

/** A group's share of the stated total of a mix (0 when nobody states an occupation). */
export const shareOf = (mix, g) => (mix.stated ? mix[g] / mix.stated : 0);

/** Whether more than half of a mix's stated workers are estimated from the rest of the province (E660). */
export const mostlyModelled = (mix) => 2 * mix.modelled > mix.stated;

/** A share as a percentage with one decimal ("30,9"), or `d`, without the sign. */
export const pctOne = (share, lang, d = 1) => num(Math.round(10 ** (d + 2) * share) / 10 ** d, d, lang);

/** The decimals (1 to 3) a percentage needs for a city's share and Spain's to read apart, so that a share just below
 *  Spain's never shows as the same figure ("30,85 %" against "30,86 %"). */
export function digitsApart(a, b) {
  for (let d = 1; d < 3; d++) if (Math.round(10 ** (d + 2) * a) !== Math.round(10 ** (d + 2) * b)) return d;
  return 3;
}

/** The trades in which a mix is above Spain, in TRADES order. Strictly above, compared on whole people. */
function bonusesOf(data, mix) {
  if (!data.part.oficios || !mix.stated) return [];
  const es = spainShares(data);
  return SCORING.filter((g) => mix[g] * es.stated > es[g] * mix.stated);
}

/** The trades in which `cells` are above Spain, in TRADES order. */
export const oficiosBonuses = (data, cells) => bonusesOf(data, cityMix(data, cells));

const yieldPoints = (data, cells, key) => {
  const total = data.nation[key];
  return total ? (1e4 * cells.reduce((s, c) => s + (data.yieldOf(key, c) || 0), 0)) / total : 0;
};

/** What the rule reads of `cells`: their mix and their ‱ of the three yields the trades feed. Both add up over hexes,
 *  so a city's and a hex's can be put together (addTally) without going over the city again. */
export const oficiosTally = (data, cells) =>
  ({ mix: cityMix(data, cells), points: Object.fromEntries(SCORING.map((g) => [TRADES[g], yieldPoints(data, cells, TRADES[g])])) });

/** Two tallies of hexes that do not overlap, as one. */
export const addTally = (a, b) => ({
  mix: Object.fromEntries(Object.keys(a.mix).map((k) => [k, a.mix[k] + b.mix[k]])),
  points: Object.fromEntries(Object.keys(a.points).map((k) => [k, a.points[k] + b.points[k]])),
});

/** The `oficios` part of a tally each turn, in ‱ (unrounded): OFICIOS_PCT % of its ‱ of each yield whose trade it is
 *  above Spain in. Ceuta and Melilla have no Science, so their Science bonus is 0. */
export const tallyPoints = (data, tally) =>
  bonusesOf(data, tally.mix).reduce((s, g) => s + (OFICIOS_PCT / 100) * tally.points[TRADES[g]], 0);

/** The `oficios` part of a city of `cells` each turn, in ‱ (unrounded). */
export const oficiosPoints = (data, cells) => tallyPoints(data, oficiosTally(data, cells));

/** The figures the rule paragraph (game.pt.rule.oficios) fills in: the percentage and Spain's three shares, one
 *  decimal. */
export function oficiosRuleVars(data, lang) {
  const es = spainShares(data), one = (g) => pctOne(shareOf(es, g), lang);
  return { pct: OFICIOS_PCT, tec: one("tec"), art: one("art"), campo: one("campo") };
}

// --- sentences (A128, A129: one rounded figure each; the 10 % is the rule's constant) ---------------------------------

/** What the bar says under it: the most common of the named trades (services and sales included, the mixed rest
 *  left out), with one rounded share, and that it is an estimate when most of it comes from the rest of the province.
 *  null when nobody states an occupation. */
export function mixSentence(data, cells, lang) {
  const mix = cityMix(data, cells);
  if (!mix.stated) return null;
  const top = ["tec", "art", "campo", "serv"].reduce((a, g) => (mix[g] > mix[a] ? g : a));
  if (!mix[top]) return null;
  const line = t(`game.pt.oficios.mix.${top}`, { x: approxPct(shareOf(mix, top), lang) });
  return mostlyModelled(mix) ? `${line} ${t("game.pt.oficios.mixEst")}` : line;
}

const vars = (g) => ({ who: t(`game.pt.oficios.who.${g}`), yield: t(`game.pt.part.${TRADES[g]}`), pct: OFICIOS_PCT });

/** The line under a chip for each trade `cells` are above Spain in. */
export const bonusLines = (data, cells) => oficiosBonuses(data, cells).map((g) => t("game.pt.oficios.bonus", vars(g)));

/** The trades taking `cell` would change for a city of `cells`: [{g, on}], those lost first. */
function flips(data, cells, cell) {
  const was = oficiosBonuses(data, cells), now = oficiosBonuses(data, [...cells, cell]);
  return [...was.filter((g) => !now.includes(g)).map((g) => ({ g, on: false })),
    ...now.filter((g) => !was.includes(g)).map((g) => ({ g, on: true }))];
}

/** What taking `cell` would do to the trades of a city of `cells`: one sentence per trade gained or lost, no figure
 *  but the rule's. */
export const flipSentences = (data, cells, cell) =>
  flips(data, cells, cell).map(({ g, on }) => t(on ? "game.pt.oficios.flipGain" : "game.pt.oficios.flipLose", vars(g)));

/** The figures behind those sentences: for each trade that flips, the city's share with `cell` and Spain's, with the
 *  decimals that tell them apart (digitsApart). */
export function flipShares(data, cells, cell, lang) {
  const mix = cityMix(data, [...cells, cell]), es = spainShares(data);
  return flips(data, cells, cell).map(({ g }) => {
    const a = shareOf(mix, g), b = shareOf(es, g), d = digitsApart(a, b);
    return t("game.pt.oficios.flipShare", { name: t(`game.pt.oficio.${g}`), share: pctOne(a, lang, d), spain: pctOne(b, lang, d) });
  });
}

/** The log line of a trade city `name` gained (on) or lost. */
export const logSentence = (name, g, on) => t(on ? "game.pt.oficios.logGain" : "game.pt.oficios.logLose", { name, ...vars(g) });
