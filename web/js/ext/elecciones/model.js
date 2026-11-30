// The election selector's rules, without the DOM (ext/elecciones/index.js draws them; tests/test_elecciones_js.py runs
// them in node): which election a link names, the per-hex values of an election for each lens, the name of a list,
// the tooltip's lists, the order play steps through, and the coverage of an election in a few words.
//
// The files store land cells only, those with an owner in index order (pipeline/build/spain_elecciones.py
// land_cells), and a hex's tooltip as `per` pairs [list, share of the valid vote in ‰], -1 where there are fewer.

/** The lens id → the per-hex field of elecciones_votos.json it shows. */
export const FIELDS = { elecciones: "winner", participacion: "turnout", fragmentacion: "fragmentation" };

/** The index of the election a link names ("1982-10"), or null for anything that is not one of `ids`. */
export function parseElection(value, ids) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}$/.test(value)) return null;
  const k = ids.indexOf(value);
  return k < 0 ? null : k;
}

/** Each cell's place among the land cells the files store, or -1 off the land. */
export function landIndex(owner) {
  const out = new Int32Array(owner.length).fill(-1);
  let j = 0;
  owner.forEach((o, c) => { if (o >= 0) out[c] = j++; });
  return out;
}

/** A land-cells array spread over every cell (null off the land): a fresh array. */
export function unpack(values, index) {
  return Array.from(index, (j) => (j < 0 ? null : values[j]));
}

/** The values each lens shows for election `k`: the latest election's are the lenses' own (`base`, from lenses.json),
 *  the others come from elecciones_votos.json (`votes`, which has every election but the latest; null while it
 *  loads: then null). Always fresh arrays for another election, so a switch replaces `values` rather than writing into
 *  the one on screen. */
export function valuesFor(k, latest, base, votes, index) {
  if (k === latest) return { ...base };
  const e = votes?.elections?.[k];
  if (!e) return null;
  return Object.fromEntries(Object.entries(FIELDS).map(([lens, field]) => [lens, unpack(e[field], index)]));
}

/** A list as the panel and the tooltip name it: its party's name in the legend (doc.parties) when it has one, else
 *  its siglas; a list that counts with another (PSC with PSOE) adds the other's name, "PSC (PSOE)". */
export function listLabel(lists, k, parties) {
  const name = (l) => (l.party != null && parties[l.party] ? parties[l.party].name : l.siglas);
  const l = lists[k];
  if (!l) return "?";
  if (l.head == null) return name(l);
  const head = name(lists[l.head]);
  return l.siglas === head ? head : `${l.siglas} (${head})`;
}

/** The tooltip's lists for land cell `j`: [{label, share}] of the election's most voted lists there (`top`, `per`
 *  pairs a cell), or null without a result. */
export function tipLists(top, j, per, lists, parties) {
  if (!top || j < 0) return null;
  const out = [];
  for (let t = 0; t < per; t++) {
    const k = top[(j * per + t) * 2];
    if (k == null || k < 0) break;
    out.push({ label: listLabel(lists, k, parties), share: top[(j * per + t) * 2 + 1] / 1000 });
  }
  return out.length ? out : null;
}

/** The elections play steps through, in order: from the one after `from` to the latest, or from the first when
 *  `from` is the latest already. */
export function playOrder(n, from) {
  const start = from >= n - 1 ? 0 : from + 1;
  return Array.from({ length: n - start }, (_, k) => start + k);
}

/** An election's coverage for the panel: municipalities in the file, the units that join several codes, today's
 *  municipalities without a result, the rows with more voters than census and what is left out. */
export function coverage(c) {
  return { municipalities: c.municipalities, merged: c.merged, noResult: c.no_result, overCensus: c.over_census ?? [],
    leftOut: c.left_out };
}
