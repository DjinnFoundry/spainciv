// The pantry's figures in words, shared by its panel (index.js) and the prosperity advisor's section
// (advisors/views/prosperityPantry.js): a figure with its short unit, and a community's tooltip line.
import { t } from "../../i18n.js";
import { fixed } from "../../format.js";
import { decimalsOf, tipLine } from "./model.js";

/** A figure with its short unit, every decimal shown so the ranked lists line up: "17,9 kg", "22,0 kg", "148 huevos". */
export const amount = (food, v) => t(`despensa.amount.${food.unit}`, { v: fixed(v, decimalsOf(food)) });

/** A community's name inside a sentence, with the article it takes there: «el País Vasco», «Galicia». The same name
 *  as the ranked list's, so the panel names each community one way. */
export function placeName(doc, code) {
  const article = t(`despensa.article.${code}`);
  return article ? `${article} ${doc.names[code]}` : doc.names[code];
}

/** The tooltip line of a community, under the lens's line that gives its latest figure: «Galicia · 2022–2025: 10,1 ·
 *  8,7 · 8,1 · 8,9 · España 6,9»; null where the panel has no figure. */
export function tipText(doc, food, code) {
  const x = tipLine(doc, food, code);
  if (!x) return null;
  const d = decimalsOf(food);
  return t("despensa.tip", { place: doc.names[code], first: x.first, last: x.last,
    series: x.series.map((v) => fixed(v, d)).join(" · "), spain: fixed(x.spain, d) });
}
