// The rules of the Roman roads that need no canvas (ext/calzadas/index.js draws; tests/test_calzadas_js.py runs this in
// node): the piece classes, the hit index, a link's tooltip and the note under the map switch (DECISIONS E671, E672).
// calzadas.json is described in docs/DATA_CONTRACTS.md.
import { t, lang as uiLang } from "../../i18n.js";
import { esc, fixed, pct } from "../../format.js";
import { about, num, word } from "../../approx.js";
import { linkIndex } from "../layers/links.js";

export const EMOJI = "🏛️";
// The piece classes: main or secondary, solid or dashed (a hypothetical segment).
export const MAIN = 0, MAIN_HYP = 1, SECONDARY = 2, SECONDARY_HYP = 3;
export const CLASSES = [MAIN, MAIN_HYP, SECONDARY, SECONDARY_HYP];
export const isMain = (cls) => cls === MAIN || cls === MAIN_HYP;
export const isDashed = (cls) => cls === MAIN_HYP || cls === SECONDARY_HYP;

const lang = () => String(uiLang()).slice(0, 2);
const km0 = (x) => fixed(x, 0);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
/** km rounded as people say them, in digits with the word that keeps them true (approx.js): «casi 90», «más de 180». */
const kmWords = (x, l) => {
  const v = about(x);
  return word(v, x, l) + num(v, null, l);
};

/** A segment's piece class. */
export const classOf = (seg) => (seg?.type === "main" ? MAIN : SECONDARY) + (seg?.cert === "hypothetical" ? 1 : 0);

/** The links of calzadas.json as buildPieces wants them: [[a, b, class]]. */
export const pieces = (doc) => (doc.links || []).map(([a, b, k]) => [a, b, classOf(doc.segments[k])]);

/** {cell: [items]} of the links for hit tests, item = {a, b, seg, cls}. */
export const byCell = (doc) => linkIndex((doc.links || []).map(([a, b, seg]) => ({ a, b, seg, cls: classOf(doc.segments[seg]) })));

/** The tooltip of a link (HTML; data escaped): the road's class and its name as the atlas writes it (most often its two
 *  end places), its certainty, its whole km on Spanish land and the motorway that runs along it, one rounded figure per sentence (A128, A129), and
 *  the reference the atlas gives. */
export function linkTip(doc, hit) {
  const s = doc.segments?.[hit.seg];
  if (!s) return "";
  const l = lang();
  const out = [`<b>${t(`calzadas.tip.${s.type}`, { name: esc(s.name) })}</b>`, t(`calzadas.cert.${s.cert}`)];
  if (s.km >= 0.5) out.push(cap(t("calzadas.tip.km", { km: kmWords(s.km, l) })));
  if (s.follow) out.push(t("calzadas.tip.follow", { ref: esc(s.follow.ref), km: kmWords(s.follow.km, l) }));
  const credit = t("calzadas.tip.credit");
  out.push(`<span class="muted">${s.bib ? `${t("calzadas.tip.bib", { bib: esc(s.bib) })} ` : ""}${credit}</span>`);
  return out.join("<br>");
}

/** The exact figures of the note's fold: km in Spain by class and certainty (roads drawn twice counted once), the
 *  motorways alongside and the segments that show under another road's name. */
function figures(doc) {
  const T = doc.totals || {};
  const share = (x) => pct(x, x < 0.01 ? 1 : 0); // under 1 %, with a decimal: «0,4 %», never «0 %»
  const row = (key, km, part) => `<tr><td>${t(`calzadas.how.${key}`)}</td><td class="n">${km0(km)}</td>`
    + `<td class="n">${part == null ? "" : share(part)}</td></tr>`;
  const rows = [row("main", T.km_main, T.km_main / T.km), row("secondary", T.km_secondary, T.km_secondary / T.km),
                row("certain", T.km_certain, T.km_certain / T.km), row("conjectured", T.km_conjectured, T.km_conjectured / T.km),
                row("hypothetical", T.km_hypothetical, T.km_hypothetical / T.km), row("total", T.km, null)].join("");
  const table = `<table class="cn-table"><thead><tr><th></th><th class="n">${t("calzadas.how.km")}</th><th class="n">%</th>`
    + `</tr></thead><tbody>${rows}</tbody></table>`;
  const followed = t("calzadas.how.followed", {
    segs: fixed(T.segments_followed), of: fixed(T.segments), km: km0(T.km_followed), pct: pct(T.km_followed / T.km, 0),
    main: km0(T.km_followed_main), mainPct: pct(T.km_followed_main / T.km_main, 0),
  });
  const hidden = T.segments_hidden ? ` ${t("calzadas.how.hidden", { segs: fixed(T.segments_hidden), km: km0(T.km_hidden) })}` : "";
  const left = t("calzadas.how.left", { removed: km0(T.km_removed), outside: km0(T.km_outside) });
  return `${table}<p>${followed}${hidden}</p><p>${left}</p>`;
}

/** The note under the switch (HTML; data escaped): what the layer is and, folded, how it is made with its exact
 *  figures, the rule of the autovías alongside, the caveat and the credit the licence asks for. */
export function howHtml(doc) {
  const r = doc.rules || {};
  const p = (x) => (x ? `<p>${esc(x)}</p>` : "");
  const cite = `<p class="muted"><a href="https://doi.org/${esc(doc.doi)}" target="_blank" rel="noopener">`
    + `${esc(doc.attribution)}</a>, ${t("calzadas.how.changes")}. ${t("calzadas.how.osm", { vintage: esc(doc.osm_vintage || "") })}</p>`;
  return `<details><summary>${t("calzadas.key.how")}</summary>${p(r.certainty)}${figures(doc)}${p(r.follow)}`
    + `${p(r.caveat)}${cite}</details>`;
}
