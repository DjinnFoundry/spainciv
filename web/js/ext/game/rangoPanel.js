// The ranks in the «Tres ciudades» tab: a line and up to two sentences on each city card (its last change of rank, the
// residents it lacks), rows and the law's paragraph in its «Cifras exactas» fold, a line in the preview of a border hex
// or a known site, an addition to the map tooltip of a border hex that would promote the selected city, the log lines,
// the rules paragraph and the share line. partidaPanel.js imports this module the first time the tab opens, only on a
// map whose data has rangos.json, and calls the hooks below; the model is rango.js. It draws nothing on the map: a mark
// on the labels would read as a better hex, and the rank scores nothing (DECISIONS A346, A348).
import { esc, int } from "../../format.js";
import { t } from "../../i18n.js";
import * as R from "./rango.js";

/**
 * The ranks of the tab, on rangos.json. Returns the hooks partidaPanel.js calls: {city(g, k), exactRows(g, k),
 * exactAfter(g, k), preview(g, cells, at), tip(g, k, cell), log(g, lines), rulesHtml(), shareLine(g)}.
 */
export function rangoSection(app, data, doc) { // app and data: the signature every section of the tab has
  const rd = R.rangoData(doc), law = doc.law;
  const row = (label, value, note = "") => `<tr><th scope="row">${esc(label)}</th><td>${esc(value)}</td><td class="muted">${esc(note)}</td></tr>`;
  const cut = (r) => (r.over ? t("game.rg.exact.over", { n: int(r.over) }) : t("game.rg.exact.all"));
  const cite = (r) => t("game.rg.exact.law", { article: law.article, paragraph: r.paragraph });

  return {
    /** The card's line (the rank and what it adds), its last change of rank and, below the top rank, the residents it
     *  lacks for the next. */
    city(g, k) {
      const p = (cls, s) => (s ? `<p class="${cls}">${esc(s)}</p>` : "");
      return p("rg-line", R.cityLine(rd, g, k)) + p("rg-change", R.changeSentence(rd, g, k)) + p("rg-short", R.citySentence(rd, g, k));
    },
    /** The fold's rows: the rank now and the cut of the next, each with its paragraph. */
    exactRows(g, k) {
      const now = rd.ranks[R.rankNow(rd, g, k)], next = R.shortOf(rd, g, k);
      return row(t("game.rg.exact.rank"), now.name, `${cut(now)} · ${cite(now)}`)
        + (next ? row(t("game.rg.exact.next", { rank: rd.ranks[next.rank].name }), cut(rd.ranks[next.rank]), cite(rd.ranks[next.rank])) : "");
    },
    /** Under the fold's table: the rank's paragraph, verbatim, with the wording it comes from and a link to it. */
    exactAfter(g, k) {
      const now = rd.ranks[R.rankNow(rd, g, k)];
      return `<p class="muted rg-law">${esc(t("game.rg.exact.text", { vintage: doc.vintage }))} «${esc(now.law_text)}»
        <a href="${esc(law.url)}" target="_blank" rel="noopener">BOE</a>${R.shortOf(rd, g, k) ? "" : ` ${esc(t("game.rg.exact.top"))}`}</p>`;
    },
    /** The preview's line: a border hex of city `at.city` that promotes it, or the rank a known site `at.site` starts
     *  with. */
    preview(g, cells, at = {}) {
      const s = at.site != null ? R.siteLine(rd, g, at.site) : at.city != null ? R.growLine(rd, g, at.city, at.cell) : null;
      return s ? `<p class="rg-preview">${esc(s)}</p>` : "";
    },
    /** The map tooltip's addition on border hex `cell` of city k: the rank it would bring; null when none. */
    tip: (g, k, cell) => R.tipLine(rd, g, k, cell),
    /** The game's log `lines` with one line per change of rank, after the lines of its turn. */
    log: (g, lines) => [...lines, ...R.logLines(rd, g)].sort((a, b) => a.turn - b.turn),
    rulesHtml: () => `<p>${esc(R.rules(rd).join(" "))}</p>`,
    shareLine: (g) => R.shareLine(rd, g),
  };
}
