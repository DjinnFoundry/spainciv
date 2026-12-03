// The rules of the lens «Residencial, comercial, industrial» (web/js/ext/rci/index.js), pure: what each view paints,
// the hex's tooltip line and the meter's numbers and sentences. rci.json: pipeline/build/spain_rci.py,
// docs/DATA_CONTRACTS.md. The headline follows DECISIONS A128/A129: one rounded figure per sentence (approx.js); the
// exact figures go in the panel's fold.
import { t, lang } from "../../i18n.js";
import { approx, approxPct, numberWords } from "../../approx.js";

export const VIEWS = ["top", "r", "c", "i"]; // «Qué destaca» first: the default, with no hash key
export const DEFAULT_VIEW = "top";
// Sequential ramps from a deep but saturated shade of each class's colour (the lowest bin must not pass for the
// terrain) to a light tint of it.
export const RAMPS = {
  r: ["#2a8a3c", "#46a058", "#5fb36a", "#94d396", "#d2f0cd"],
  c: ["#2558a6", "#3a75c4", "#4c8fdc", "#8bbaee", "#d2e5fa"],
  i: ["#a0620a", "#c8851e", "#e3a93b", "#f0c976", "#fbe9bf"],
};
const PER = 100; // the tooltip says the three shares «de cada 100»
const NEAR_WHOLE = 0.05; // a ratio this close to a whole number is said as that number (approx.js's tolerance)

export const classIndex = (doc, id) => doc.classes.findIndex((c) => c.id === id);
export const hasValue = (doc, i) => doc.share.r[i] != null;
export const sharesAt = (doc, i) => (hasValue(doc, i) ? doc.classes.map((c) => doc.share[c.id][i]) : null);
export const spainShares = (doc) => doc.classes.map((c) => doc.national[c.id]);
/** The three shares of map county `k` (a municipality) on its own, or null (foral, or no county). */
export const municipalAt = (doc, k) => (k == null || k < 0 || doc.municipal.r[k] == null ? null
  : doc.classes.map((c) => doc.municipal[c.id][k]));

/** Shares as whole numbers out of `total` that add up to it (largest remainder): 0.872 / 0.068 / 0.060 → 87 / 7 / 6. */
export function wholeParts(shares, total = PER) {
  const raw = shares.map((s) => s * total), out = raw.map(Math.floor);
  const order = raw.map((x, k) => [x - out[k], k]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (let left = total - out.reduce((a, b) => a + b, 0), j = 0; left > 0; left--, j++) out[order[j % order.length][1]]++;
  return out;
}

/** A ratio said as a game text says it: rounded with approx.js when a whole number is close (2.96 → «casi tres», 14.2
 *  → «más de 14»), else «más de» its whole part (2.5 → «más de dos»), which stays true. */
export function timesWords(x) {
  if (x >= 10 || Math.abs(Math.round(x) - x) <= NEAR_WHOLE * x) return approx(x, lang(), { feminine: true }); // «unas … veces»
  return t("rci.say.over", { n: numberWords(Math.floor(x), lang()) });
}

/** «Qué destaca»'s categories: the three classes, named by the Catastro's use («Mucho uso industrial en el
 *  Catastro», `stands`), and, last (index classes.length), doc.plain, «Ninguno destaca». */
export const topCategories = (doc) => [...doc.classes, doc.plain].map((c) => ({ id: c.id, name: c.stands ?? c.name, color: c.color }));
export const isPlain = (doc, k) => k === doc.classes.length;

/** What a view paints: the lens fields that change with it (format, values, scale, colours, legend heading). The
 *  default view hides the empty categories: Residential never stands out (it cannot double Spain's share). */
export function layer(doc, view) {
  if (view === DEFAULT_VIEW) {
    const categories = topCategories(doc);
    return { format: "category", values: doc.top, categories, hide_empty: true, ramp: categories.map((c) => c.color),
             domain: [0, categories.length - 1], heading: t("rci.view.top.heading"), description: doc.description };
  }
  const c = doc.classes[classIndex(doc, view)];
  return { format: "pct", categories: undefined, hide_empty: false, values: doc.share[view], ramp: RAMPS[view],
           domain: doc.domains[view], heading: t("rci.view.share.heading", { name: c.name }),
           description: doc.description + doc.domain_note };
}

/** The hex's tooltip line: «Residencial 87 · Comercial 7 · Industrial 6, de cada 100 inmuebles»; "" without a value
 *  (off the land, or a foral hex, whose null_label already says so). */
export function tipOf(doc, i) {
  const s = sharesAt(doc, i);
  if (!s) return "";
  const parts = wholeParts(s);
  return t("rci.tip", { parts: doc.classes.map((c, k) => `${c.name} ${parts[k]}`).join(" · "), per: PER });
}

/** The meter of hex i: {here: [3 whole numbers out of 100] | null, spain: [...], top: doc.top[i] | null, lines: [the
 *  game-voice sentences]}. A class that stands out gets its share and how many times Spain's it is; a hex where none
 *  does gets its largest share and the threshold no class reaches. */
export function meter(doc, i) {
  const here = sharesAt(doc, i), spain = spainShares(doc);
  const out = { here: here && wholeParts(here), spain: wholeParts(spain), top: null, lines: [] };
  if (!here) return out;
  out.top = doc.top[i];
  const plain = isPlain(doc, out.top);
  const k = plain ? here.indexOf(Math.max(...here)) : out.top;
  out.lines.push(t(`rci.say.${doc.classes[k].id}`, { pct: approxPct(here[k], lang()) }));
  out.lines.push(plain ? t("rci.say.plain", { times: numberWords(doc.stands_out, lang()) })
    : t("rci.say.times", { times: timesWords(here[k] / spain[k]) }));
  return out;
}
