// The advisors' character in the game, without the DOM (DECISIONS A216, E516, E517). Each character of the roster has
// one trait (pipeline/build/consejeros_caracter.py, in consejeros_<key>.json as `trait`), and each trait goes with one
// rule on a request. The rules are conventions of the game:
//
//   - who asks: of the ministry's requests, in pool order, each goes to the character whose trait fits it and who has
//     asked the fewest so far, the tie to the lowest FNV-1a hash of "<request id>|<character id>"; with no character
//     whose trait fits, the role asks, as before (`casting`);
//   - what the character says when the request ends (`sayKey`);
//   - in «Tres ciudades», who speaks at the end when more than half of the hexes the player picked by hand is of one
//     kind (`growthStyle`, `endSpeaker`).
//
// requestsPanel.js and partidaPanel.js draw them; tests/test_game_caracter_js.py runs this in node on Spain's data.
import { yearOf } from "./partida.js";
import { askedCondition, asker, hash } from "./requests.js";

/** The traits, as consejeros_caracter.TRAITS has them. */
export const TRAITS = Object.freeze(["audaz", "prudente", "exigente", "ahorrador", "andariego", "curioso", "campero",
  "nostalgico", "sociable", "inventivo"]);

/** The conditions (requests.js CONDITIONS ids) a trait looks for among a request's other conditions: soil and water,
 *  heritage, people, technology. A condition is in one group at most; `playa` is in none. */
export const GROUPS = Object.freeze({
  campero: Object.freeze(["alto", "bajo", "bosque", "lobo", "lluvioso", "seco", "heladas", "sin_heladas", "noches", "julio"]),
  nostalgico: Object.freeze(["castillo", "fiesta", "bic3", "museo"]),
  sociable: Object.freeze(["renta", "hospital15", "hospital30", "denso", "bares"]),
  inventivo: Object.freeze(["fibra", "sol", "viento"]),
});

/** Whether a trait's rule holds for a request. ctx: {conds (its condition objects), others (the ids of the conditions
 *  other than the asked one), n (its answers), provinces, median: {n, provinces} (over its ministry's requests)}. */
export function fits(trait, { conds, others, n, provinces, median }) {
  switch (trait) {
    case "audaz": return conds.length === 3;
    case "prudente": return conds.length === 2;
    case "exigente": return n < median.n;
    case "ahorrador": return n > median.n;
    case "andariego": return provinces > median.provinces;
    case "curioso": return new Set(conds.map((c) => c.advisor)).size === conds.length;
    default: return !!GROUPS[trait] && others.some((id) => GROUPS[trait].includes(id));
  }
}

const median = (xs) => {
  const s = [...xs].sort((a, b) => a - b), k = s.length >> 1;
  return s.length % 2 ? s[k] : (s[k - 1] + s[k]) / 2;
};

const memo = new WeakMap(); // g → Map<advisor, casting>

/**
 * Who asks each of an advisor's requests in the pool (E516): {byReq: Map<request id, character id | null>, counts:
 * {character id: requests}, role (asked by the role), total, median: {n, provinces} (over those requests)}. chars:
 * the ministry's characters (consejeros_<adv>.json `characters`, each with its trait). Worked out once per g and
 * advisor.
 */
