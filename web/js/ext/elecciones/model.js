// The election selector's rules, without the DOM (ext/elecciones/index.js draws them; tests/test_elecciones_js.py runs
// them in node): which election a link names, the per-hex values of an election for each lens, the tooltip's lists,
// the order play steps through, and the coverage of an election in a few words.

/** The lens id → the per-hex field of elecciones_votos.json it shows. */
export const FIELDS = { elecciones: "winner", participacion: "turnout", fragmentacion: "fragmentation" };

/** The index of the election a link names ("1982-10"), or null for anything that is not one of `ids`. */
export function parseElection(value, ids) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}$/.test(value)) return null;
  const k = ids.indexOf(value);
  return k < 0 ? null : k;
}

/** The values each lens shows for election `k`: the latest election's are the lenses' own (`base`, from
 *  lenses.json), the others come from elecciones_votos.json (`votes`, null while it loads: then null). Always fresh
 *  arrays for another election, so a switch replaces `values` rather than writing into the one on screen. */
export function valuesFor(k, latest, base, votes) {
  if (k === latest) return { ...base };
  const e = votes?.elections?.[k];
  if (!e) return null;
  return Object.fromEntries(Object.entries(FIELDS).map(([lens, field]) => [lens, e[field]]));
}

/** The tooltip's lists for a hex: [{siglas, share}] of the election's most voted lists there (`top`: [[list, share]]),
 *  or null without a result. */
export function tipLists(top, lists) {
  if (!top) return null;
  return top.map(([k, share]) => ({ siglas: lists[k]?.siglas ?? "?", share }));
}

/** The elections play steps through, in order: from the one after `from` to the latest, or from the first when
 *  `from` is the latest already. */
export function playOrder(n, from) {
  const start = from >= n - 1 ? 0 : from + 1;
  return Array.from({ length: n - start }, (_, k) => start + k);
}

/** An election's coverage for the panel: municipalities in the file, the units that join several codes, today's
 *  municipalities without a result, the rows with more voters than census and what is left out, with its census. */
export function coverage(c) {
  const left = c.left_out.reduce((a, x) => a + x.census, 0);
  return { municipalities: c.municipalities, merged: c.merged, noResult: c.no_result, overCensus: c.over_census ?? [],
    leftOut: c.left_out, leftCensus: left };
}
