// The noble titles lenses' rules, without the DOM (ext/titulos/index.js draws them; tests/test_titulos_js.py runs them
// in node against titulos.json): the per-hex layers (titles named after a municipality of the hex; the year of the
// latest Carta de Sucesión among them), a title's numbers, the search over the names, and the slugs of the URL.

/** Per hex, from the titles of titulos.json: `count` (titles whose municipality's capital is on the hex, null where
 *  none, so the map greys it), `last` (the year of the latest carta among them, null where none) and `labels` (their
 *  indices, in file order: most cartas first). `n` is the number of hexes. */
export function layers(titles, n) {
  const count = new Array(n).fill(null), last = new Array(n).fill(null), labels = new Array(n).fill(null);
  titles.forEach((x, k) => {
    const c = x.cell, y = latestYear(x);
    count[c] = (count[c] || 0) + 1;
    last[c] = Math.max(last[c] ?? y, y);
    (labels[c] ||= []).push(k);
  });
  return { count, last, labels };
}

/** The year of a title's latest carta (its cartas are in date order). */
export const latestYear = (x) => +x.cartas[x.cartas.length - 1][0].slice(0, 4);

/** [1, the most titles on one hex]: the count lens's fixed domain. */
export const countDomain = (count) => [1, Math.max(1, ...count.filter((v) => v != null))];

/** [first year of the window, last year of the window]: the latest-succession lens's fixed domain. */
export const yearDomain = (doc) => [+doc.window.from.slice(0, 4), +doc.window.to.slice(0, 4)];

/** Accents, case and punctuation out, for the search: «Bétera» and «betera» are the same. */
export const fold = (s) => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  .replace(/[^\p{L}\p{N}]+/gu, " ").trim();

/** The indices of the titles where every word of the query starts a word of the name or the municipality, in file
 *  order: «alba» finds Alba de Yeltes, not Grijalba. */
export function search(titles, query) {
  const words = fold(query).split(" ").filter(Boolean);
  const out = [];
  titles.forEach((x, k) => {
    const hay = fold(`${x.name} ${x.municipality}`).split(" ");
    if (words.every((w) => hay.some((h) => h.startsWith(w)))) out.push(k);
  });
  return out;
}

/** Slug → index of the title, for #titulo=<slug>. */
export const bySlug = (titles) => new Map(titles.map((x, k) => [x.slug, k]));

/** The tooltip's line of a title: t("titulos.tip", …) with its name, its municipality (a hex's header may name
 *  another), its number of cartas and the year the latest was published. */
export const tipLine = (x, t, int = String) =>
  t("titulos.tip", { name: x.name, muni: x.municipality, n: x.cartas.length, count: int(x.cartas.length), year: latestYear(x) });

/** The tooltip lines of a hex: one per title (at most `max`, then how many more). */
export function tipLines(titles, ks, t, int = String, max = 6) {
  if (!ks?.length) return [];
  const lines = ks.slice(0, max).map((k) => tipLine(titles[k], t, int));
  if (ks.length > max) lines.push(t("titulos.tipMore", { n: ks.length - max, count: int(ks.length - max) }));
  return lines;
}

/** The URL of a carta's page in the BOE. */
export const boeUrl = (id) => `https://www.boe.es/diario_boe/txt.php?id=${encodeURIComponent(id)}`;

/** The years from the first to the last of per_year, with their counts: [[year, n], …]. */
export const bars = (perYear) => Object.keys(perYear).map(Number).sort((a, b) => a - b).map((y) => [y, perYear[y]]);