export function casting(g, adv, chars) {
  let byAdv = memo.get(g);
  if (!byAdv) memo.set(g, (byAdv = new Map()));
  if (byAdv.has(adv)) return byAdv.get(adv);
  const reqs = g.pool.filter((req) => asker(g, req) === adv);
  const facts = reqs.map((req) => ({ req, n: req.n, provinces: g.provinces(req) }));
  const med = { n: median(facts.map((f) => f.n)), provinces: median(facts.map((f) => f.provinces)) };
  const counts = Object.fromEntries(chars.map((c) => [c.id, 0]));
  const byReq = new Map();
  let role = 0;
  for (const { req, n, provinces } of facts) {
    const asked = askedCondition(g, req).id;
    const ctx = { conds: req.conds.map((id) => g.byId.get(id)), others: req.conds.filter((id) => id !== asked), n, provinces, median: med };
    const cands = chars.filter((c) => c.trait && fits(c.trait.id, ctx));
    if (!cands.length) {
      byReq.set(req.id, null);
      role++;
      continue;
    }
    const key = (c) => [counts[c.id], hash(`${req.id}|${c.id}`)];
    const best = cands.reduce((a, c) => {
      const [x, y] = [key(a), key(c)];
      return y[0] < x[0] || (y[0] === x[0] && y[1] < x[1]) ? c : a;
    });
    counts[best.id]++;
    byReq.set(req.id, best.id);
  }
  const out = { byReq, counts, role, total: reqs.length, median: med };
  byAdv.set(adv, out);
  return out;
}

/** The character who asks for `req` (one of `chars`, the asking ministry's), or null when the role asks. */
export function whoAsks(g, req, chars) {
  const id = casting(g, asker(g, req), chars).byReq.get(req.id);
  return id ? chars.find((c) => c.id === id) : null;
}

/** The i18n key of what a character of `trait` says when its request ends: met at the first try, met, or not met
 *  (standing: requests.js standing). */
export const sayKey = (trait, { won, marks }) => `game.req.say.${trait}.${won ? (marks.length === 1 ? "first" : "won") : "lost"}`;

/** A character's name as the game says it: without the full name some carry in brackets («María Pita (María Mayor
 *  Fernández de Cámara y Pita)» → «María Pita»); the advisors' strip keeps the whole. */
export const shortName = (c) => c.name.replace(/\s*\(.*\)\s*$/, "");

// «Tres ciudades»: the kinds of partida.js `reason` a growth falls in, by the trait that speaks for it.
const STYLE_OF = Object.freeze({ castles: "nostalgico", museums: "nostalgico", fiestas: "nostalgico", heritage: "nostalgico",
  people: "sociable", none: "campero" });
/** The traits a «Tres ciudades» game can end with. */
export const STYLES = Object.freeze(["campero", "nostalgico", "sociable"]);
/** The fewest hexes picked by hand for the end to say what they were (a convention). */
export const MIN_PICKED = 3;

/** The kind most of the hexes the player picked by hand were (E517): "nostalgico" (castles, museums, fiestas, BIC),
 *  "sociable" (residents in its turn's year) or "campero" (neither) when more than half of them is of it, a
 *  convention; else null, and also with fewer than MIN_PICKED picks. The default growth (partida.js `growth`) is not
 *  the player's, and it nearly always goes for heritage: it counts for nothing here. */
export function growthStyle(game) {
  const picked = (game.log || []).filter((e) => e.picked);
  if (picked.length < MIN_PICKED) return null;
  const n = {};
  for (const e of picked) {
    // partida.js logs a picked hex without heritage as "picked": its residents say which kind it is.
    const kind = e.why?.kind === "picked" ? (game.data.popOf(e.cell, yearOf(e.turn, game.data)) ? "people" : "none") : e.why?.kind;
    const s = STYLE_OF[kind];
    if (s) n[s] = (n[s] || 0) + 1;
  }
  return STYLES.find((s) => (n[s] || 0) * 2 > picked.length) || null;
}

/** Who speaks at the end of a «Tres ciudades» game of `style`: of the characters of `docs` (the scoring ministries'
 *  consejeros files, in order) whose trait is that style, the one the seed's FNV-1a hash (the day of a daily game, the
 *  code of a free one) picks: {key (the ministry), character}, or null. */
export function endSpeaker(style, docs, seed) {
  if (!style) return null;
  const cands = docs.flatMap((d) => (d?.characters || []).filter((c) => c.trait?.id === style).map((character) => ({ key: d.ministry, character })));
  return cands.length ? cands[hash(String(seed)) % cands.length] : null;
}
